"""
Subcommand 4: `sr6 media build-mv`

Deterministic 24fps integer-frame music video builder driven by `timeline.yaml`:
- Strict `validate_timeline()` invariants
- Parallel CPU FFmpeg segment encoding + optional 2-pass `vidstab`
- Pipelined native-FPS extraction -> single-GPU mutex RIFE (`rife-v4.6`) -> CPU encode
- Optional single-column Pillow Supporter Scroll epilogue
- Configurable CRF / audio bitrate encode (default CRF 24 / 128k AAC) + optional `--promo` (`720p <10MB`) + optional `--publish`
"""

from __future__ import annotations

import math
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePath
from typing import Any, Callable, Dict, List, Optional

from sr6core.media.gpu_lock import GPUResourceLock
from sr6core.media.models import MVTimelineSpec, ScrollSpec, TimelineClip
from sr6core.media.triage import probe_duration

_AUDIO_BITRATE_RE = re.compile(r"^[1-9]\d*[kKmM]?$")

SPEED_RAMP_CURVES: Dict[str, Callable[[float], float]] = {
    # Accelerates smoothly through the middle, slows gracefully out over the last second at scale
    "pan_surge": lambda u: 0.48 + 1.85 * (math.sin(math.pi * u) ** 2) * (1.0 - 0.35 * u),
    # Dramatic slow-mo snapping into hyper-speed on the beat
    "slow_snap_fast": lambda u: 0.45 + 1.75 * 0.5 * (1.0 + math.tanh(8.0 * (u - 0.48))),
    # Rushes in fast then brakes into silky slow-mo hero settle
    "fast_snap_slow": lambda u: 0.45 + 1.75 * 0.5 * (1.0 - math.tanh(8.0 * (u - 0.52))),
    # Brisk lead-up, silky slow-mo dip right over the first splash, accelerates back out
    "splash_dip": lambda u: 1.45 - 1.03 * math.exp(-((u - 0.38) / 0.16) ** 2),
    # Normal 1.0x entry snapping into ~2.0x double-time when "Go!" lands
    "go_double_time": lambda u: 1.0 + 1.05 * 0.5 * (1.0 + math.tanh(12.0 * (u - 0.22))),
}
_VALID_SPEED_RAMPS = frozenset({"", *SPEED_RAMP_CURVES})

