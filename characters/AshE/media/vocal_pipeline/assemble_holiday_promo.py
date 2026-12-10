"""Assemble AshE's holiday promo rough-cut reel with SMPTE bars, slate, and ducked soundtrack."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[4]
SCRATCH = ROOT / "scratch"
MEDIA_DIR = ROOT / "characters" / "AshE" / "media"
DOWNLOADS = Path(r"C:\Users\zesha\Downloads")

AUDIO_BED = MEDIA_DIR / "god_rest_ye_merry.m4a"
OUTPUT_MP4 = MEDIA_DIR / "god_rest_ye_merry_promo.mp4"
FONT_PATH = r"C\:/Windows/Fonts/consola.ttf"

CLIPS = [
    (
        DOWNLOADS / "Woman_playing_acoustic_guitar_mall_4263c243_1080p.mp4",
        "CAM A // AISLING ACOUSTIC",
        0.0,
        7.85,
        False,
    ),
    (
        DOWNLOADS / "Woman_playing_keytar_synthesizer_0303993c_1080p.mp4",
        "CAM B // ETAIN KEYTAR",
        8.0,
        7.93,
        True,
    ),
    (
        DOWNLOADS / "Twins_singing_and_playing_guitar_527899c3_1080p.mp4",
        "CAM C // DUET TAKE 03",
        16.0,
        7.93,
        False,
    ),
    (
        DOWNLOADS / "Musicians_performing_in_mall_atrium_dc734c26_1080p.mp4",
        "CAM D // ATRIUM WIDE",
        24.0,
        7.85,
        False,
    ),
]


def run_ffmpeg(args: list[str]) -> None:
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args]
    subprocess.run(cmd, check=True)


def synthesize_slate_audio(out_wav: Path, duration: float = 1.2, sr: int = 48000) -> None:
    """Synthesize 1.2s stereo room tone with a sharp wood-clapper transient at 0.55s."""
    n_samples = int(duration * sr)
    rng = np.random.default_rng(42)
    room = rng.normal(0.0, 0.0025, size=n_samples)

    clap_idx = int(0.55 * sr)
    clap_len = int(0.08 * sr)
    t = np.arange(clap_len) / sr
    wood_body = (
        0.65 * np.sin(2 * np.pi * 1150 * t) * np.exp(-t * 95)
        + 0.45 * np.sin(2 * np.pi * 2400 * t) * np.exp(-t * 140)
        + 0.55 * rng.normal(0.0, 1.0, size=clap_len) * np.exp(-t * 180)
    )
    mono = room.copy()
    mono[clap_idx : clap_idx + clap_len] += np.clip(wood_body, -0.95, 0.95)
    stereo = np.column_stack([mono, mono]).astype(np.float32)
    sf.write(out_wav, stereo, sr)


def render_bars(out_mp4: Path, duration: float, label: str = "") -> None:
    vf = (
        f"drawbox=x=0:y=0:w=iw:h=ih:color=black@0.25:t=fill,"
        f"drawtext=fontfile='{FONT_PATH}':text='{label}':"
        f"fontcolor=white:fontsize=36:box=1:boxcolor=black@0.75:boxborderw=12:"
        f"x=(w-text_w)/2:y=h-120"
        if label
        else "null"
    )
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"smptebars=size=1920x1080:rate=24:duration={duration}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=1000:sample_rate=48000:duration={duration}",
            "-vf",
            vf,
            "-af",
            "volume=-14dB,aformat=channel_layouts=stereo",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            str(out_mp4),
        ]
    )


def render_slate(out_mp4: Path, slate_wav: Path) -> None:
    vf = (
        f"drawbox=x=160:y=160:w=1600:h=760:color=0x111111@0.95:t=fill,"
        f"drawbox=x=160:y=160:w=1600:h=760:color=white@0.85:t=4,"
        f"drawtext=fontfile='{FONT_PATH}':text='ASHE // HOLIDAY PROMO (ROUGH CUT)':"
        f"fontcolor=white:fontsize=48:x=220:y=240,"
        f"drawtext=fontfile='{FONT_PATH}':text='PROD\\: MALL ATRIUM POP-UP   DIR\\: ETAIN   ED\\: AISLING':"
        f"fontcolor=0xcccccc:fontsize=30:x=220:y=340,"
        f"drawtext=fontfile='{FONT_PATH}':text='AUDIO\\: 48kHz STEREO + LIVE MIC   FPS\\: 24':"
        f"fontcolor=0xaaaaaa:fontsize=28:x=220:y=410,"
        f"drawtext=fontfile='{FONT_PATH}':text='CLACK!':fontcolor=0xff4444:fontsize=72:"
        f"x=(w-text_w)/2:y=620:enable='between(t,0.55,0.85)'"
    )
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "color=c=0x0a0a0a:s=1920x1080:r=24:d=1.2",
            "-i",
            str(slate_wav),
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-shortest",
            str(out_mp4),
        ]
    )


def render_take(
    clip_path: Path,
    cam_label: str,
    bed_offset: float,
    duration: float,
    out_mp4: Path,
    mute_clip_audio: bool = False,
) -> None:
    vf = (
        f"scale=1920:1080:force_original_aspect_ratio=decrease,"
        f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=24,format=yuv420p,"
        f"drawtext=fontfile='{FONT_PATH}':text='● REC':"
        f"fontcolor=0xff3333:fontsize=34:box=1:boxcolor=black@0.55:boxborderw=10:"
        f"x=60:y=50:enable='lt(mod(t,1.0),0.7)',"
        f"drawtext=fontfile='{FONT_PATH}':text='{cam_label}':"
        f"fontcolor=white:fontsize=28:box=1:boxcolor=black@0.55:boxborderw=10:"
        f"x=220:y=53,"
        f"drawtext=fontfile='{FONT_PATH}':text='%{{pts\\:hms}}':"
        f"fontcolor=white:fontsize=30:box=1:boxcolor=black@0.55:boxborderw=10:"
        f"x=w-text_w-60:y=50"
    )
    if mute_clip_audio:
        af = (
            f"[1:a]atrim=start={bed_offset}:duration={duration},asetpts=PTS-STARTPTS,"
            f"volume=0.9,aformat=sample_rates=48000:channel_layouts=stereo[aout]"
        )
    else:
        af = (
            f"[1:a]atrim=start={bed_offset}:duration={duration},asetpts=PTS-STARTPTS,"
            f"volume=0.42,aformat=sample_rates=48000:channel_layouts=stereo[bed];"
            f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit=2[vox_key][vox_mix];"
            f"[bed][vox_key]sidechaincompress=threshold=0.03:ratio=4:attack=20:release=250[ducked];"
            f"[ducked][vox_mix]amix=inputs=2:duration=shortest:normalize=0[aout]"
        )
    run_ffmpeg(
        [
            "-i",
            str(clip_path),
            "-i",
            str(AUDIO_BED),
            "-filter_complex",
            f"[0:v]{vf}[vout];{af}",
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-shortest",
            str(out_mp4),
        ]
    )


def main() -> None:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    slate_wav = SCRATCH / "slate_audio.wav"
    synthesize_slate_audio(slate_wav)

    segments: list[Path] = []

    cold_bars = SCRATCH / "promo_seg_00_cold_bars.mp4"
    render_bars(cold_bars, 0.7)
    segments.append(cold_bars)

    slate = SCRATCH / "promo_seg_01_slate.mp4"
    render_slate(slate, slate_wav)
    segments.append(slate)

    for idx, (clip_path, label, offset, dur, mute_clip) in enumerate(CLIPS, start=1):
        take_out = SCRATCH / f"promo_seg_{idx:02d}_take.mp4"
        render_take(clip_path, label, offset, dur, take_out, mute_clip_audio=mute_clip)
        segments.append(take_out)

        if idx < len(CLIPS):
            flash_out = SCRATCH / f"promo_seg_{idx:02d}_flash.mp4"
            render_bars(flash_out, 0.28)
            segments.append(flash_out)

    end_bars = SCRATCH / "promo_seg_99_end_bars.mp4"
    render_bars(end_bars, 0.9, "END OF REEL // UPLOADED BY ASH (SORRY E!!)")
    segments.append(end_bars)

    concat_list = SCRATCH / "promo_seg_concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{seg.as_posix()}'" for seg in segments),
        encoding="utf-8",
    )

    run_ffmpeg(
        [
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            str(OUTPUT_MP4),
        ]
    )

    for p in [*segments, concat_list, slate_wav]:
        if p.exists():
            os.remove(p)

    print(f"Assembled {OUTPUT_MP4}")


if __name__ == "__main__":
    main()
