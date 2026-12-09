"""Headless MIDI + SoundFont/pedalboard backing-track renderer for @AshE_Official.

Uses FluidSynth + GeneralUser-GS.sf2 for acoustic guitar, piano, cello/strings,
synth pads, bass, and drums, followed by Spotify `pedalboard` studio FX.
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

import mido
import numpy as np
from pedalboard import Compressor, HighpassFilter, Limiter, LowShelfFilter, LowpassFilter, Pedalboard, Reverb
from pedalboard.io import AudioFile

SAMPLE_RATE = 44100
DEFAULT_FLUIDSYNTH = Path(r"C:\Tools\FluidSynth\fluidsynth-v2.6.3-win10-x64-cpp11\bin\fluidsynth.exe")
HQ_SF2 = Path(r"C:\Tools\SoundFonts\MuseScore_General.sf2")
FALLBACK_SF2 = Path(r"C:\Tools\SoundFonts\GeneralUser-GS.sf2")
DEFAULT_SF2 = HQ_SF2 if HQ_SF2.exists() else FALLBACK_SF2


def render_midi_sf2(
    midi_path: Path,
    out_wav: Path,
    sf2_path: Path = DEFAULT_SF2,
    fluidsynth_exe: Path = DEFAULT_FLUIDSYNTH,
    reverb_wet: float = 0.20,
    warm_lowpass_hz: float = 11000.0,
) -> tuple[float, float]:
    """Render a .mid file via FluidSynth + GeneralUser-GS.sf2 and polish with pedalboard."""
    if not fluidsynth_exe.exists():
        raise FileNotFoundError(f"FluidSynth not found at {fluidsynth_exe}")
    if not sf2_path.exists():
        raise FileNotFoundError(f"SoundFont not found at {sf2_path}")
    if not midi_path.exists():
        raise FileNotFoundError(f"MIDI file not found: {midi_path}")

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    raw_wav = out_wav.with_name(f"{out_wav.stem}_raw.wav")

    cmd = [
        str(fluidsynth_exe),
        "-ni",
        "-g",
        "0.8",
        "-r",
        str(SAMPLE_RATE),
        "-F",
        str(raw_wav),
        str(sf2_path),
        str(midi_path),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    with AudioFile(str(raw_wav)) as f:
        audio = f.read(f.frames)
    raw_wav.unlink(missing_ok=True)

    fx = Pedalboard([
        HighpassFilter(cutoff_frequency_hz=45.0),
        LowShelfFilter(cutoff_frequency_hz=200.0, gain_db=1.5),
        LowpassFilter(cutoff_frequency_hz=warm_lowpass_hz),
        Compressor(threshold_db=-18.0, ratio=2.0, attack_ms=15.0, release_ms=150.0),
        Reverb(room_size=0.52, damping=0.50, wet_level=max(reverb_wet, 0.24), dry_level=1.0),
        Limiter(threshold_db=-1.0),
    ])
    audio = fx(audio, SAMPLE_RATE)

    with AudioFile(str(out_wav), "w", SAMPLE_RATE, audio.shape[0]) as f:
        f.write(audio)

    rms = float(np.sqrt(np.mean(audio ** 2)))
    peak = float(np.max(np.abs(audio)))
    return rms, peak


def run_smoke_test(out_wav: Path, sf2_path: Path) -> None:
    """Generate a 6s fingerpicked acoustic guitar + warm cello ballad progression."""
    mid = mido.MidiFile(ticks_per_beat=480)
    guitar = mido.MidiTrack()
    cello = mido.MidiTrack()
    mid.tracks.extend([guitar, cello])

    # 66 BPM
    guitar.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(66), time=0))
    # Channel 0: Acoustic Guitar (Steel) = GM program 25
    guitar.append(mido.Message("program_change", channel=0, program=25, time=0))
    # Channel 1: Cello = GM program 42
    cello.append(mido.Message("program_change", channel=1, program=42, time=0))

    # G major -> D/F# -> Em -> Cadd9
    arpeggios = [
        ([43, 55, 59, 62, 67, 59], 43),
        ([42, 54, 57, 62, 66, 57], 42),
        ([40, 52, 55, 59, 64, 55], 40),
        ([48, 55, 60, 62, 64, 60], 48),
    ]
    for arp, bass in arpeggios:
        for i, note in enumerate(arp):
            vel = 68 if i == 0 else 56
            guitar.append(mido.Message("note_on", channel=0, note=note, velocity=vel, time=0 if i == 0 else 240))
            guitar.append(mido.Message("note_off", channel=0, note=note, velocity=0, time=240))
        cello.append(mido.Message("note_on", channel=1, note=bass, velocity=58, time=0))
        cello.append(mido.Message("note_off", channel=1, note=bass, velocity=0, time=2880))

    tmp_mid = out_wav.with_suffix(".mid")
    tmp_mid.parent.mkdir(parents=True, exist_ok=True)
    mid.save(str(tmp_mid))

    rms, peak = render_midi_sf2(tmp_mid, out_wav, sf2_path=sf2_path)
    tmp_mid.unlink(missing_ok=True)
    print(f"Smoke test wrote {out_wav} | RMS={rms:.5f}, Peak={peak:.5f}")
    if peak < 0.05:
        raise RuntimeError(f"Smoke test peak too low ({peak:.5f})!")


def main() -> None:
    parser = argparse.ArgumentParser(description="Headless MIDI + SoundFont backing renderer for AshE.")
    parser.add_argument("--smoke-test", action="store_true", help="Run 6s acoustic guitar + cello smoke test.")
    parser.add_argument("--midi", type=Path, help="Input .mid file.")
    parser.add_argument("--sf2", type=Path, default=DEFAULT_SF2, help="SoundFont .sf2 path.")
    parser.add_argument("--out", type=Path, default=Path("scratch/acoustic_smoke_test.wav"), help="Output WAV path.")
    parser.add_argument("--reverb", type=float, default=0.20, help="Bus reverb wet level (0.0-1.0).")
    args = parser.parse_args()

    if args.smoke_test:
        run_smoke_test(args.out, args.sf2)
        return

    if not args.midi:
        parser.error("Provide --midi <file.mid> or --smoke-test.")

    rms, peak = render_midi_sf2(args.midi, args.out, sf2_path=args.sf2, reverb_wet=args.reverb)
    print(f"Rendered {args.out} | RMS={rms:.5f}, Peak={peak:.5f}")


if __name__ == "__main__":
    main()