SCROLL_FONT_CANDIDATES: Dict[str, tuple[str, ...]] = {
    "serif_bold": (
        r"C:\Windows\Fonts\georgiab.ttf",
        "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    ),
    "serif_italic": (
        r"C:\Windows\Fonts\georgiai.ttf",
        "/System/Library/Fonts/Supplemental/Georgia Italic.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    ),
    "mono": (
        r"C:\Windows\Fonts\consola.ttf",
        "/System/Library/Fonts/Menlo.ttc",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ),
}


def resolve_scroll_font(role: str, size: int) -> Any:
    """Load a cross-platform TrueType/OpenType font for `role`, falling back to Pillow's default."""
    from PIL import ImageFont

    for candidate in SCROLL_FONT_CANDIDATES.get(role, ()):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def build_scroll_lines(
    scroll: ScrollSpec,
    f_title: Any,
    f_sub: Any,
    f_hdr: Any,
    f_body: Any,
) -> tuple[List[tuple[str, Any, tuple[int, int, int], int]], int]:
    """Build ordered supporter-scroll draw entries and the Y offset of the GM stop block."""
    scroll_lines: List[tuple[str, Any, tuple[int, int, int], int]] = [
        (scroll.title, f_title, (248, 250, 252), 34),
    ]
    if scroll.subtitle:
        scroll_lines.append((scroll.subtitle, f_sub, (203, 213, 225), 52))

    if scroll.sections:
        for sec in scroll.sections:
            header = str(sec.get("header", ""))
            raw_color = sec.get("color", [226, 232, 240])
            color = (int(raw_color[0]), int(raw_color[1]), int(raw_color[2]))
            scroll_lines.append((header, f_hdr, color, 34))
            for item in sec.get("items", []):
                scroll_lines.append((str(item), f_body, (226, 232, 240), 26))
            scroll_lines.append(("", f_body, (0, 0, 0), 24))
    else:
        for line in scroll.lines:
            scroll_lines.append((line, f_body, (226, 232, 240), 26))

    if scroll_lines and scroll_lines[-1][0] == "":
        scroll_lines.pop()

    if scroll.gm_header or scroll.gm_names:
        scroll_lines.append(("", f_body, (0, 0, 0), 360))
        scroll_lines.append((scroll.gm_header, f_hdr, (252, 211, 77), 38))
        for gm in scroll.gm_names:
            scroll_lines.append((gm, f_body, (254, 243, 199), 28))
        gm_block_count = 1 + len(scroll.gm_names)
        gm_y_in_block = sum(sp for _, _, _, sp in scroll_lines[:-gm_block_count])
    else:
        gm_y_in_block = sum(sp for _, _, _, sp in scroll_lines)

    return scroll_lines, gm_y_in_block


def _validate_scroll(scroll: ScrollSpec, base_dir: Path, check_files: bool) -> None:
    if scroll.duration_s <= 0:
        raise ValueError(f"scroll.duration_s must be > 0 (got {scroll.duration_s}).")
    if scroll.scroll_end_s < 0 or scroll.scroll_end_s > scroll.duration_s:
        raise ValueError(
            f"scroll.scroll_end_s must be within [0, duration_s={scroll.duration_s}] "
            f"(got {scroll.scroll_end_s})."
        )
    if not scroll.audio_single_slice and (scroll.audio_loop_a_end <= 0 or scroll.audio_loop_b_end <= 0):
        raise ValueError("scroll.audio_loop_a_end and scroll.audio_loop_b_end must be > 0.")
    for idx, sec in enumerate(scroll.sections):
        if not isinstance(sec, dict):
            raise ValueError(f"scroll.sections[{idx}] must be a mapping.")
        if "color" in sec:
            raw_color = sec["color"]
            if (
                not isinstance(raw_color, (list, tuple))
                or len(raw_color) != 3
                or not all(
                    isinstance(c, int) and not isinstance(c, bool) and 0 <= c <= 255
                    for c in raw_color
                )
            ):
                raise ValueError(
                    f"scroll.sections[{idx}].color must be 3 RGB ints in 0..255 (got {raw_color!r})."
                )
        if "items" in sec and not isinstance(sec["items"], (list, tuple)):
            raise ValueError(f"scroll.sections[{idx}].items must be a list.")
    if check_files and scroll.inset_image:
        inset_path = (
            (base_dir / scroll.inset_image)
            if not Path(scroll.inset_image).is_absolute()
            else Path(scroll.inset_image)
        )
        if not inset_path.is_file():
            raise FileNotFoundError(f"Missing scroll inset_image: {inset_path}")


def validate_timeline(spec: MVTimelineSpec, base_dir: Path, check_files: bool = True) -> None:
    """Assert 0.000s drift, no gaps/overlaps, no clip reuse, min duration, camera variety, and encode/scroll config."""
    if not (0 <= spec.crf <= 51):
        raise ValueError(f"crf must be between 0 and 51 (got {spec.crf}).")
    if not _AUDIO_BITRATE_RE.match(spec.audio_bitrate):
        raise ValueError(
            f"Invalid audio_bitrate '{spec.audio_bitrate}' (expected e.g. '128k', '192k')."
        )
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
        if clip.speed_ramp not in _VALID_SPEED_RAMPS:
            raise ValueError(
                f"Invalid speed_ramp '{clip.speed_ramp}' on {clip.label or i} "
                f"(expected one of {sorted(_VALID_SPEED_RAMPS)})."
            )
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

    if spec.scroll and spec.scroll.enabled:
        _validate_scroll(spec.scroll, base_dir=base_dir, check_files=check_files)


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

    src = ((base_dir / clip.src) if not Path(clip.src).is_absolute() else Path(clip.src)).resolve()
    out_seg = out_seg.resolve()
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

    src = ((base_dir / clip.src) if not Path(clip.src).is_absolute() else Path(clip.src)).resolve()
    out_seg = out_seg.resolve()
    raw_dir = work_dir / f"rife_in_{idx:02d}"
    out_dir = work_dir / f"rife_out_{idx:02d}"
    shutil.rmtree(raw_dir, ignore_errors=True)
    shutil.rmtree(out_dir, ignore_errors=True)
    raw_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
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
    finally:
        shutil.rmtree(raw_dir, ignore_errors=True)
        shutil.rmtree(out_dir, ignore_errors=True)
    return out_seg


def _compute_ramp_indices(n_out: int, n_src: int, mode: str) -> List[int]:
    """Compute warped frame indices via integrated speed-weight CDF."""
    weight_fn = SPEED_RAMP_CURVES.get(mode)
    if weight_fn is None:
        raise ValueError(f"Unknown speed_ramp mode: {mode}")
    if n_out <= 1 or n_src <= 1:
        return [0] * max(0, n_out)

    steps = 1024
    cdf: List[float] = []
    acc = 0.0
    for k in range(steps):
        u = k / (steps - 1)
        acc += weight_fn(u)
        cdf.append(acc)
    cdf0 = cdf[0]
    span = cdf[-1] - cdf0
    norm_cdf = [(val - cdf0) / span for val in cdf]

    indices: List[int] = []
    last_step = steps - 1
    max_src = n_src - 1
    for i in range(n_out):
        target_u = i / (n_out - 1)
        pos = target_u * last_step
        lo = min(last_step, int(pos))
        hi = min(last_step, lo + 1)
        frac = pos - lo
        s = norm_cdf[lo] + (norm_cdf[hi] - norm_cdf[lo]) * frac
        indices.append(min(max_src, max(0, int(round(s * max_src)))))
    return indices


def _render_ramped_segment(
    idx: int,
    clip: TimelineClip,
    spec: MVTimelineSpec,
    base_dir: Path,
    work_dir: Path,
    rife_avail: bool,
    force: bool = False,
) -> Path:
    n_frames = round(clip.t_end * spec.fps) - round(clip.t_start * spec.fps)
    label = clip.label or f"clip_{idx:02d}"
    out_seg = work_dir / f"seg_{idx:02d}_{label}.mp4"
    if out_seg.exists() and not force:
        return out_seg

    src = ((base_dir / clip.src) if not Path(clip.src).is_absolute() else Path(clip.src)).resolve()
    out_seg = out_seg.resolve()
    raw_dir = work_dir / f"ramp_raw_{idx:02d}"
    rife_out_dir = work_dir / f"ramp_rife_{idx:02d}"
    warp_dir = work_dir / f"ramp_warp_{idx:02d}"
    for d in (raw_dir, rife_out_dir, warp_dir):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", str(src),
                "-vf", f"trim=start={clip.src_start}:end={clip.src_end},setpts=PTS-STARTPTS,scale={spec.width}:{spec.height}:flags=lanczos,setsar=1",
                "-fps_mode", "passthrough", str(raw_dir / "frame_%06d.png"),
            ],
            check=True,
        )
        raw_frames = sorted(raw_dir.glob("*.png"))
        if not raw_frames:
            raise RuntimeError(f"No frames extracted for ramped clip {label} ({src})")

        pool = raw_frames
        if rife_avail:
            k_frames = max(n_frames * 2, len(raw_frames) * 2)
            with GPUResourceLock():
                subprocess.run(
                    [
                        spec.rife_exe,
                        "-i", str(raw_dir), "-o", str(rife_out_dir),
                        "-n", str(k_frames), "-m", spec.rife_model,
                    ],
                    check=True,
                )
            rife_frames = sorted(rife_out_dir.glob("*.png"))
            if rife_frames:
                pool = rife_frames

        warp_indices = _compute_ramp_indices(n_frames, len(pool), clip.speed_ramp)
        for out_i, src_i in enumerate(warp_indices, start=1):
            dst_p = warp_dir / f"{out_i:08d}.png"
            shutil.copyfile(pool[src_i], dst_p)

        post_vf = f"{clip.fx},setsar=1" if clip.fx else "setsar=1"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-framerate", str(spec.fps), "-i", str(warp_dir / "%08d.png"),
                "-vf", post_vf,
                "-frames:v", str(n_frames), "-r", str(spec.fps),
                "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
                "-video_track_timescale", "24000", "-an", str(out_seg),
            ],
            check=True,
        )
    finally:
        for d in (raw_dir, rife_out_dir, warp_dir):
            shutil.rmtree(d, ignore_errors=True)
    return out_seg


