"""Generate AshE's deterministic acoustic flash-mob duet of 'God Rest Ye Merry, Gentlemen'.

100% note-for-note transcription of the Open Hymnal Project PDF (E minor, 160 BPM, 4/4),
with Aisling on Soprano and Etain on the printed Alto harmony.
Outputs:
- characters/AshE/media/vocal_pipeline/ashe_god_rest_ye_merry.svp (2-track duet)
- characters/AshE/media/vocal_pipeline/ashe_god_rest_ye_merry_backing.wav (Steel Guitar + Cello + Tambourine)
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

import mido

PIPELINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PIPELINE_DIR.parents[3]
SCRATCH_DIR = REPO_ROOT / "scratch"
sys.path.insert(0, str(PIPELINE_DIR))

from render_backing import render_midi_sf2  # noqa: E402
from svp_builder import E, H, Q, S, SvpTrackSpec, build_svp_project, validate_notes, write_svp  # noqa: E402

OUT_SVP = PIPELINE_DIR / "ashe_god_rest_ye_merry.svp"
OUT_WAV = PIPELINE_DIR / "ashe_god_rest_ye_merry_backing.wav"
OUT_CROWD_WAV = PIPELINE_DIR / "ashe_god_rest_ye_merry_crowd.wav"
TMP_MID = SCRATCH_DIR / "god_rest_ye_merry_backing.mid"
TMP_CROWD_MID = SCRATCH_DIR / "god_rest_ye_merry_crowd.mid"

BPM = 160.0

# E minor MIDI pitches (D4=62 to E5=76)
D4, Ds4, E4, Fs4, G4, A4, B4, C5, D5, E5 = 62, 63, 64, 66, 67, 69, 71, 72, 74, 76

# Exact note-for-note PDF transcription (19-bar verse+refrain cycle)
# (lyric, duration_blicks, soprano_pitch, alto_pitch_or_None)
V1_L1 = [
    ("God", Q, E4, None),
    ("rest", Q, E4, None), ("ye", Q, B4, None), ("merry", Q, B4, None), ("+", Q, A4, None),
    ("gentlemen", Q, G4, None), ("+", Q, Fs4, None), ("+", Q, E4, None), ("let", Q, D4, None),
    ("nothing", Q, E4, None), ("+", Q, Fs4, None), ("you", Q, G4, None), ("dismay", Q, A4, None),
    ("+", H + E, B4, None), (None, S, B4, None), ("br", S, E4, None),
]
V1_L2 = [
    ("remember", Q, E4, None),
    ("+", Q, E4, None), ("+", Q, B4, None), ("Christ", Q, B4, None), ("our", Q, A4, None),
    ("Savior", Q, G4, None), ("-", Q, Fs4, None), ("+", Q, E4, None), ("was", Q, D4, None),
    ("born", Q, E4, None), ("on", Q, Fs4, None), ("Christmas", Q, G4, None), ("+", Q, A4, None),
    ("Day", H, B4, None), (None, E, B4, None), ("br", E, B4, None),
]
V1_L3 = [
    ("to", Q, B4, None),
    ("save", Q, C5, None), ("us", Q, A4, None), ("all", Q, B4, None), ("from", Q, C5, None),
    ("Satan's", Q, D5, None), ("+", Q, E5, None), ("pow'r", Q, B4, None), ("when", Q, A4, None),
    ("we", Q, G4, None), ("were", Q, E4, None), ("gone", Q, Fs4, None), ("astray", Q, G4, None),
    ("+", H, A4, None),
]
REFRAIN = [
    ("O", Q, G4, E4), ("-", Q, A4, Fs4),
    ("tidings", H, B4, E4), ("+", Q, C5, G4), ("of", Q, B4, E4),
    ("comfort", Q, B4, G4), ("-", Q, A4, Fs4), ("+", Q, G4, E4), ("and", Q, Fs4, Ds4),
    ("joy", H, E4, E4), ("comfort", E, G4, D4), ("+", E, Fs4, D4), ("and", Q, Fs4, Ds4),
    ("joy", H, G4, E4), ("O", Q, G4, E4), ("-", Q, A4, Fs4),
    ("tidings", Q, B4, G4), ("-", Q, C5, A4), ("+", Q, D5, B4), ("of", Q, E5, B4),
    ("comfort", Q, B4, G4), ("-", Q, A4, Fs4), ("+", Q, G4, E4), ("and", Q, Fs4, Ds4),
    ("joy", H + Q, E4, E4), (None, Q, E4, None),
]

V2_L1 = [
    ("Now", Q, E4, None),
    ("to", Q, E4, None), ("the", Q, B4, None), ("Lord", Q, B4, None), ("sing", Q, A4, None),
    ("praises", Q, G4, None), ("-", Q, Fs4, None), ("+", Q, E4, None), ("all", Q, D4, None),
    ("you", Q, E4, None), ("within", Q, Fs4, None), ("+", Q, G4, None), ("this", Q, A4, None),
    ("place", H, B4, None), (None, E, B4, None), ("br", E, E4, None),
]
V2_L2 = [
    ("and", Q, E4, None),
    ("with", Q, E4, None), ("true", Q, B4, None), ("love", Q, B4, None), ("and", Q, A4, None),
    ("brotherhood", Q, G4, None), ("+", Q, Fs4, None), ("+", Q, E4, None), ("each", Q, D4, None),
    ("other", Q, E4, None), ("+", Q, Fs4, None), ("now", Q, G4, None), ("embrace", Q, A4, None),
    ("+", H, B4, None), (None, E, B4, None), ("br", E, B4, None),
]
V2_L3 = [
    ("this", Q, B4, None),
    ("holy", Q, C5, None), ("+", Q, A4, None), ("tide", Q, B4, None), ("of", Q, C5, None),
    ("Christmas", Q, D5, None), ("+", Q, E5, None), ("all", Q, B4, None), ("other", Q, A4, None),
    ("+", Q, G4, None), ("doth", Q, E4, None), ("deface", Q, Fs4, None), ("+", Q, G4, None),
    ("-", H, A4, None),
]


def add_phrase(
    aisling_notes: list[dict],
    etain_notes: list[dict],
    pos: int,
    phrase: list[tuple],
    lead_singer: str,
) -> int:
    for lyric, dur, lead_p, harm_p in phrase:
        if lyric is not None:
            if lead_singer in ("aisling", "both"):
                aisling_notes.append({
                    "onset": pos, "duration": dur, "lyrics": lyric, "phonemes": "",
                    "pitch": lead_p, "attributes": {"tF0Offset": 0},
                })
            if lead_singer == "etain":
                etain_notes.append({
                    "onset": pos, "duration": dur, "lyrics": lyric, "phonemes": "",
                    "pitch": lead_p, "attributes": {"tF0Offset": 0},
                })
            elif lead_singer == "both" and harm_p is not None:
                etain_notes.append({
                    "onset": pos, "duration": dur, "lyrics": lyric, "phonemes": "",
                    "pitch": harm_p, "attributes": {"tF0Offset": 0},
                })
        pos += dur
    return pos


CHORD_VOICINGS = {
    "Em": (40, [52, 59, 64, 67]),
    "D":  (38, [50, 57, 62, 66]),
    "C":  (36, [48, 55, 60, 64]),
    "B7": (35, [47, 54, 57, 63]),
    "Am": (45, [57, 60, 64, 69]),
    "G":  (43, [55, 59, 62, 67]),
}

VERSE_CHORDS = [
    "Em", "C", "Am", "B7",
    "Em", "C", "Am", "B7",
    "Am", "G", "Em", "Am",
    "Em", "B7", "Em", "Em", "G", "B7", "Em",
]


def build_backing_midi(out_mid: Path) -> None:
    tpb = 480
    mid = mido.MidiFile(ticks_per_beat=tpb)
    gtr = mido.MidiTrack()
    cello = mido.MidiTrack()
    perc = mido.MidiTrack()
    mid.tracks.extend([gtr, cello, perc])

    gtr.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(BPM), time=0))
    gtr.append(mido.Message("program_change", channel=0, program=24, time=0))  # Nylon Acoustic Guitar
    gtr.append(mido.Message("control_change", channel=0, control=10, value=46, time=0))  # Pan slightly left
    cello.append(mido.Message("program_change", channel=1, program=42, time=0))  # Cello
    cello.append(mido.Message("control_change", channel=1, control=10, value=84, time=0))  # Pan slightly right
    perc.append(mido.Message("control_change", channel=9, control=10, value=76, time=0))  # Pan slightly right

    rng = random.Random(2083)

    bar_chords = (
        ["Em", "D", "C", "B7"]        # 4-bar intro
        + VERSE_CHORDS                # 19-bar Verse 1 + Refrain
        + ["Am", "B7"]                # 2-bar turnaround
        + VERSE_CHORDS                # 19-bar Verse 2 + Refrain
        + ["Em", "Em"]                # 2-bar ending
    )

    for bar, name in enumerate(bar_chords):
        bass, arp = CHORD_VOICINGS[name]
        if bar == len(bar_chords) - 2:
            gtr.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(136.0), time=0))
        if bar == len(bar_chords) - 1:
            # Final lush 6-string rolled Em chord + warm cello sustain ringing out for 2 bars
            gtr.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(112.0), time=0))
            final_len = tpb * 8
            cello.append(mido.Message("note_on", channel=1, note=bass, velocity=48, time=0))
            cello.append(mido.Message("note_off", channel=1, note=bass, velocity=0, time=final_len))

            gtr.append(mido.Message("control_change", channel=0, control=64, value=127, time=0))
            final_em = [52, 59, 64, 67, 71, 76]
            for idx, note in enumerate(final_em):
                gtr.append(mido.Message("note_on", channel=0, note=note, velocity=62 + rng.randint(-4, 4), time=0 if idx == 0 else rng.randint(32, 44)))
            total_roll = (len(final_em) - 1) * 38
            for idx, note in enumerate(final_em):
                gtr.append(mido.Message("note_off", channel=0, note=note, velocity=0, time=(final_len - total_roll) if idx == 0 else 0))
            gtr.append(mido.Message("control_change", channel=0, control=64, value=0, time=0))
            perc.append(mido.Message("note_off", channel=9, note=54, velocity=0, time=final_len))
            continue

        # Cello: warm whole-note sustain
        cello.append(mido.Message("note_on", channel=1, note=bass + 12, velocity=50 + rng.randint(-4, 4), time=0))
        cello.append(mido.Message("note_off", channel=1, note=bass + 12, velocity=0, time=tpb * 4))

        # Nylon guitar: humanized rolled strums with full-bar CC 64 sustain ring-out
        gtr.append(mido.Message("control_change", channel=0, control=64, value=127, time=0))
        strum_events = []
        bar_end = tpb * 4 - 10
        for beat_tick, vel, reverse in [
            (0, 68, False),
            (tpb + tpb // 2, 46, True),
            (tpb * 2, 56, False),
            (tpb * 3 + tpb // 2, 44, True),
        ]:
            notes_order = list(reversed(arp)) if reverse else arp
            jitter = 0 if beat_tick == 0 else rng.randint(-10, 10)
            t_cur = max(0, beat_tick + jitter)
            for idx, note in enumerate(notes_order):
                v = max(25, min(100, vel + rng.randint(-7, 7)))
                strum_events.append((t_cur, "note_on", note, v))
                strum_events.append((bar_end, "note_off", note, 0))
                t_cur += rng.randint(11, 20)
        strum_events.sort(key=lambda x: x[0])
        prev_t = 0
        for t, msg_type, note, vel in strum_events:
            gtr.append(mido.Message(msg_type, channel=0, note=note, velocity=vel, time=t - prev_t))
            prev_t = t
        gtr.append(mido.Message("control_change", channel=0, control=64, value=0, time=max(0, bar_end - prev_t)))
        gtr.append(mido.Message("note_off", channel=0, note=arp[0], velocity=0, time=10))

        perc.append(mido.Message("note_off", channel=9, note=54, velocity=0, time=tpb * 4))

    out_mid.parent.mkdir(parents=True, exist_ok=True)
    mid.save(str(out_mid))


def build_crowd_midi(out_mid: Path) -> None:
    """Build growing human hand-claps (Refrain 1 -> V2 -> Refrain 2) + final applause."""
    tpb = 480
    mid = mido.MidiFile(ticks_per_beat=tpb)
    claps = mido.MidiTrack()
    applause = mido.MidiTrack()
    mid.tracks.extend([claps, applause])

    claps.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(BPM), time=0))
    applause.append(mido.Message("program_change", channel=2, program=126, time=0))  # Applause
    applause.append(mido.Message("control_change", channel=2, control=10, value=64, time=0))

    rng = random.Random(2084)
    total_bars = 46  # 4 intro + 19 V1 + 2 turn + 19 V2 + 2 ending
    clap_events: list[tuple[int, str, int, int]] = []

    for bar in range(total_bars):
        bar_start = bar * tpb * 4
        if bar == total_bars - 2:
            claps.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(136.0), time=0))
        elif bar == total_bars - 1:
            claps.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(112.0), time=0))
            # Spontaneous crowd applause swelling in on final rolled Em chord
            applause.append(mido.Message("note_on", channel=2, note=60, velocity=62, time=bar_start + tpb))
            applause.append(mido.Message("note_on", channel=2, note=64, velocity=74, time=tpb))
            applause.append(mido.Message("note_off", channel=2, note=60, velocity=0, time=tpb * 5))
            applause.append(mido.Message("note_off", channel=2, note=64, velocity=0, time=0))
            continue

        if 16 <= bar <= 22:
            n_clappers, vmin, vmax, spread = 2, 26, 42, 22
        elif 25 <= bar <= 36:
            n_clappers, vmin, vmax, spread = 4, 34, 52, 26
        elif 37 <= bar <= 43:
            n_clappers, vmin, vmax, spread = 6, 42, 64, 30
        else:
            n_clappers = 0

        for beat in (tpb, tpb * 3):
            for _ in range(n_clappers):
                t_on = max(0, bar_start + beat + rng.randint(-spread, spread))
                vel = rng.randint(vmin, vmax)
                clap_events.append((t_on, "note_on", 39, vel))
                clap_events.append((t_on + 80, "note_off", 39, 0))

    clap_events.sort(key=lambda x: x[0])
    prev_t = 0
    for t, msg_type, note, vel in clap_events:
        claps.append(mido.Message(msg_type, channel=9, note=note, velocity=vel, time=t - prev_t))
        prev_t = t

    out_mid.parent.mkdir(parents=True, exist_ok=True)
    mid.save(str(out_mid))


def main() -> None:
    aisling_notes: list[dict] = []
    etain_notes: list[dict] = []

    # 4-bar acoustic intro -> pickup on beat 4 of bar 4 (pos = 15 * Q)
    pos = 15 * Q
    pos = add_phrase(aisling_notes, etain_notes, pos, V1_L1, "aisling")
    pos = add_phrase(aisling_notes, etain_notes, pos, V1_L2, "aisling")
    pos = add_phrase(aisling_notes, etain_notes, pos, V1_L3, "aisling")
    pos = add_phrase(aisling_notes, etain_notes, pos, REFRAIN, "both")

    # 2-bar turnaround (7 beats so pickup 'Now' lands on beat 4 of bar 25)
    pos += 7 * Q
    pos = add_phrase(aisling_notes, etain_notes, pos, V2_L1, "etain")
    pos = add_phrase(aisling_notes, etain_notes, pos, V2_L2, "etain")
    pos = add_phrase(aisling_notes, etain_notes, pos, V2_L3, "aisling")
    pos = add_phrase(aisling_notes, etain_notes, pos, REFRAIN, "both")

    validate_notes(aisling_notes)
    validate_notes(etain_notes)

    project = build_svp_project(
        tracks=[
            SvpTrackSpec(
                name="Aisling (Lead)", color="ff9b72cf", notes=aisling_notes,
                loudness=[(0, -1.5)], breathiness=[(0, 0.12)], tension=[(0, -0.08)],
            ),
            SvpTrackSpec(
                name="Etain (Harmony & V2)", color="fff5c242", notes=etain_notes,
                loudness=[(0, -1.5)], breathiness=[(0, 0.05)], tension=[(0, 0.0)],
            ),
        ],
        tempos=[(0, BPM)],
        meter=(4, 4),
        filename_prefix="ashe_god_rest_ye_merry_raw",
    )
    write_svp(project, OUT_SVP)
    print(f"Wrote {OUT_SVP} | Aisling={len(aisling_notes)} notes, Etain={len(etain_notes)} notes")

    build_backing_midi(TMP_MID)
    rms, peak = render_midi_sf2(TMP_MID, OUT_WAV, reverb_wet=0.22)
    TMP_MID.unlink(missing_ok=True)
    print(f"Wrote {OUT_WAV} | RMS={rms:.5f}, Peak={peak:.5f}")

    build_crowd_midi(TMP_CROWD_MID)
    c_rms, c_peak = render_midi_sf2(TMP_CROWD_MID, OUT_CROWD_WAV, reverb_wet=0.35)
    TMP_CROWD_MID.unlink(missing_ok=True)
    print(f"Wrote {OUT_CROWD_WAV} | RMS={c_rms:.5f}, Peak={c_peak:.5f}")


if __name__ == "__main__":
    main()
