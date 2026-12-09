"""Generate Synthesizer V Studio (.svp) project for Aisling singing 'Amazing Grace' a cappella.

Clean sotto-voce <-> full-voice dynamic arc (0.0 dB ceiling), coupled breathiness
and tension, gentle rubato, and zero artificial pitch-wobble gimmicks.
1 quarter note = 705,600,000 blicks
"""

from __future__ import annotations

import argparse
import json
import uuid
from pathlib import Path

DEFAULT_OUT = Path(__file__).parent / "aisling_amazing_grace_oct_down.svp"

# 1 quarter note in Synthesizer V Studio blicks
Q = 705_600_000
H = Q * 2
E = Q // 2
DQ = Q + E
DH = Q * 3

# Base MIDI note numbers (G major: D4=62 to D5=74)
D4 = 62
E4 = 64
G4 = 67
A4 = 69
B4 = 71
D5 = 74

# SynthV English notation:
# - '+' continues the next syllable of a multi-syllable word
# - '-' holds a melisma/slur on the same syllable
# - 'br' inserts a natural breath
# Optional 4th element: explicit phoneme override (e.g. "l iy d" for "lead").
VERSE_1: list[tuple] = [
    ("amazing", Q, D4),
    ("+", H, G4),
    ("+", E, B4),
    ("-", E, G4),
    ("grace", H, B4),
    ("how", Q, A4),
    ("sweet", H, G4),
    ("the", Q, E4),
    ("sound", DQ, D4),
    ("br", E, D4),
    ("that", Q, D4),
    ("saved", H, G4),
    ("a", E, B4),
    ("-", E, G4),
    ("wretch", H, B4),
    ("like", Q, A4),
    ("me", DH, D5),
    ("br", E, D5),
    ("I", Q, B4),
    ("once", DQ, D5),
    ("was", E, B4),
    ("-", E, G4),
    ("lost", H, B4),
    ("but", Q, A4),
    ("now", H, G4),
    ("am", Q, E4),
    ("found", DQ, D4),
    ("br", E, D4),
    ("was", Q, D4),
    ("blind", H, G4),
    ("but", E, B4),
    ("-", E, G4),
    ("now", H, B4),
    ("I", Q, A4),
    ("see", DH, G4),
]

VERSE_2: list[tuple] = [
    ("through", Q, D4),
    ("many", H, G4),
    ("+", E, B4),
    ("-", E, G4),
    ("dangers", H, B4),
    ("+", Q, A4),
    ("toils", H, G4),
    ("and", Q, E4),
    ("snares", DQ, D4),
    ("br", E, D4),
    ("I", Q, D4),
    ("have", H, G4),
    ("already", E, B4),
    ("-", E, G4),
    ("+", H, B4),
    ("+", Q, A4),
    ("come", DH, D5),
    ("br", E, D5),
    ("tis", Q, B4),
    ("grace", DQ, D5),
    ("hath", E, B4),
    ("-", E, G4),
    ("brought", H, B4),
    ("me", Q, A4),
    ("safe", H, G4),
    ("thus", Q, E4),
    ("far", DQ, D4),
    ("br", E, D4),
    ("and", Q, D4),
    ("grace", H, G4),
    ("will", E, B4),
    ("-", E, G4),
    ("lead", H, B4, "l iy d"),
    ("me", Q, A4),
    ("home", DH, G4),
]


def _flatten_curve(points: list[tuple[int, float]]) -> list[float | int]:
    """Sort by timestamp, deduplicate, and flatten [(t, v), ...] -> [t0, v0, ...]."""
    dedup: dict[int, float] = {}
    for t, v in points:
        dedup[int(t)] = float(v)
    out: list[float | int] = []
    for t in sorted(dedup):
        out.append(t)
        out.append(dedup[t])
    return out


