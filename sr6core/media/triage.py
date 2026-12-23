"""
Subcommand 3: `sr6 media triage`

Performs parallel CPU take ingestion:
- 8 kHz mono float32 FFT cross-correlation (`NCC`) to lock exact millisecond offset
- FFmpeg `gt(scene, thresh)` cut detection
- Deterministic strobe-burst (`>= 3` cuts `< 0.55s`) and short-cut classification
- Timestamped contact sheets
- Optional local `faster-whisper` lyric alignment (under `GPUResourceLock`)
- Emits `SHOT_CATALOG.md` and a starter `timeline.yaml`
"""

from __future__ import annotations

import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from sr6core.media.gpu_lock import GPUResourceLock
from sr6core.media.models import MVTimelineSpec, ShotSegment, TakeTriageReport, TimelineClip

SAMPLE_RATE = 8000


def probe_duration(path: Path) -> float:
    proc = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        capture_output=True, text=True, check=True,
    )
    return float(proc.stdout.strip())


def decode_mono_pcm(path: Path, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
    proc = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-i", str(path),
            "-ac", "1", "-ar", str(sample_rate), "-f", "f32le", "pipe:1",
        ],
        capture_output=True, check=True,
    )
    return np.frombuffer(proc.stdout, dtype=np.float32)


def compute_fft_offset(
    master_pcm: np.ndarray,
    take_pcm: np.ndarray,
    sample_rate: int = SAMPLE_RATE,
) -> Tuple[float, float]:
    """Return `(offset_seconds, ncc_peak)` where `take` starts in `master`."""
    if len(master_pcm) == 0 or len(take_pcm) == 0:
        return 0.0, 0.0
    m = master_pcm - float(np.mean(master_pcm))
    t = take_pcm - float(np.mean(take_pcm))
    n = 1 << int(np.ceil(np.log2(len(m) + len(t))))
    fft_m = np.fft.rfft(m, n=n)
    fft_t = np.fft.rfft(t, n=n)
    corr = np.fft.irfft(fft_m * np.conj(fft_t), n=n)
    max_lag = max(1, len(m) - 1)
    valid = corr[:max_lag]
    idx = int(np.argmax(valid))
    denom = float(np.linalg.norm(t) * np.linalg.norm(m[idx : idx + len(t)]))
    ncc = float(valid[idx] / denom) if denom > 1e-9 else 0.0
    return idx / float(sample_rate), round(min(max(ncc, 0.0), 1.0), 4)


def detect_scene_cuts(take_path: Path, threshold: float = 0.22) -> List[float]:
    proc = subprocess.run(
        [
            "ffmpeg", "-v", "info", "-i", str(take_path),
            "-vf", f"select='gt(scene,{threshold})',showinfo",
            "-f", "null", "-",
        ],
        capture_output=True, text=True,
    )
    cuts: List[float] = []
    for m in re.finditer(r"pts_time:([0-9.]+)", proc.stderr):
        cuts.append(round(float(m.group(1)), 3))
    return sorted(set(cuts))


def classify_shots(
    take_prefix: str,
    cuts: List[float],
    clip_dur: float,
    song_offset_s: float,
    inset: float = 0.15,
) -> List[ShotSegment]:
    """Segment a take by cut timestamps and flag strobe bursts / short cuts / hero shots."""
    boundaries = [0.0] + [c for c in cuts if 0.0 < c < clip_dur] + [clip_dur]
    raw_durs = [boundaries[i + 1] - boundaries[i] for i in range(len(boundaries) - 1)]

    # Detect strobe bursts: runs of >= 3 consecutive intervals < 0.55s
    strobe_flags = [False] * len(raw_durs)
    i = 0
    while i < len(raw_durs):
        if raw_durs[i] < 0.55:
            j = i
            while j < len(raw_durs) and raw_durs[j] < 0.55:
                j += 1
            if (j - i) >= 3:
                for k in range(i, j):
                    strobe_flags[k] = True
            i = j
        else:
            i += 1

    shots: List[ShotSegment] = []
    for idx, dur in enumerate(raw_durs, 1):
        c0 = boundaries[idx - 1]
        c1 = boundaries[idx]
        if strobe_flags[idx - 1]:
            verdict = "CUT (STROBE BURST)"
            notes = "Rapid-cut cluster (<0.55s intervals)"
        elif dur < 1.0:
            if idx == 1:
                verdict = "SALVAGE (SHORT)"
                notes = "Opening short shot"
            else:
                verdict = "CUT (<1s)"
                notes = "Too brief for clean beat"
        elif dur >= 3.5:
            verdict = "KEEP (HERO)"
            notes = f"Continuous {dur:.2f}s window"
        else:
            verdict = "KEEP"
            notes = f"Inset ±{inset:.2f}s on splice"

        shots.append(
            ShotSegment(
                id=f"{take_prefix}-{idx:02d}",
                clip_start=round(c0, 3),
                clip_end=round(c1, 3),
                song_start=round(song_offset_s + c0, 3),
                song_end=round(song_offset_s + c1, 3),
                duration=round(dur, 3),
                verdict=verdict,
                notes=notes,
            )
        )
    return shots


def render_contact_sheet(take_path: Path, out_jpg: Path) -> None:
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(take_path),
            "-vf", "fps=0.5,scale=320:180,tile=5x6",
            "-frames:v", "1", str(out_jpg),
        ],
        check=True,
    )


