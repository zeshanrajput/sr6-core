"""Unit tests for the deterministic `sr6core.media` pipeline."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from sr6core.media import master_audio, mv_builder
from sr6core.media.models import MVTimelineSpec, ScrollSpec, TimelineClip
from sr6core.media.mv_builder import (
    SPEED_RAMP_CURVES,
    _compute_ramp_indices,
    build_scroll_lines,
    resolve_scroll_font,
    validate_timeline,
)
from sr6core.media.song_prep import (
    check_exclude_isolation,
    extract_output_audio,
    parse_song_package,
    prep_song_package,
)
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


def test_taking_back_december_timeline_yaml_validates():
    tl = Path("characters/AshE/media/taking_back_december_mv/timeline.yaml")
    assert tl.is_file()
    spec = MVTimelineSpec.from_yaml(tl)
    validate_timeline(spec, base_dir=tl.parent, check_files=False)
    assert len(spec.clips) == 43
    assert spec.crf == 26
    assert spec.audio_bitrate == "128k"
    assert spec.scroll is not None and spec.scroll.enabled
    assert len(spec.scroll.sections) == 2
    assert spec.scroll.inset_image is not None
    assert (tl.parent / spec.scroll.inset_image).is_file()


def test_overpass_timeline_yaml_validates():
    tl = Path("characters/AshE/media/overpass_mv/timeline.yaml")
    assert tl.is_file()
    spec = MVTimelineSpec.from_yaml(tl)
    validate_timeline(spec, base_dir=tl.parent, check_files=False)
    assert len(spec.clips) == 39
    assert abs(spec.song_duration - 153.771) < 1e-6
    assert spec.scroll is not None and spec.scroll.enabled and spec.scroll.audio_single_slice
    assert spec.scroll.inset_image is not None
    assert (tl.parent / spec.scroll.inset_image).is_file()
    ramps = [c.speed_ramp for c in spec.clips if c.speed_ramp]
    assert len(ramps) == 5
    assert all(r in SPEED_RAMP_CURVES for r in ramps)


def test_speed_ramp_validation_and_curve_invariants():
    spec = MVTimelineSpec(
        char_id="test",
        title="Ramp Test",
        master_audio="master.m4a",
        output_mp4="out.mp4",
        song_duration=5.0,
        min_shot_dur=3.5,
        clips=[
            TimelineClip(
                t_start=0.0,
                t_end=5.0,
                src="a.mp4",
                src_start=0.0,
                src_end=5.0,
                camera_group="g1",
                speed_ramp="bogus_ramp",
            ),
        ],
    )
    with pytest.raises(ValueError, match="speed_ramp"):
        validate_timeline(spec, base_dir=Path("."), check_files=False)

    with pytest.raises(ValueError, match="Unknown speed_ramp mode"):
        _compute_ramp_indices(1, 10, "bogus_ramp")

    for mode in SPEED_RAMP_CURVES:
        assert _compute_ramp_indices(0, 100, mode) == []
        assert _compute_ramp_indices(1, 100, mode) == [0]
        assert _compute_ramp_indices(3, 1, mode) == [0, 0, 0]

        idx = _compute_ramp_indices(120, 240, mode)
        assert len(idx) == 120
        assert idx[0] == 0
        assert idx[-1] == 239
        assert all(0 <= v <= 239 for v in idx)
        assert all(idx[i] <= idx[i + 1] for i in range(len(idx) - 1))

    slow_fast = _compute_ramp_indices(120, 240, "slow_snap_fast")
    fast_slow = _compute_ramp_indices(120, 240, "fast_snap_slow")
    assert slow_fast[60] < fast_slow[60]

    dbl = _compute_ramp_indices(120, 240, "go_double_time")
    assert (dbl[-1] - dbl[60]) > (dbl[60] - dbl[0])

    dip = _compute_ramp_indices(101, 200, "splash_dip")
    mid_dip = dip[42] - dip[34]
    lead_in = dip[12] - dip[4]
    tail_out = dip[84] - dip[76]
    assert mid_dip < lead_in and mid_dip < tail_out

    surge = _compute_ramp_indices(101, 200, "pan_surge")
    mid_q = surge[60] - surge[35]
    end_q = surge[100] - surge[75]
    assert mid_q > end_q


def test_scroll_audio_single_slice_and_fade_clamping(tmp_path: Path, monkeypatch):
    def _scroll_spec(duration_s: float, single_slice: bool, loop_a: float = 9.5, loop_b: float = 10.0) -> MVTimelineSpec:
        return MVTimelineSpec(
            char_id="test",
            title="Scroll Test",
            master_audio="master.m4a",
            output_mp4="out.mp4",
            fps=2,
            width=64,
            height=36,
            song_duration=5.0,
            min_shot_dur=3.5,
            clips=[
                TimelineClip(t_start=0.0, t_end=5.0, src="a.mp4", src_start=0.0, src_end=5.0, camera_group="g1"),
            ],
            scroll=ScrollSpec(
                enabled=True,
                duration_s=duration_s,
                scroll_end_s=min(1.0, duration_s),
                audio_loop_a_end=loop_a,
                audio_loop_b_end=loop_b,
                audio_single_slice=single_slice,
                lines=["Thanks"],
                gm_header="",
                gm_names=[],
            ),
        )

    # Single-slice scrolls may leave unused loop points at 0; dual-loop scrolls still reject them.
    validate_timeline(_scroll_spec(16.5, single_slice=True, loop_a=0.0, loop_b=0.0), base_dir=tmp_path, check_files=False)
    with pytest.raises(ValueError, match="audio_loop_a_end"):
        validate_timeline(_scroll_spec(16.5, single_slice=False, loop_a=0.0, loop_b=10.0), base_dir=tmp_path, check_files=False)

    master_audio_path = tmp_path / "master.m4a"
    master_audio_path.write_bytes(b"")
    captured_cmds: list[list[str]] = []

    def fake_run(cmd, check=True, **kwargs):
        captured_cmds.append(list(cmd))

    monkeypatch.setattr(mv_builder.subprocess, "run", fake_run)

    work_long = tmp_path / "w_long"
    work_long.mkdir()
    mv_builder._render_supporter_scroll(_scroll_spec(16.5, True), tmp_path, work_long, master_audio_path, force=True)
    aud_long = captured_cmds[-1]
    assert aud_long.count("-i") == 1
    assert "acrossfade" not in " ".join(aud_long)
    assert "afade=t=in:st=0:d=0.60,afade=t=out:st=13.50:d=2.80" in " ".join(aud_long)
    assert not (work_long / "epilogue_frames").exists()

    work_short = tmp_path / "w_short"
    work_short.mkdir()
    mv_builder._render_supporter_scroll(_scroll_spec(2.0, True), tmp_path, work_short, master_audio_path, force=True)
    aud_short = captured_cmds[-1]
    assert "afade=t=in:st=0:d=0.60,afade=t=out:st=1.00:d=1.00" in " ".join(aud_short)

    work_mid_single = tmp_path / "w_mid_single"
    work_mid_single.mkdir()
    mv_builder._render_supporter_scroll(_scroll_spec(3.0, True), tmp_path, work_mid_single, master_audio_path, force=True)
    aud_mid_single = captured_cmds[-1]
    assert "afade=t=in:st=0:d=0.60,afade=t=out:st=1.50:d=1.50" in " ".join(aud_mid_single)

    work_mid_loop = tmp_path / "w_mid_loop"
    work_mid_loop.mkdir()
    mv_builder._render_supporter_scroll(_scroll_spec(3.2, False), tmp_path, work_mid_loop, master_audio_path, force=True)
    aud_mid_loop = captured_cmds[-1]
    assert "afade=t=in:st=0:d=0.80,afade=t=out:st=1.60:d=1.60" in " ".join(aud_mid_loop)

    work_loop = tmp_path / "w_loop"
    work_loop.mkdir()
    mv_builder._render_supporter_scroll(_scroll_spec(16.5, False), tmp_path, work_loop, master_audio_path, force=True)
    aud_loop = captured_cmds[-1]
    assert aud_loop.count("-i") == 2
    assert "acrossfade=d=3.0" in " ".join(aud_loop)
    assert "afade=t=in:st=0:d=0.80,afade=t=out:st=13.50:d=3.00" in " ".join(aud_loop)

    def failing_run(cmd, check=True, **kwargs):
        raise RuntimeError("ffmpeg boom")

    monkeypatch.setattr(mv_builder.subprocess, "run", failing_run)
    work_fail = tmp_path / "w_fail"
    work_fail.mkdir()
    with pytest.raises(RuntimeError, match="ffmpeg boom"):
        mv_builder._render_supporter_scroll(_scroll_spec(1.0, True), tmp_path, work_fail, master_audio_path, force=True)
    assert not (work_fail / "epilogue_frames").exists()


def test_build_mv_dispatches_speed_ramp_and_cleans_temp_dirs(tmp_path: Path, monkeypatch):
    (tmp_path / "a.mp4").write_bytes(b"")
    (tmp_path / "master.m4a").write_bytes(b"")
    tl_path = tmp_path / "timeline.yaml"
    spec = MVTimelineSpec(
        char_id="test",
        title="Dispatch Test",
        master_audio="master.m4a",
        output_mp4="out.mp4",
        song_duration=5.0,
        min_shot_dur=3.5,
        rife_exe=str(tmp_path / "missing_rife"),
        clips=[
            TimelineClip(
                t_start=0.0,
                t_end=5.0,
                src="a.mp4",
                src_start=0.0,
                src_end=5.0,
                camera_group="g1",
                speed_ramp="pan_surge",
                label="ramp0",
            ),
        ],
    )
    spec.to_yaml(tl_path)
    monkeypatch.setattr(mv_builder, "probe_duration", lambda _p: 5.0)

    dispatched: list[tuple[int, str, bool]] = []

    def fake_ramp(idx, clip, spec_arg, base_dir, work_dir, rife_avail, force=False):
        dispatched.append((idx, clip.speed_ramp, rife_avail))
        seg = work_dir / f"seg_{idx:02d}_{clip.label}.mp4"
        seg.write_bytes(b"")
        return seg

    monkeypatch.setattr(mv_builder, "_render_ramped_segment", fake_ramp)
    monkeypatch.setattr(mv_builder.subprocess, "run", lambda cmd, check=True, **kwargs: None)
    res = mv_builder.build_mv(tl_path)
    assert res["valid"] is True
    assert dispatched == [(0, "pan_surge", False)]


def test_render_ramped_segment_cleans_temp_dirs_on_failure(tmp_path: Path, monkeypatch):
    (tmp_path / "a.mp4").write_bytes(b"")
    spec = MVTimelineSpec(
        char_id="test",
        title="Cleanup Test",
        master_audio="master.m4a",
        output_mp4="out.mp4",
        song_duration=5.0,
        min_shot_dur=3.5,
        rife_exe=str(tmp_path / "missing_rife"),
        clips=[
            TimelineClip(
                t_start=0.0,
                t_end=5.0,
                src="a.mp4",
                src_start=0.0,
                src_end=5.0,
                camera_group="g1",
                speed_ramp="pan_surge",
                label="ramp0",
            ),
        ],
    )
    work_dir = tmp_path / "ramp_fail_work"
    work_dir.mkdir()

    def failing_extract(cmd, check=True, **kwargs):
        (work_dir / "ramp_raw_00" / "frame_000001.png").write_bytes(b"x")
        raise RuntimeError("extract failed")

    monkeypatch.setattr(mv_builder.subprocess, "run", failing_extract)
    with pytest.raises(RuntimeError, match="extract failed"):
        mv_builder._render_ramped_segment(0, spec.clips[0], spec, tmp_path, work_dir, rife_avail=False, force=True)
    for prefix in ("ramp_raw_00", "ramp_rife_00", "ramp_warp_00"):
        assert not (work_dir / prefix).exists()


def test_validate_timeline_checks_encode_and_scroll_fields(tmp_path: Path, monkeypatch):
    def _base_spec(**overrides) -> MVTimelineSpec:
        kwargs = dict(
            char_id="test",
            title="Test MV",
            master_audio="master.m4a",
            output_mp4="out.mp4",
            song_duration=5.0,
            min_shot_dur=3.5,
            clips=[
                TimelineClip(t_start=0.0, t_end=5.0, src="a.mp4", src_start=0.0, src_end=5.0, camera_group="g1"),
            ],
        )
        kwargs.update(overrides)
        return MVTimelineSpec(**kwargs)

    for bad_crf in (-1, 52):
        with pytest.raises(ValueError, match="crf"):
            validate_timeline(_base_spec(crf=bad_crf), base_dir=tmp_path, check_files=False)

    for bad_br in ("bad", "0k", "-128k", "128kbps"):
        with pytest.raises(ValueError, match="audio_bitrate"):
            validate_timeline(_base_spec(audio_bitrate=bad_br), base_dir=tmp_path, check_files=False)

    with pytest.raises(ValueError, match="duration_s"):
        validate_timeline(_base_spec(scroll=ScrollSpec(enabled=True, duration_s=0.0)), base_dir=tmp_path, check_files=False)

    with pytest.raises(ValueError, match="scroll_end_s"):
        validate_timeline(
            _base_spec(scroll=ScrollSpec(enabled=True, duration_s=10.0, scroll_end_s=12.0)),
            base_dir=tmp_path,
            check_files=False,
        )

    with pytest.raises(ValueError, match="audio_loop_a_end"):
        validate_timeline(
            _base_spec(scroll=ScrollSpec(enabled=True, audio_loop_a_end=0.0)),
            base_dir=tmp_path,
            check_files=False,
        )

    for bad_color in ([256, 0, 0], [1, 2], [True, 0, 0], None):
        with pytest.raises(ValueError, match="color"):
            validate_timeline(
                _base_spec(scroll=ScrollSpec(enabled=True, sections=[{"header": "Friends", "color": bad_color, "items": []}])),
                base_dir=tmp_path,
                check_files=False,
            )

    with pytest.raises(ValueError, match="items"):
        validate_timeline(
            _base_spec(scroll=ScrollSpec(enabled=True, sections=[{"header": "Friends", "items": "not-a-list"}])),
            base_dir=tmp_path,
            check_files=False,
        )

    # Disabled scroll blocks are ignored for backward compatibility.
    validate_timeline(_base_spec(scroll=ScrollSpec(enabled=False, duration_s=0.0)), base_dir=tmp_path, check_files=False)

    # Missing scroll inset_image fails early when check_files=True.
    (tmp_path / "a.mp4").write_bytes(b"")
    monkeypatch.setattr(mv_builder, "probe_duration", lambda _p: 5.0)
    with pytest.raises(FileNotFoundError, match="inset_image"):
        validate_timeline(
            _base_spec(scroll=ScrollSpec(enabled=True, inset_image="missing_cover.webp")),
            base_dir=tmp_path,
            check_files=True,
        )


def test_resolve_scroll_font_and_build_scroll_lines(monkeypatch):
    for role, size in (("serif_bold", 22), ("serif_italic", 18), ("mono", 18)):
        font = resolve_scroll_font(role, size)
        assert font is not None

    monkeypatch.setitem(mv_builder.SCROLL_FONT_CANDIDATES, "serif_bold", ("/nonexistent/font.ttf",))
    fallback = resolve_scroll_font("serif_bold", 20)
    assert fallback is not None

    scroll = ScrollSpec(
        enabled=True,
        title="THANKS",
        subtitle="To everyone",
        sections=[
            {"header": "Friends", "color": [251, 146, 60], "items": ["Piper", "Cleo"]},
        ],
        gm_header="GMs",
        gm_names=["JaGator"],
    )
    entries, gm_y = build_scroll_lines(scroll, "F_TITLE", "F_SUB", "F_HDR", "F_BODY")
    assert entries[0] == ("THANKS", "F_TITLE", (248, 250, 252), 34)
    assert entries[1] == ("To everyone", "F_SUB", (203, 213, 225), 52)
    assert entries[2] == ("Friends", "F_HDR", (251, 146, 60), 34)
    assert entries[-3] == ("", "F_BODY", (0, 0, 0), 360)
    assert entries[-2] == ("GMs", "F_HDR", (252, 211, 77), 38)
    assert entries[-1] == ("JaGator", "F_BODY", (254, 243, 199), 28)
    assert gm_y == 34 + 52 + 34 + 26 + 26 + 360

    no_gm = ScrollSpec(enabled=True, title="END", lines=["Line 1"], gm_header="", gm_names=[])
    no_gm_entries, no_gm_y = build_scroll_lines(no_gm, "T", "S", "H", "B")
    assert len(no_gm_entries) == 2
    assert no_gm_y == 34 + 26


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
    assert "-vn" in captured["cmd"]
    assert "-c:a" in captured["cmd"]
    assert captured["cmd"][captured["cmd"].index("-c:a") + 1] == "copy"


def test_master_song_preset_pins_48khz_and_drops_video(tmp_path: Path, monkeypatch):
    char_dir = tmp_path / "AshE"
    char_dir.mkdir()
    master_yaml = char_dir / "AshE_master.yaml"
    master_yaml.write_text("", encoding="utf-8")
    audio_in = tmp_path / "synthv_raw.wav"
    audio_in.write_bytes(b"fake")

    fake_cinfo = {
        "id": "AshE",
        "name": "AshE",
        "path": str(master_yaml),
        "exists": True,
        "config": {"handle": "AshE", "name": "AshE"},
        "data": {"identity": {"handle": "AshE"}},
    }

    class FakeCharacterManager:
        def get_character(self, char_id: str):
            return fake_cinfo

    captured: dict = {}

    def fake_run(cmd, check=True):
        captured["cmd"] = cmd

    monkeypatch.setattr(master_audio, "CharacterManager", FakeCharacterManager)
    monkeypatch.setattr(master_audio.subprocess, "run", fake_run)
    monkeypatch.setattr(master_audio, "scrub_and_tag_m4a", lambda *a, **kw: None)

    master_audio.master_song(
        audio_path=audio_in,
        char_id="AshE",
        title="Vocal Test",
        preset="diaphragm_warm",
    )

    cmd = captured["cmd"]
    assert "-vn" in cmd
    assert "-ar" in cmd
    assert cmd[cmd.index("-ar") + 1] == "48000"


def test_master_song_blocks_preset_on_m4a_and_flowmusic(tmp_path: Path, monkeypatch):
    import pytest

    char_dir = tmp_path / "AshE"
    char_dir.mkdir()
    master_yaml = char_dir / "AshE_master.yaml"
    master_yaml.write_text("", encoding="utf-8")
    m4a_in = tmp_path / "track.m4a"
    m4a_in.write_bytes(b"fake")
    wav_in = tmp_path / "track.wav"
    wav_in.write_bytes(b"fake")
    pkg_md = tmp_path / "pkg.md"
    pkg_md.write_text(
        "# Song Package: Test\n\n## Production Spec\n- **Engine:** `flowmusic`\n- **Profile:** `synthpop`\n",
        encoding="utf-8",
    )

    fake_cinfo = {
        "id": "AshE",
        "name": "AshE",
        "path": str(master_yaml),
        "exists": True,
        "config": {"handle": "AshE", "name": "AshE"},
        "data": {"identity": {"handle": "AshE"}},
    }

    class FakeCharacterManager:
        def get_character(self, char_id: str):
            return fake_cinfo

    captured: dict = {}
    monkeypatch.setattr(master_audio, "CharacterManager", FakeCharacterManager)
    monkeypatch.setattr(master_audio.subprocess, "run", lambda cmd, check=True: captured.update(cmd=cmd))
    monkeypatch.setattr(master_audio, "scrub_and_tag_m4a", lambda *a, **kw: None)

    with pytest.raises(ValueError, match="force_preset"):
        master_audio.master_song(audio_path=m4a_in, char_id="AshE", title="T", preset="cyberpunk")

    with pytest.raises(ValueError, match="flowmusic"):
        master_audio.master_song(audio_path=wav_in, char_id="AshE", pkg_path=pkg_md, title="T", preset="diaphragm_warm")

    master_audio.master_song(audio_path=m4a_in, char_id="AshE", title="T", preset="cyberpunk", force_preset=True)
    cmd = captured["cmd"]
    assert "-vn" in cmd
    assert "-ar" in cmd
    assert cmd[cmd.index("-ar") + 1] == "48000"


def test_extract_output_audio_variants():
    import base64
    from types import SimpleNamespace

    payload = b"RIFFdemoWAVE"
    b64 = base64.b64encode(payload).decode("ascii")

    # Empty / unsupported payloads return None
    assert extract_output_audio(None) is None
    assert extract_output_audio(b"") is None
    assert extract_output_audio(bytearray()) is None
    assert extract_output_audio(SimpleNamespace(data="   ", mime_type="audio/wav")) is None
    assert extract_output_audio(SimpleNamespace(data=12345, mime_type="audio/wav")) is None
    assert extract_output_audio({"data": b"", "mime_type": "audio/wav"}) is None

    # Raw bytes / bytearray default to mp3
    assert extract_output_audio(payload) == (payload, "mp3")
    assert extract_output_audio(bytearray(payload)) == (payload, "mp3")

    # SDK AudioContent-like objects: standard, parameterized, aliased, and unknown MIME types
    assert extract_output_audio(SimpleNamespace(data=b64, mime_type="audio/wav")) == (payload, "wav")
    assert extract_output_audio(SimpleNamespace(data=b64, mime_type="audio/mp4; codecs=mp4a.40.2")) == (payload, "m4a")
    assert extract_output_audio(SimpleNamespace(data=payload, mime_type=" audio/X-WAV ")) == (payload, "wav")
    assert extract_output_audio(SimpleNamespace(data=b64, mime_type="audio/aiff")) == (payload, "aiff")
    assert extract_output_audio(SimpleNamespace(data=b64, mime_type="audio/opus")) == (payload, "opus")
    assert extract_output_audio(SimpleNamespace(data=b64, mime_type="audio/webm")) == (payload, "webm")
    assert extract_output_audio(SimpleNamespace(data=b64, mime_type="audio/l16")) == (payload, "pcm")
    assert extract_output_audio(SimpleNamespace(data=b64, mime_type="audio/x-flac")) == (payload, "flac")
    assert extract_output_audio(SimpleNamespace(data=b64, mime_type="audio/x-unknown")) == (payload, "mp3")

    # Data URI prefix strips header and infers MIME when mime_type is unset
    assert extract_output_audio(
        SimpleNamespace(data=f"data:audio/flac;base64,{b64}", mime_type=None)
    ) == (payload, "flac")

    # Explicit mime_type takes precedence over blank data URI MIME
    assert extract_output_audio(
        SimpleNamespace(data=f"data:;base64,{b64}", mime_type="audio/wave; rate=48000")
    ) == (payload, "wav")

    # Dict-shaped payloads work identically
    assert extract_output_audio({"data": b64, "mime_type": "audio/ogg"}) == (payload, "ogg")


def test_prep_song_package_generate_writes_typed_audio(tmp_path: Path, monkeypatch):
    import base64
    import subprocess
    import sys
    from types import ModuleType, SimpleNamespace

    from sr6core.media import song_prep

    pkg = tmp_path / "ending_demo_song_package.md"
    pkg.write_text(
        """# Song Package: Ending Demo