def build_notes(transpose: int) -> tuple[list[dict], dict[str, int]]:
    """Build non-overlapping note list and return key milestone onset blicks."""
    notes: list[dict] = []
    markers: dict[str, int] = {}

    def add_note(lyric: str, dur: int, pitch: int, phonemes: str = "", onset_override: int | None = None) -> int:
        onset = pos if onset_override is None else onset_override
        notes.append({
            "onset": onset,
            "duration": dur,
            "lyrics": lyric,
            "phonemes": phonemes,
            "pitch": pitch + transpose,
            "attributes": {"tF0Offset": 0},
        })
        return onset

    pos = H  # Start on beat 3 of bar 1 (pickup)
    markers["v1_start"] = pos

    for idx, item in enumerate(VERSE_1):
        lyric, dur, pitch = item[0], item[1], item[2]
        phonemes = item[3] if len(item) > 3 else ""
        onset = add_note(lyric, dur, pitch, phonemes)
        if idx == 10:  # "that"
            markers["v1_that"] = onset
        elif lyric == "like":
            markers["v1_like"] = onset
        elif idx == 16:  # "me"
            markers["v1_me"] = onset
        elif idx == 18:  # "I"
            markers["v1_lost"] = onset
        elif lyric == "now" and idx == 24:
            markers["v1_found"] = onset
        elif idx == 28:  # "was"
            markers["v1_blind"] = onset
        elif lyric == "see":
            markers["v1_see"] = onset
        pos += dur
        if lyric == "me" and dur == DH:
            pos += E

    # 2-beat breath rest between verses; place 'br' at pos + E so it ends cleanly at pos + H
    add_note("br", E, D4, onset_override=pos + E)
    pos += H
    markers["v2_start"] = pos

    for idx, item in enumerate(VERSE_2):
        lyric, dur, pitch = item[0], item[1], item[2]
        phonemes = item[3] if len(item) > 3 else ""
        onset = add_note(lyric, dur, pitch, phonemes)
        if lyric == "I" and idx == 10:
            markers["v2_i_have"] = onset
        elif lyric == "come":
            markers["v2_come"] = onset
        elif idx == 18:  # "tis"
            markers["v2_tis"] = onset
        elif lyric == "safe":
            markers["v2_safe"] = onset
        elif idx == 28:  # "and"
            markers["v2_and_grace"] = onset
        elif lyric == "home":
            markers["v2_home"] = onset
        pos += dur
        if lyric == "come" and dur == DH:
            pos += E

    markers["v2_end"] = pos
    return notes, markers


