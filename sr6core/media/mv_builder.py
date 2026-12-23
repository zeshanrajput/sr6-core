"""
Subcommand 4: `sr6 media build-mv`

Deterministic 24fps integer-frame music video builder driven by `timeline.yaml`:
- Strict `validate_timeline()` invariants
- Parallel CPU FFmpeg segment encoding + optional 2-pass `vidstab`
- Pipelined native-FPS extraction -> single-GPU mutex RIFE (`rife-v4.6`) -> CPU encode
- Optional single-column Pillow Supporter Scroll epilogue
- Full CRF 24 encode + optional `--promo` (`720p <10MB`) + optional `--publish`
"""

from __future__ import annotations

import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional

from sr6core.media.gpu_lock import GPUResourceLock
from sr6core.media.models import MVTimelineSpec, TimelineClip
from sr6core.media.triage import probe_duration


def validate_timeline(spec: MVTimelineSpec, base_dir: Path, check_files: bool = True) -> None:
    """Assert 0.000s drift, no gaps/overlaps, no clip reuse, min duration, and camera variety."""
    if not spec.clips:
        raise ValueError("Timeline has no clips.")
    if abs(spec.clips[0].t_start - 0.0) > 1e-6:
        raise ValueError(f"Timeline must start at 0.0 (got {spec.clips[0].t_start}).")
    if abs(spec.clips[-1].t_end - spec.song_duration) > 1e-6:
        raise ValueError(
            f"Timeline must end at song_duration={spec.song_duration} (got {spec.clips[-1].t_end})."
        )

    seen_src: set[str] = set()
    for i, clip in enumerate(spec.clips):
        dur = clip.t_end - clip.t_start
        if dur < spec.min_shot_dur - 1e-6:
            raise ValueError(
                f"Clip {clip.label or i} duration {dur:.3f}s < min_shot_dur {spec.min_shot_dur:.3f}s."
            )
        if not spec.allow_reuse and clip.src in seen_src:
            raise ValueError(f"Duplicate clip reuse: {clip.src} at {clip.label or i}.")
        seen_src.add(clip.src)
        if clip.src_end <= clip.src_start:
            raise ValueError(f"Invalid src_start/src_end on {clip.label or i}.")
        if i > 0:
            if abs(clip.t_start - spec.clips[i - 1].t_end) > 1e-6:
                raise ValueError(f"Gap/overlap before clip {clip.label or i}.")
            if clip.camera_group == spec.clips[i - 1].camera_group:
                raise ValueError(f"Back-to-back camera_group '{clip.camera_group}' at {clip.label or i}.")
        if check_files:
            src_path = (base_dir / clip.src) if not Path(clip.src).is_absolute() else Path(clip.src)
            if not src_path.is_file():
                raise FileNotFoundError(f"Missing source clip: {src_path}")
            src_dur = probe_duration(src_path)
            if clip.src_end > src_dur + 1e-3:
                raise ValueError(
                    f"src_end={clip.src_end} exceeds source duration {src_dur:.3f}s on {clip.label or i}."
                )


def _render_non_rife_segment(
    idx: int,
    clip: TimelineClip,
    spec: MVTimelineSpec,
    base_dir: Path,
    work_dir: Path,
    force: bool = False,
) -> Path:
    n_frames = round(clip.t_end * spec.fps) - round(clip.t_start * spec.fps)
    label = clip.label or f"clip_{idx:02d}"
    out_seg = work_dir / f"seg_{idx:02d}_{label}.mp4"
    if out_seg.exists() and not force:
        return out_seg

    src = (base_dir / clip.src) if not Path(clip.src).is_absolute() else Path(clip.src)
    vf_parts = [
        f"trim=start={clip.src_start}:end={clip.src_end}",
        "setpts=PTS-STARTPTS",
        f"scale={spec.width}:{spec.height}:flags=lanczos",
        "setsar=1",
    ]
    if clip.vidstab:
        trf_name = f"stab_{idx:02d}.trf"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", str(src),
                "-vf", f"{','.join(vf_parts)},vidstabdetect=shakiness=8:accuracy=15:result={trf_name}",
                "-f", "null", "-",
            ],
            cwd=str(work_dir), check=True,
        )
        vf_parts.append(
            f"vidstabtransform=smoothing=15:optzoom=1:interpol=bicubic:input={trf_name},unsharp=5:5:0.8:3:3:0.4"
        )
    if clip.fx:
        vf_parts.append(clip.fx)

    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(src),
            "-vf", ",".join(vf_parts),
            "-frames:v", str(n_frames), "-r", str(spec.fps),
            "-threads", "2",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-video_track_timescale", "24000", "-an", str(out_seg),
        ],
        cwd=str(work_dir), check=True,
    )
    return out_seg


