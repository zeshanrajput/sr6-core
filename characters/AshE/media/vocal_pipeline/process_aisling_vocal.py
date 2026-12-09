"""Reusable ffmpeg vocal-chain processor for Aisling (@AshE_Official).

Applies Aisling's Man-at-Arms audio diaphragm & optional cyberpunk/vocaloid
shimmer presets to a raw OpenUtau WAV export and outputs 44.1 kHz AAC .m4a files.
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

PRESETS: dict[str, str] = {
    # Warm Ceramic / Raw Late-Night:
    # highpass 85Hz, subtle warmth + 3.2kHz presence, gentle ceramic room reflection,
    # light compression, and -16 LUFS loudness normalization.
    "diaphragm": (
        "highpass=f=85,"
        "equalizer=f=240:t=q:w=1.2:g=1.5,"
        "equalizer=f=3200:t=q:w=1.4:g=2.5,"
        "aecho=0.8:0.88:18:0.18,"
        "acompressor=threshold=-20dB:ratio=2.5:attack=15:release=120,"
        "loudnorm=I=-16:TP=-1.5:LRA=11"
    ),
    # Warm Ceramic / Intimate Close-Mic (tamed brightness, wide dynamic range):
    "diaphragm_warm": (
        "highpass=f=80,"
        "equalizer=f=210:t=q:w=1.1:g=2.0,"
        "equalizer=f=3600:t=q:w=1.4:g=-1.5,"
        "lowpass=f=7800,"
        "aecho=0.8:0.88:16:0.12,"
        "acompressor=threshold=-14dB:ratio=1.3:attack=20:release=160,"
        "loudnorm=I=-17:TP=-1.5:LRA=18,"
        "apad=pad_dur=2.0"
    ),
    # Raw Synthetic / Vocaloid Shimmer:
    # diaphragm foundation + delicate stereo chorus shimmer and subtle air edge.
    "cyberpunk": (
        "highpass=f=85,"
        "equalizer=f=240:t=q:w=1.2:g=1.0,"
        "equalizer=f=3400:t=q:w=1.3:g=3.0,"
        "equalizer=f=9500:t=q:w=1.5:g=2.0,"
        "chorus=0.5:0.9:45|55:0.35|0.35:0.25|0.25:1.8|2.1,"
        "aecho=0.8:0.88:22:0.22,"
        "acompressor=threshold=-20dB:ratio=3.0:attack=12:release=100,"
        "loudnorm=I=-16:TP=-1.5:LRA=11"
    ),
    # Noir Cyberpunk (Lana Del Rey / Late-Night Shadowrun):
    # warm low-mid chest bloom, dark vintage mic rolloff, lush cavernous dark hall echo,
    # and a 2.5s lingering dead-air tail.
    "noir_cyberpunk": (
        "highpass=f=75,"
        "equalizer=f=200:t=q:w=1.1:g=2.5,"
        "equalizer=f=2800:t=q:w=1.3:g=1.5,"
        "lowpass=f=8500,"
        "aecho=0.8:0.85:55|110:0.28|0.18,"
        "acompressor=threshold=-14dB:ratio=1.3:attack=20:release=160,"
        "loudnorm=I=-16:TP=-1.5:LRA=18,"
        "apad=pad_dur=2.5"
    ),
}


def process_vocal(input_wav: Path, preset: str, out_dir: Path) -> list[Path]:
    """Run ffmpeg with the requested preset(s) and return output .m4a paths."""
    if not input_wav.exists():
        raise FileNotFoundError(f"Input WAV not found: {input_wav}")

    out_dir.mkdir(parents=True, exist_ok=True)
    targets = (
        list(PRESETS.keys())
        if preset == "all"
        else (["diaphragm", "cyberpunk"] if preset == "both" else [preset])
    )
    outputs: list[Path] = []

    for name in targets:
        out_path = out_dir / f"{input_wav.stem}_{name}.m4a"
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(input_wav),
            "-af",
            PRESETS[name],
            "-ar",
            "44100",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(out_path),
        ]
        subprocess.run(cmd, check=True)
        outputs.append(out_path)
    return outputs


def main() -> None:
    parser = argparse.ArgumentParser(description="Process Aisling raw WAV vocal through ffmpeg presets.")
    parser.add_argument("input_wav", type=Path, help="Path to raw WAV exported from OpenUtau.")
    parser.add_argument(
        "--preset",
        choices=["diaphragm", "diaphragm_warm", "cyberpunk", "noir_cyberpunk", "both", "all"],
        default="all",
        help="Vocal chain preset to render (default: all).",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Output directory (defaults to input_wav's parent).",
    )
    args = parser.parse_args()
    out_dir = args.out_dir or args.input_wav.parent
    outputs = process_vocal(args.input_wav, args.preset, out_dir)
    for path in outputs:
        print(f"Wrote {path} ({path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