def build_svp(transpose: int, bpm: float) -> dict:
    group_uuid = str(uuid.uuid4())
    notes, m = build_notes(transpose)

    # Gentle, natural rubato
    tempos = [
        {"position": 0, "bpm": round(bpm - 2.0, 1)},                  # 58.0
        {"position": m["v1_that"], "bpm": round(bpm - 5.0, 1)},       # 55.0
        {"position": m["v1_lost"], "bpm": round(bpm - 2.0, 1)},       # 58.0
        {"position": m["v1_blind"], "bpm": round(bpm - 7.0, 1)},      # 53.0
        {"position": m["v2_start"], "bpm": round(bpm, 1)},            # 60.0
        {"position": m["v2_tis"], "bpm": round(bpm - 4.0, 1)},        # 56.0
        {"position": m["v2_and_grace"], "bpm": round(bpm - 10.0, 1)}, # 50.0
        {"position": m["v2_home"], "bpm": round(bpm - 16.0, 1)},      # 44.0
    ]

    loudness = _flatten_curve([
        (0, -4.5),
        (m["v1_that"], -1.5),
        (m["v1_like"], -7.0),
        (m["v1_lost"], 0.0),
        (m["v1_found"], -3.5),
        (m["v1_blind"], -5.0),
        (m["v1_see"], -6.5),
        (m["v2_start"], 0.0),
        (m["v2_i_have"], -2.0),
        (m["v2_come"], -6.5),
        (m["v2_tis"], -3.5),
        (m["v2_safe"], -1.5),
        (m["v2_and_grace"], -7.5),
        (m["v2_home"], -9.5),
        (m["v2_end"], -12.0),
    ])

    breathiness = _flatten_curve([
        (0, 0.25),
        (m["v1_that"], 0.14),
        (m["v1_like"], 0.38),
        (m["v1_lost"], 0.08),
        (m["v1_blind"], 0.34),
        (m["v2_start"], 0.08),
        (m["v2_come"], 0.36),
        (m["v2_safe"], 0.15),
        (m["v2_and_grace"], 0.40),
        (m["v2_home"], 0.48),
        (m["v2_end"], 0.48),
    ])

    tension = _flatten_curve([
        (0, -0.22),
        (m["v1_that"], -0.08),
        (m["v1_like"], -0.32),
        (m["v1_lost"], 0.0),
        (m["v1_blind"], -0.28),
        (m["v2_start"], 0.0),
        (m["v2_come"], -0.30),
        (m["v2_safe"], -0.10),
        (m["v2_and_grace"], -0.35),
        (m["v2_end"], -0.35),
    ])

    return {
        "version": 113,
        "time": {
            "meter": [{"index": 0, "numerator": 3, "denominator": 4}],
            "tempo": tempos,
        },
        "library": [],
        "tracks": [
            {
                "name": "Aisling (Lead)",
                "dispColor": "ff9b72cf",
                "dispOrder": 0,
                "renderEnabled": True,
                "mixer": {
                    "gainDecibel": 0.0,
                    "pan": 0.0,
                    "mute": False,
                    "solo": False,
                    "display": True,
                },
                "mainGroup": {
                    "name": "Amazing Grace (Verses 1-2)",
                    "uuid": group_uuid,
                    "parameters": {
                        "pitchDelta": {"mode": "cubic", "points": []},
                        "vibratoEnv": {"mode": "cubic", "points": []},
                        "loudness": {"mode": "cubic", "points": loudness},
                        "tension": {"mode": "cubic", "points": tension},
                        "breathiness": {"mode": "cubic", "points": breathiness},
                        "voicing": {"mode": "cubic", "points": []},
                        "gender": {"mode": "cubic", "points": []},
                    },
                    "notes": notes,
                },
                "mainRef": {
                    "groupID": group_uuid,
                    "blickOffset": 0,
                    "pitchOffset": 0,
                    "isInstrumental": False,
                    "database": {
                        "name": "",
                        "language": "english",
                        "phoneset": "",
                        "languageOverride": "english",
                        "phonesetOverride": "",
                        "backendType": "",
                        "version": "",
                    },
                    "dictionary": "",
                    "voice": {
                        "vocalModeInherited": True,
                        "vocalModePreset": "",
                        "vocalModeParams": {},
                    },
                },
                "groups": [],
            }
        ],
        "renderConfig": {
            "destination": "",
            "filename": "aisling_amazing_grace_raw",
            "numChannels": 1,
            "aspirationFormat": "noAspiration",
            "bitDepth": 16,
            "sampleRate": 44100,
            "exportMixDown": True,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate clean sotto-voce Amazing Grace .svp for Aisling.")
    parser.add_argument("--transpose", type=int, default=-12, help="Semitone transpose from G major (default: -12 = octave down).")
    parser.add_argument("--bpm", type=float, default=60.0, help="Base tempo in BPM (default: 60.0).")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Output .svp path.")
    args = parser.parse_args()

    svp = build_svp(args.transpose, args.bpm)
    args.out.write_text(json.dumps(svp, indent=2), encoding="utf-8")
    print(f"Wrote {args.out} ({len(svp['tracks'][0]['mainGroup']['notes'])} notes, transpose={args.transpose}, base_bpm={args.bpm})")


if __name__ == "__main__":
    main()