def _render_supporter_scroll(
    spec: MVTimelineSpec,
    base_dir: Path,
    work_dir: Path,
    master_audio: Path,
    force: bool = False,
) -> tuple[Path, Path]:
    from PIL import Image, ImageDraw

    scroll = spec.scroll
    assert scroll is not None
    dur = scroll.duration_s
    n_frames = round(dur * spec.fps)
    ep_vid = work_dir / "seg_99_epilogue.mp4"
    ep_aud = work_dir / "epilogue_audio.wav"
    if ep_vid.exists() and ep_aud.exists() and not force:
        return ep_vid, ep_aud

    ep_dir = work_dir / "epilogue_frames"
    shutil.rmtree(ep_dir, ignore_errors=True)
    ep_dir.mkdir(parents=True, exist_ok=True)
    try:
        f_title = resolve_scroll_font("serif_bold", 22)
        f_sub = resolve_scroll_font("serif_italic", 18)
        f_hdr = resolve_scroll_font("serif_bold", 21)
        f_body = resolve_scroll_font("mono", 18)
        f_sign = resolve_scroll_font("serif_italic", 21)

        still = None
        sx = sy = sw = sh = 0
        if scroll.inset_image:
            inset_path = (
                (base_dir / scroll.inset_image)
                if not Path(scroll.inset_image).is_absolute()
                else Path(scroll.inset_image)
            )
            still = Image.open(inset_path).convert("RGB")
            still.thumbnail((500, 500))
            sw, sh = still.size
            sx, sy = 48, (spec.height - sh) // 2

        scroll_lines, gm_y_in_block = build_scroll_lines(
            scroll, f_title=f_title, f_sub=f_sub, f_hdr=f_hdr, f_body=f_body
        )
        start_y = 740
        stop_y = 220 - gm_y_in_block
        scroll_end_t = scroll.scroll_end_s
        cx = 910 if still is not None else spec.width // 2

        for f_idx in range(n_frames):
            t = f_idx / spec.fps
            frame = Image.new("RGB", (spec.width, spec.height), (11, 14, 20))
            draw = ImageDraw.Draw(frame)
            if still is not None:
                frame.paste(still, (sx, sy))
                draw.rectangle([sx - 2, sy - 2, sx + sw + 1, sy + sh + 1], outline=(100, 116, 139), width=2)

            prog = min(1.0, t / scroll_end_t) if scroll_end_t > 0 else 1.0
            cur_y = start_y + (stop_y - start_y) * prog
            y = cur_y
            for text, font, color, sp in scroll_lines:
                if text and -40 <= y <= spec.height + 20:
                    draw.text((cx, y), text, font=font, fill=color, anchor="ma")
                y += sp

            if scroll.signoff and t >= scroll_end_t + 0.4:
                alpha = min(1.0, (t - (scroll_end_t + 0.4)) / 1.4)
                c_sign = tuple(int(11 + (v - 11) * alpha) for v in (216, 180, 254))
                draw.text((cx, 395), scroll.signoff, font=f_sign, fill=c_sign, anchor="ma")

            if t < 1.0:
                fade = t / 1.0
                frame = Image.eval(frame, lambda p: int(p * fade))
            elif t > dur - 2.0:
                fade = max(0.0, (dur - t) / 2.0)
                frame = Image.eval(frame, lambda p: int(p * fade))

            frame.save(ep_dir / f"{f_idx + 1:08d}.png")

        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-framerate", str(spec.fps),
                "-i", str(ep_dir / "%08d.png"),
                "-r", str(spec.fps), "-frames:v", str(n_frames), "-video_track_timescale", "24000",
                "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
                "-an", str(ep_vid),
            ],
            check=True,
        )
    finally:
        shutil.rmtree(ep_dir, ignore_errors=True)

    target_in = 0.6 if scroll.audio_single_slice else 0.8
    target_out = 2.8 if scroll.audio_single_slice else 3.0
    fade_in_d = min(target_in, dur * 0.5)
    if dur >= target_in + 3.0:
        fade_out_d = target_out
        fade_out_st = dur - 3.0
    else:
        fade_out_d = min(target_out, dur * 0.5)
        fade_out_st = max(0.0, dur - fade_out_d)
    if scroll.audio_single_slice:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(master_audio),
                "-filter_complex",
                f"[0:a]atrim=0:{dur:.2f},asetpts=PTS-STARTPTS,"
                f"afade=t=in:st=0:d={fade_in_d:.2f},afade=t=out:st={fade_out_st:.2f}:d={fade_out_d:.2f}[a]",
                "-map", "[a]", "-t", f"{dur:.2f}",
                str(ep_aud),
            ],
            check=True,
        )
    else:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(master_audio), "-i", str(master_audio),
                "-filter_complex",
                f"[0:a]atrim=0:{scroll.audio_loop_a_end},asetpts=PTS-STARTPTS[a0];"
                f"[1:a]atrim=0:{scroll.audio_loop_b_end},asetpts=PTS-STARTPTS[a1];"
                f"[a0][a1]acrossfade=d=3.0:c1=tri:c2=tri,afade=t=in:st=0:d={fade_in_d:.2f},afade=t=out:st={fade_out_st:.2f}:d={fade_out_d:.2f}[a]",
                "-map", "[a]", "-t", f"{dur:.2f}",
                str(ep_aud),
            ],
            check=True,
        )
    return ep_vid, ep_aud


