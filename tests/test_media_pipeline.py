"""Unit tests for the deterministic `sr6core.media` pipeline."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from sr6core.media import master_audio
from sr6core.media.models import MVTimelineSpec, TimelineClip
from sr6core.media.mv_builder import validate_timeline
from sr6core.media.song_prep import check_exclude_isolation, parse_song_package
from sr6core.media.triage import SAMPLE_RATE, classify_shots, compute_fft_offset
from sr6core.media.visual import save_as_webp


def test_parse_song_package_and_exclude_isolation(tmp_path: Path):
    pkg = tmp_path / "demo_song_package.md"
    pkg.write_text(
        """# Song Package: Rain Wire

## Production Spec
- **Engine:** `flowmusic`
- **Profile:** `synthpop`
- **BPM / Key:** `124 BPM, F# minor`
- **Style Prompt:** Dark analog sawtooth bass, dual female harmonies, gated snare
- **Exclude Styles:** bright ukulele, cheerful acoustic indie
- **Phonetic Notes:** None

## Lyrics
[Verse 1]
Cold glass on the rail
""",
        encoding="utf-8",
    )
    spec = parse_song_package(pkg)
    assert spec.title == "Rain Wire"
    assert spec.profile == "synthpop"
    assert check_exclude_isolation(spec) == []

    spec.style_prompt = "Dark synthpop, no acoustic guitar"
    warnings = check_exclude_isolation(spec)
    assert len(warnings) == 1
    assert "Exclude Isolation" in warnings[0]


def test_fft_offset_accuracy():
    rng = np.random.default_rng(42)
    master = rng.standard_normal(SAMPLE_RATE * 10).astype(np.float32)
    true_offset_s = 3.25
    start_idx = int(true_offset_s * SAMPLE_RATE)
    take = master[start_idx : start_idx + SAMPLE_RATE * 4]
    offset_s, ncc = compute_fft_offset(master, take, sample_rate=SAMPLE_RATE)
    assert abs(offset_s - true_offset_s) < 0.002
    assert ncc > 0.99


def test_classify_shots_detects_strobe_burst_and_hero():
    # 0.0-4.0 hero, then 4 rapid 0.3s strobe cuts (4.0-5.2), then 5.2-8.0 keep
    cuts = [4.0, 4.3, 4.6, 4.9, 5.2]
    shots = classify_shots("V1", cuts, clip_dur=8.0, song_offset_s=10.0, inset=0.15)
    assert shots[0].verdict == "KEEP (HERO)"
    assert all(s.verdict == "CUT (STROBE BURST)" for s in shots[1:5])
    assert shots[-1].verdict == "KEEP"


def test_validate_timeline_invariants():
    spec = MVTimelineSpec(
        char_id="test",
        title="Test MV",
        master_audio="master.m4a",
        output_mp4="out.mp4",
        song_duration=10.0,
        min_shot_dur=3.5,
        clips=[
            TimelineClip(t_start=0.0, t_end=5.0, src="a.mp4", src_start=0.0, src_end=5.0, camera_group="g1"),
            TimelineClip(t_start=5.0, t_end=10.0, src="b.mp4", src_start=0.0, src_end=5.0, camera_group="g2"),
        ],
    )
    validate_timeline(spec, base_dir=Path("."), check_files=False)

    # Back-to-back camera group must fail
    spec.clips[1].camera_group = "g1"
    with pytest.raises(ValueError, match="camera_group"):
        validate_timeline(spec, base_dir=Path("."), check_files=False)


def test_nemawashi_timeline_yaml_validates():
    tl = Path("characters/AshE/media/nemawashi_mv/timeline.yaml")
    assert tl.is_file()
    spec = MVTimelineSpec.from_yaml(tl)
    validate_timeline(spec, base_dir=tl.parent, check_files=False)
    assert len(spec.clips) == 27


def test_save_as_webp(tmp_path: Path):
    import io

    img = Image.new("RGB", (16, 16), color=(10, 20, 30))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    out = save_as_webp(buf.getvalue(), tmp_path / "sample.png")
    assert out.suffix == ".webp"
    assert out.is_file()


def test_resolve_artist_name_precedence_and_subtitle_stripping():
    # Top-level handle wins when explicitly provided
    assert (
        master_audio.resolve_artist_name(
            {
                "handle": "TopHandle",
                "config": {"handle": "ConfigHandle"},
                "data": {"identity": {"handle": "IdentityHandle"}},
                "name": "Display Name (Subtitle)",
            },
            "fallback",
        )
        == "TopHandle"
    )

    # Exact CharacterManager shape for AshE (no top-level handle key)
    assert (
        master_audio.resolve_artist_name(
            {
                "name": "AshE (Étaín & Aisling)",
                "config": {"handle": "AshE", "name": "AshE (Étaín & Aisling)"},
                "data": {"identity": {"handle": "AshE"}},
            },
            "AshE",
        )
        == "AshE"
    )

    # Exact CharacterManager shape where config lacks handle (e.g. reiko -> Yuriko Star)
    assert (
        master_audio.resolve_artist_name(
            {
                "name": "Reiko",
                "config": {"name": "Reiko"},
                "data": {"identity": {"handle": "Yuriko Star"}},
            },
            "reiko",
        )
        == "Yuriko Star"
    )

    # Falls back to stripped name when no handle is configured
    assert (
        master_audio.resolve_artist_name({"name": "AshE (Étaín & Aisling)"}, "AshE")
        == "AshE"
    )

    # Handles empty, parenthetical-only, and malformed nested dicts cleanly
    assert (
        master_audio.resolve_artist_name(
            {
                "handle": "  ",
                "config": "invalid",
                "data": {"identity": None},
                "name": " (Subtitle Only)",
            },
            "custom_id",
        )
        == "custom_id"
    )


def test_master_song_harmonizes_artist_and_default_album(tmp_path: Path, monkeypatch):
    char_dir = tmp_path / "AshE"
    char_dir.mkdir()
    master_yaml = char_dir / "AshE_master.yaml"
    master_yaml.write_text("", encoding="utf-8")
    audio_in = tmp_path / "taking_back_december_raw.m4a"
    audio_in.write_bytes(b"fake")

    fake_cinfo = {
        "id": "AshE",
        "name": "AshE (Étaín & Aisling)",
        "path": str(master_yaml),
        "exists": True,
        "config": {"handle": "AshE", "name": "AshE (Étaín & Aisling)"},
        "data": {"identity": {"handle": "AshE"}},
    }

    class FakeCharacterManager:
        def get_character(self, char_id: str):
            assert char_id == "AshE"
            return fake_cinfo

    captured: dict = {}

    def fake_run(cmd, check=True):
        assert check is True
        captured["cmd"] = cmd

    def fake_scrub(m4a_path, **kwargs):
        captured["m4a_path"] = m4a_path
        captured.update(kwargs)

    monkeypatch.setattr(master_audio, "CharacterManager", FakeCharacterManager)
    monkeypatch.setattr(master_audio.subprocess, "run", fake_run)
    monkeypatch.setattr(master_audio, "scrub_and_tag_m4a", fake_scrub)

    res = master_audio.master_song(
        audio_path=audio_in,
        char_id="AshE",
        title="Taking Back December",
    )

    expected_out = char_dir / "media" / "taking_back_december.m4a"
    assert res["artist"] == "AshE"
    assert Path(res["output_m4a"]) == expected_out
    assert captured["m4a_path"] == expected_out
    assert captured["artist"] == "AshE"
    assert captured["album"] == "AshE Singles"
    assert captured["date"] == "2081"

