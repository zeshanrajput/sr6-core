"""Reusable Synthesizer V Studio (.svp) builder for Aisling & Étaín.

Supports 1-track (solo) or 2-track (Aisling + Étaín duet/harmony) projects,
with automatic zero-overlap note validation and monotonic parameter curves.
1 quarter note = 705,600,000 blicks.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path

Q = 705_600_000
H = Q * 2
E = Q // 2
S = Q // 4
DQ = Q + E
DH = Q * 3


@dataclass
class SvpTrackSpec:
    name: str
    color: str
    notes: list[dict]
    loudness: list[tuple[int, float]] = field(default_factory=list)
    breathiness: list[tuple[int, float]] = field(default_factory=list)
    tension: list[tuple[int, float]] = field(default_factory=list)


def flatten_curve(points: list[tuple[int, float]]) -> list[float | int]:
    """Sort by timestamp, deduplicate, and flatten [(t, v), ...] -> [t0, v0, ...]."""
    dedup: dict[int, float] = {int(t): float(v) for t, v in points}
    out: list[float | int] = []
    for t in sorted(dedup):
        out.append(t)
        out.append(dedup[t])
    return out


def validate_notes(notes: list[dict]) -> None:
    """Assert notes are strictly non-overlapping."""
    for i in range(len(notes) - 1):
        end = notes[i]["onset"] + notes[i]["duration"]
        if end > notes[i + 1]["onset"]:
            raise ValueError(
                f"Overlapping notes at index {i}: '{notes[i]['lyrics']}' ends at {end} > '{notes[i+1]['lyrics']}' onset {notes[i+1]['onset']}"
            )


def build_svp_project(
    tracks: list[SvpTrackSpec],
    tempos: list[tuple[int, float]],
    meter: tuple[int, int] = (4, 4),
    filename_prefix: str = "ashe_vocal_raw",
) -> dict:
    """Build a valid SynthV Studio v113 project dict."""
    tempo_list = [{"position": int(pos), "bpm": float(bpm)} for pos, bpm in sorted(tempos, key=lambda x: x[0])]
    svp_tracks = []
    for order, t in enumerate(tracks):
        validate_notes(t.notes)
        group_uuid = str(uuid.uuid4())
        svp_tracks.append({
            "name": t.name,
            "dispColor": t.color,
            "dispOrder": order,
            "renderEnabled": True,
            "mixer": {"gainDecibel": 0.0, "pan": 0.0, "mute": False, "solo": False, "display": True},
            "mainGroup": {
                "name": t.name,
                "uuid": group_uuid,
                "parameters": {
                    "pitchDelta": {"mode": "cubic", "points": []},
                    "vibratoEnv": {"mode": "cubic", "points": []},
                    "loudness": {"mode": "cubic", "points": flatten_curve(t.loudness)},
                    "tension": {"mode": "cubic", "points": flatten_curve(t.tension)},
                    "breathiness": {"mode": "cubic", "points": flatten_curve(t.breathiness)},
                    "voicing": {"mode": "cubic", "points": []},
                    "gender": {"mode": "cubic", "points": []},
                },
                "notes": t.notes,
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
                "voice": {"vocalModeInherited": True, "vocalModePreset": "", "vocalModeParams": {}},
            },
            "groups": [],
        })

    return {
        "version": 113,
        "time": {
            "meter": [{"index": 0, "numerator": meter[0], "denominator": meter[1]}],
            "tempo": tempo_list,
        },
        "library": [],
        "tracks": svp_tracks,
        "renderConfig": {
            "destination": "",
            "filename": filename_prefix,
            "numChannels": 1,
            "aspirationFormat": "noAspiration",
            "bitDepth": 16,
            "sampleRate": 44100,
            "exportMixDown": True,
        },
    }


def write_svp(project: dict, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(project, indent=2), encoding="utf-8")