def _fmt_time(sec: float) -> str:
    m = int(sec // 60)
    s = sec - m * 60
    return f"{m:02d}:{s:05.2f}"


def triage_takes(
    master_audio: Path,
    takes_dir: Path,
    scene_thresh: float = 0.22,
    inset: float = 0.15,
    use_whisper: bool = False,
    out_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run parallel FFT sync, cut/strobe detection, contact sheets, and emit catalog/timeline."""
    if not master_audio.is_file():
        raise FileNotFoundError(f"Master audio not found: {master_audio}")
    if not takes_dir.is_dir():
        raise FileNotFoundError(f"Takes directory not found: {takes_dir}")

    target_dir = out_dir or takes_dir.parent
    triage_dir = target_dir / "triage"
    triage_dir.mkdir(parents=True, exist_ok=True)

    master_dur = probe_duration(master_audio)
    master_pcm = decode_mono_pcm(master_audio)
    takes = sorted(takes_dir.glob("*.mp4"))

    def _process_one(item: Tuple[int, Path]) -> TakeTriageReport:
        idx, tpath = item
        dur = probe_duration(tpath)
        pcm = decode_mono_pcm(tpath)
        offset_s, ncc = compute_fft_offset(master_pcm, pcm)
        cuts = detect_scene_cuts(tpath, threshold=scene_thresh)
        shots = classify_shots(f"V{idx}", cuts, dur, offset_s, inset=inset)
        sheet = triage_dir / f"{tpath.stem}_contact.jpg"
        try:
            render_contact_sheet(tpath, sheet)
            sheet_str = str(sheet)
        except Exception:
            sheet_str = None
        return TakeTriageReport(
            take_file=str(tpath.relative_to(target_dir)) if tpath.is_relative_to(target_dir) else str(tpath),
            duration_s=round(dur, 3),
            song_offset_s=round(offset_s, 3),
            ncc_peak=ncc,
            detected_cuts=cuts,
            shots=shots,
            contact_sheet=sheet_str,
        )

    with ThreadPoolExecutor(max_workers=min(4, max(1, len(takes)))) as pool:
        reports = list(pool.map(_process_one, enumerate(takes, 1)))

    if use_whisper and reports:
        try:
            from faster_whisper import WhisperModel

            with GPUResourceLock():
                model = WhisperModel("small.en", device="cuda", compute_type="float16")
                segments, _ = model.transcribe(str(master_audio))
                words = [(seg.start, seg.end, seg.text.strip()) for seg in segments]
            for rep in reports:
                for shot in rep.shots:
                    hits = [txt for ws, we, txt in words if we >= shot.song_start and ws <= shot.song_end]
                    if hits:
                        shot.lyric_hint = " / ".join(hits)[:80]
        except Exception:
            pass

    # Write SHOT_CATALOG.md
    lines = [
        f"# Shot Catalog & Triage — `{master_audio.name}`",
        "",
        f"**Master Duration:** `{master_dur:.3f}s` (`{_fmt_time(master_dur)}`)",
        "",
        "## 1. Take Summary",
        "",
        "| File | Clip Dur | Exact Song Window | NCC Peak | Detected Cuts | Contact Sheet |",
        "| :--- | :---: | :---: | :---: | :---: | :--- |",
    ]
    for rep in reports:
        w0 = _fmt_time(rep.song_offset_s)
        w1 = _fmt_time(rep.song_offset_s + rep.duration_s)
        lines.append(
            f"| `{rep.take_file}` | `{rep.duration_s:.3f}s` | `{w0} – {w1}` | `{rep.ncc_peak:.4f}` | {len(rep.detected_cuts)} | `{rep.contact_sheet or 'N/A'}` |"
        )
    for rep in reports:
        lines.extend([
            "",
            f"## `{rep.take_file}`",
            "",
            "| ID | Clip Time | Song Time | Dur | Verdict / Notes | Lyric |",
            "| :--- | :---: | :---: | :---: | :--- | :--- |",
        ])
        for sh in rep.shots:
            lines.append(
                f"| `{sh.id}` | `{_fmt_time(sh.clip_start)}–{_fmt_time(sh.clip_end)}` | "
                f"`{_fmt_time(sh.song_start)}–{_fmt_time(sh.song_end)}` | `{sh.duration:.2f}s` | "
                f"`{sh.verdict}` — {sh.notes} | {sh.lyric_hint} |"
            )

    catalog_path = target_dir / "SHOT_CATALOG.md"
    catalog_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Starter timeline.yaml with KEEP (HERO) shots
    starter_clips: List[TimelineClip] = []
    cursor = 0.0
    for rep in reports:
        for sh in rep.shots:
            if sh.verdict == "KEEP (HERO)":
                dur = sh.duration
                starter_clips.append(
                    TimelineClip(
                        t_start=round(cursor, 3),
                        t_end=round(cursor + dur, 3),
                        src=rep.take_file.replace("\\", "/"),
                        src_start=sh.clip_start,
                        src_end=sh.clip_end,
                        camera_group=sh.id.lower(),
                        label=sh.id.lower(),
                    )
                )
                cursor += dur
    timeline_path = target_dir / "timeline_starter.yaml"
    MVTimelineSpec(
        char_id="AshE",
        title=master_audio.stem,
        master_audio=str(master_audio),
        output_mp4=str(target_dir / f"{master_audio.stem}_mv.mp4"),
        song_duration=round(master_dur, 3),
        clips=starter_clips,
    ).to_yaml(timeline_path)

    return {
        "reports": [r.model_dump() for r in reports],
        "catalog_path": str(catalog_path),
        "timeline_path": str(timeline_path),
    }