## Production Spec
- **Engine:** `flowmusic`
- **Profile:** `ballad`
- **BPM / Key:** `72 BPM, F# minor`
- **Style Prompt:** Sparse felt piano and solo cello in F-sharp minor
- **Exclude Styles:** drums in intro, major key
- **Phonetic Notes:** None

## Lyrics
[Verse 1]
Cold metal chair
""",
        encoding="utf-8",
    )

    payload = b"RIFFfakeWAVbytes"
    b64 = base64.b64encode(payload).decode("ascii")
    responses = [
        SimpleNamespace(output_audio=SimpleNamespace(data=b64, mime_type="audio/wav; codecs=1")),
        SimpleNamespace(output_audio=None),
    ]

    class FakeInteractions:
        def create(self, model: str, input: str):
            return responses.pop(0)

    class FakeClient:
        def __init__(self, api_key: str):
            assert api_key == "test-key"
            self.interactions = FakeInteractions()

    fake_dotenv = ModuleType("dotenv")
    fake_dotenv.load_dotenv = lambda: None
    fake_google = ModuleType("google")
    fake_genai = ModuleType("google.genai")
    fake_genai.Client = FakeClient
    fake_google.genai = fake_genai

    monkeypatch.setitem(sys.modules, "dotenv", fake_dotenv)
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        song_prep,
        "run_lyric_lint",
        lambda path: subprocess.CompletedProcess(args=[], returncode=0, stdout="OK", stderr=""),
    )

    out_dir = tmp_path / "out"
    res1 = prep_song_package(pkg, generate=True, out_dir=out_dir)
    expected_wav = out_dir / "ending_demo.wav"
    assert Path(res1["generated_audio"]) == expected_wav
    assert expected_wav.read_bytes() == payload

    res2 = prep_song_package(pkg, generate=True, out_dir=out_dir)
    assert res2["generated_audio"] is None


def test_master_song_missing_pkg_raises(tmp_path: Path, monkeypatch):
    import pytest

    char_dir = tmp_path / "AshE"
    char_dir.mkdir()
    master_yaml = char_dir / "AshE_master.yaml"
    master_yaml.write_text("", encoding="utf-8")
    wav_in = tmp_path / "track.wav"
    wav_in.write_bytes(b"fake")

    fake_cinfo = {
        "id": "AshE",
        "name": "AshE",
        "path": str(master_yaml),
        "exists": True,
        "config": {"handle": "AshE", "name": "AshE"},
        "data": {"identity": {"handle": "AshE"}},
    }

    class FakeCharacterManager:
        def get_character(self, char_id: str):
            return fake_cinfo

    def fail_if_called(cmd, check=True):
        raise AssertionError(f"subprocess.run should not be invoked: {cmd}")

    monkeypatch.setattr(master_audio, "CharacterManager", FakeCharacterManager)
    monkeypatch.setattr(master_audio.subprocess, "run", fail_if_called)

    missing_pkg = tmp_path / "nonexistent_pkg.md"
    with pytest.raises(FileNotFoundError, match="Song package not found"):
        master_audio.master_song(
            audio_path=wav_in,
            char_id="AshE",
            pkg_path=missing_pkg,
            preset="diaphragm_warm",
        )