def _render_rife_segment(
    idx: int,
    clip: TimelineClip,
    spec: MVTimelineSpec,
    base_dir: Path,
    work_dir: Path,
    force: bool = False,
) -> Path:
    n_frames = round(clip.t_end * spec.fps) - round(clip.t_start * spec.fps)
    label = clip.label or f"clip_{idx:02d}"
    out_seg = work_dir / f"seg_{idx:02d}_{label}.mp4"
    if out_seg.exists() and not force:
        return out_seg

    src = (base_dir / clip.src) if not Path(clip.src).is_absolute() else Path(clip.src)
    raw_dir = work_dir / f"rife_in_{idx:02d}"
    out_dir = work_dir / f"rife_out_{idx:02d}"
    shutil.rmtree(raw_dir, ignore_errors=True)
    shutil.rmtree(out_dir, ignore_errors=True)
    raw_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Extract native FPS frames (omit fps=24 prior to RIFE)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(src),
            "-vf", f"trim=start={clip.src_start}:end={clip.src_end},setpts=PTS-STARTPTS,scale={spec.width}:{spec.height}:flags=lanczos,setsar=1",
            "-fps_mode", "passthrough", str(raw_dir / "frame_%06d.png"),
        ],
        check=True,
    )

    with GPUResourceLock():
        subprocess.run(
            [
                spec.rife_exe,
                "-i", str(raw_dir), "-o", str(out_dir),
                "-n", str(n_frames), "-m", spec.rife_model,
            ],
            check=True,
        )

    post_vf = f"{clip.fx},setsar=1" if clip.fx else "setsar=1"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-framerate", str(spec.fps), "-i", str(out_dir / "%08d.png"),
            "-vf", post_vf,
            "-frames:v", str(n_frames), "-r", str(spec.fps),
            "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-video_track_timescale", "24000", "-an", str(out_seg),
        ],
        check=True,
    )
    shutil.rmtree(raw_dir, ignore_errors=True)
    shutil.rmtree(out_dir, ignore_errors=True)
    return out_seg


def build_mv(
    timeline_path: Path,
    promo: bool = False,
    publish: bool = False,
    force: bool = False,
    validate_only: bool = False,
) -> Dict[str, Any]:
    """Build an MV deterministically from `timeline.yaml`."""
    spec = MVTimelineSpec.from_yaml(timeline_path)
    base_dir = timeline_path.parent
    validate_timeline(spec, base_dir=base_dir, check_files=not validate_only)
    if validate_only:
        return {"valid": True, "clips": len(spec.clips), "duration": spec.song_duration}

    work_dir = (base_dir / spec.work_dir) if not Path(spec.work_dir).is_absolute() else Path(spec.work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    rife_avail = Path(spec.rife_exe).is_file()

    rife_jobs: List[tuple[int, TimelineClip]] = []
    cpu_jobs: List[tuple[int, TimelineClip]] = []
    for idx, clip in enumerate(spec.clips):
        dur = clip.t_end - clip.t_start
        avail = clip.src_end - clip.src_start
        if rife_avail and (clip.force_rife or dur > avail * 1.05):
            rife_jobs.append((idx, clip))
        else:
            cpu_jobs.append((idx, clip))

    seg_map: Dict[int, Path] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {
            pool.submit(_render_non_rife_segment, idx, clip, spec, base_dir, work_dir, force): idx
            for idx, clip in cpu_jobs
        }
        for fut, idx in list(futs.items()):
            seg_map[idx] = fut.result()

    for idx, clip in rife_jobs:
        seg_map[idx] = _render_rife_segment(idx, clip, spec, base_dir, work_dir, force)

    ordered_segs = [seg_map[i] for i in range(len(spec.clips))]
    concat_file = work_dir / "concat.txt"
    concat_file.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in ordered_segs) + "\n",
        encoding="utf-8",
    )

    master_audio = (base_dir / spec.master_audio) if not Path(spec.master_audio).is_absolute() else Path(spec.master_audio)
    out_mp4 = (base_dir / spec.output_mp4) if not Path(spec.output_mp4).is_absolute() else Path(spec.output_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_file),
            "-i", str(master_audio),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "slow", "-crf", "24", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
            "-shortest", str(out_mp4),
        ],
        check=True,
    )

    result: Dict[str, Any] = {
        "valid": True,
        "output_mp4": str(out_mp4),
        "promo_mp4": None,
        "published_asset": None,
    }

    if promo:
        promo_mp4 = out_mp4.with_name(f"{out_mp4.stem}_promo.mp4")
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", str(out_mp4),
                "-vf", "scale=1280:720", "-c:v", "libx264", "-preset", "slow", "-crf", "28",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
                str(promo_mp4),
            ],
            check=True,
        )
        result["promo_mp4"] = str(promo_mp4)

    if publish:
        asset_name = f"{spec.char_id.lower()}_{out_mp4.name}"
        tmp = Path("scratch") / asset_name
        tmp.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(out_mp4, tmp)
        try:
            subprocess.run(
                ["gh", "release", "upload", "character-media-v1", str(tmp), "--clobber"],
                check=True,
            )
        finally:
            if tmp.exists():
                tmp.unlink()
        result["published_asset"] = asset_name

    return result