def _escape_ffmpeg_filter_path(path: PurePath) -> str:
    """Escape a filesystem path for FFmpeg filter arguments (Windows drive colons & quotes)."""
    posix = path.resolve().as_posix() if isinstance(path, Path) else path.as_posix()
    posix = posix.replace("\\", r"\\").replace(":", r"\:").replace("'", r"\'")
    return posix


def build_mv(
    timeline_path: Path,
    promo: bool = False,
    publish: bool = False,
    force: bool = False,
    validate_only: bool = False,
    promo_captions: Optional[Path] = None,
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
    ramp_jobs: List[tuple[int, TimelineClip]] = []
    cpu_jobs: List[tuple[int, TimelineClip]] = []
    for idx, clip in enumerate(spec.clips):
        dur = clip.t_end - clip.t_start
        avail = clip.src_end - clip.src_start
        if clip.speed_ramp:
            ramp_jobs.append((idx, clip))
        elif rife_avail and (clip.force_rife or dur > avail * 1.05):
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

    for idx, clip in ramp_jobs:
        seg_map[idx] = _render_ramped_segment(idx, clip, spec, base_dir, work_dir, rife_avail, force)

    ordered_segs = [seg_map[i] for i in range(len(spec.clips))]
    master_audio = (base_dir / spec.master_audio) if not Path(spec.master_audio).is_absolute() else Path(spec.master_audio)
    out_mp4 = (base_dir / spec.output_mp4) if not Path(spec.output_mp4).is_absolute() else Path(spec.output_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    mux_audio = master_audio
    if spec.scroll and spec.scroll.enabled:
        ep_vid, ep_aud = _render_supporter_scroll(
            spec, base_dir=base_dir, work_dir=work_dir, master_audio=master_audio, force=force
        )
        ordered_segs.append(ep_vid)
        mux_audio = work_dir / "full_audio.m4a"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(master_audio), "-i", str(ep_aud),
                "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1[a]",
                "-map", "[a]", "-c:a", "aac", "-b:a", "192k",
                str(mux_audio),
            ],
            check=True,
        )

    concat_file = work_dir / "concat.txt"
    concat_file.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in ordered_segs) + "\n",
        encoding="utf-8",
    )

    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_file),
            "-i", str(mux_audio),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "slow", "-crf", str(spec.crf), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", spec.audio_bitrate, "-movflags", "+faststart",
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
        vf = "scale=1280:720"
        ass_candidate: Optional[Path] = promo_captions
        if ass_candidate is None and spec.captions_ass:
            raw_ass = Path(spec.captions_ass)
            ass_candidate = raw_ass if raw_ass.is_absolute() else (base_dir / raw_ass)
        if ass_candidate is not None:
            if not ass_candidate.is_file():
                raise FileNotFoundError(f"Promo ASS captions file not found: {ass_candidate}")
            vf = f"scale=1280:720,ass='{_escape_ffmpeg_filter_path(ass_candidate)}'"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", str(out_mp4),
                "-vf", vf, "-c:v", "libx264", "-preset", "slow", "-crf", "28",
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
