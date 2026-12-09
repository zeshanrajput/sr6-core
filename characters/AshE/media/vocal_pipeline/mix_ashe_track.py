"""Multi-stem mixer and masterer for @AshE_Official tracks.

Mixes SynthV vocal stems (with optional diaphragm_warm / cyberpunk vocal chains)
and backing stems (Surge XT / sfizz WAVs or Lyria instrumentals) into a
-16 LUFS 44.1 kHz AAC .m4a master ready for character-media-v1.
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from process_aisling_vocal import PRESETS


def parse_stem_spec(spec: str) -> tuple[Path, float, float]:
    """Parse '<path>[:gain_db[:pan]]' into (Path, gain_db, pan in -1..1)."""
    parts = spec.split(":")
    # Handle Windows drive letter like C:\...
    if len(parts[0]) == 1 and parts[0].isalpha() and len(parts) >= 2:
        path_str = f"{parts[0]}:{parts[1]}"
        rest = parts[2:]
    else:
        path_str = parts[0]
        rest = parts[1:]
    gain_db = float(rest[0]) if len(rest) >= 1 and rest[0] else 0.0
    pan = max(-1.0, min(1.0, float(rest[1]))) if len(rest) >= 2 and rest[1] else 0.0
    return Path(path_str), gain_db, pan


def mix_track(
    vocals: list[tuple[Path, float, float]],
    backings: list[tuple[Path, float, float]],
    vocal_preset: str,
    out_m4a: Path,
    live_mall: bool = False,
) -> None:
    if not vocals and not backings:
        raise ValueError("Provide at least one --vocal or --backing stem.")

    cmd = ["ffmpeg", "-y"]
    filter_parts: list[str] = []
    mix_labels: list[str] = []
    idx = 0

    for path, gain_db, pan in vocals:
        if not path.exists():
            raise FileNotFoundError(f"Vocal stem not found: {path}")
        cmd.extend(["-i", str(path)])
        label = f"v{idx}"
        left_g = round(min(1.0, 1.0 - pan), 3)
        right_g = round(min(1.0, 1.0 + pan), 3)
        pan_filter = f"pan=stereo|c0={left_g}*c0|c1={right_g}*c0"
        if vocal_preset != "raw":
            base = PRESETS[vocal_preset].split(",loudnorm=")[0]
            chain = f"{base},volume={gain_db}dB,{pan_filter}"
        else:
            chain = f"volume={gain_db}dB,{pan_filter}"
        filter_parts.append(f"[{idx}:a]{chain}[{label}]")
        mix_labels.append(f"[{label}]")
        idx += 1

    for path, gain_db, _pan in backings:
        if not path.exists():
            raise FileNotFoundError(f"Backing stem not found: {path}")
        cmd.extend(["-i", str(path)])
        label = f"b{idx}"
        filter_parts.append(f"[{idx}:a]equalizer=f=2400:t=q:w=1.0:g=-2.5,volume={gain_db}dB,aformat=channel_layouts=stereo[{label}]")
        mix_labels.append(f"[{label}]")
        idx += 1

    if live_mall:
        # Subtle mall atrium concourse murmur (louder in 0-6s intro, ducks under singing)
        filter_parts.append(
            "anoisesrc=c=pink:r=44100:a=0.04:d=76,"
            "highpass=f=220,lowpass=f=1400,"
            "volume='if(lt(t,5.5),0.55,0.20)':eval=frame,"
            "afade=t=in:st=0:d=0.8,afade=t=out:st=73:d=3,aformat=channel_layouts=stereo[mall]"
        )
        mix_labels.append("[mall]")

    n_inputs = len(mix_labels)
    bus_glue = "highpass=f=90,aecho=0.85:0.88:42|88:0.16|0.10," if live_mall else ""
    if n_inputs == 1:
        filter_parts.append(f"{mix_labels[0]}{bus_glue}loudnorm=I=-16:TP=-1.5:LRA=16[out]")
    else:
        joined = "".join(mix_labels)
        filter_parts.append(f"{joined}amix=inputs={n_inputs}:normalize=0:duration=longest,{bus_glue}atrim=0:78,loudnorm=I=-16:TP=-1.5:LRA=16[out]")

    out_m4a.parent.mkdir(parents=True, exist_ok=True)
    cmd.extend([
        "-filter_complex",
        ";".join(filter_parts),
        "-map",
        "[out]",
        "-ac",
        "2",
        "-ar",
        "44100",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        str(out_m4a),
    ])
    subprocess.run(cmd, check=True)
    print(f"Mastered {out_m4a} ({out_m4a.stat().st_size} bytes)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Mix AshE vocal and backing stems into .m4a master.")
    parser.add_argument("--vocal", action="append", default=[], help="Vocal stem '<path>[:gain_db]' (repeatable).")
    parser.add_argument("--backing", action="append", default=[], help="Backing stem '<path>[:gain_db]' (repeatable).")
    parser.add_argument(
        "--vocal-preset",
        choices=["diaphragm_warm", "cyberpunk", "raw"],
        default="diaphragm_warm",
        help="Vocal chain applied to vocal stems (default: diaphragm_warm).",
    )
    parser.add_argument(
        "--live-mall",
        action="store_true",
        help="Add subtle mall atrium murmur + shared glass-and-tile room glue.",
    )
    parser.add_argument("--out", type=Path, required=True, help="Output .m4a path.")
    args = parser.parse_args()

    vocals = [parse_stem_spec(s) for s in args.vocal]
    backings = [parse_stem_spec(s) for s in args.backing]
    mix_track(vocals, backings, args.vocal_preset, args.out, live_mall=args.live_mall)


if __name__ == "__main__":
    main()
