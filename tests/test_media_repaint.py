"""Unit tests for `sr6core.media.repaint`."""

from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import pytest

from sr6core.media.repaint import (
    apply_phonetic_subs,
    clone_mp4_atoms,
    compose_vocal_stem_mix,
    encode_and_tag_output,
    parse_repaint_span,
    parse_seeds,
    run_repaint,
    splice_repainted_segment,
    write_wav_f32,
)


def test_parse_repaint_span_valid():
    assert parse_repaint_span("36.42:37.45") == pytest.approx((36.42, 37.45))
    assert parse_repaint_span("0:1.5") == pytest.approx((0.0, 1.5))


@pytest.mark.parametrize("bad", ["", "12.5", "1:2:3", "5:5", "10:4", "-1:2", "a:b"])
def test_parse_repaint_span_invalid(bad: str):
    with pytest.raises(ValueError):
        parse_repaint_span(bad)


def test_parse_seeds():
    assert parse_seeds("42") == [42]
    assert parse_seeds("42, 101,403, 2081") == [42, 101, 403, 2081]
    with pytest.raises(ValueError):
        parse_seeds("  ,  ")


def test_apply_phonetic_subs_preserves_case_and_word_boundaries():
    lyrics = "Check who you pinged\nPinged again\nPINGED!\nUnpinged stays intact"
    out = apply_phonetic_subs(lyrics, ["pinged=pingd"])
    assert "Check who you pingd" in out
    assert "Pingd again" in out
    assert "PINGD!" in out
    assert "Unpinged stays intact" in out
    # Original string unchanged
    assert "Check who you pinged" in lyrics


def test_splice_bit_exact_outside_crossfade_and_smooth_boundary():
    sr = 48000
    dur_s = 2.0
    n = int(sr * dur_s)
    t = np.arange(n, dtype=np.float32) / sr
    # Original: steady 440 Hz stereo sine at amplitude 0.25
    orig = np.stack([0.25 * np.sin(2 * np.pi * 440 * t)] * 2, axis=1).astype(np.float32)
    # Generated: same phase 440 Hz stereo sine at 0.5x amplitude (to verify RMS matching)
    gen = (orig * 0.5).astype(np.float32)

    spliced = splice_repainted_segment(
        orig_pcm=orig,
        gen_pcm=gen,
        sample_rate=sr,
        start_s=0.5,
        end_s=1.0,
        crossfade_s=0.030,
        match_rms=True,
        max_gain_db=6.5,
    )

    cf = int(round(0.030 * sr))
    fade_start = int(round(0.5 * sr)) - cf
    fade_end = int(round(1.0 * sr)) + cf
    # Exact bit identity outside fade zone
    assert np.array_equal(spliced[:fade_start], orig[:fade_start])
    assert np.array_equal(spliced[fade_end:], orig[fade_end:])
    # RMS matching brings 0.5x sine right back onto original sine
    max_inner_err = float(np.max(np.abs(spliced[fade_start:fade_end] - orig[fade_start:fade_end])))
    assert max_inner_err < 1e-4


def test_splice_caps_loud_peak_below_098():
    sr = 48000
    n = sr
    orig = np.full((n, 2), 0.1, dtype=np.float32)
    gen = np.full((n, 2), 2.5, dtype=np.float32)

    spliced = splice_repainted_segment(
        orig_pcm=orig,
        gen_pcm=gen,
        sample_rate=sr,
        start_s=0.2,
        end_s=0.4,
        crossfade_s=0.02,
        match_rms=False,
    )
    assert float(np.max(np.abs(spliced))) <= 0.98 + 1e-6


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_clone_mp4_atoms_keeps_canonical_lyrics(tmp_path: Path):
    from mutagen.mp4 import MP4, MP4Cover

    sr = 48000
    t = np.arange(sr // 2, dtype=np.float32) / sr
    tone = np.stack([0.2 * np.sin(2 * np.pi * 440 * t)] * 2, axis=1).astype(np.float32)
    wav_a = tmp_path / "src.wav"
    wav_b = tmp_path / "dst.wav"
    write_wav_f32(wav_a, tone, sr)
    write_wav_f32(wav_b, tone, sr)

    m4a_src = tmp_path / "src.m4a"
    encode_and_tag_output(wav_a, m4a_src)
    src = MP4(str(m4a_src))
    src["\xa9nam"] = ["403 Forbidden"]
    src["\xa9ART"] = ["AshE"]
    src["aART"] = ["AshE"]
    src["\xa9alb"] = ["Indigo & Gold"]
    src["\xa9day"] = ["2081"]
    src["\xa9gen"] = ["Darkwave / Synthpop"]
    src["\xa9lyr"] = ["Check who you pinged"]
    src["covr"] = [MP4Cover(b"\xff\xd8\xff\xe0testjpeg", imageformat=MP4Cover.FORMAT_JPEG)]
    src.save()

    # Conditioning lyrics had "pingd", final cloned output must retain canonical "pinged".
    _ = apply_phonetic_subs("Check who you pinged", ["pinged=pingd"])
    m4a_dst = tmp_path / "dst.m4a"
    encode_and_tag_output(wav_b, m4a_dst, src_audio=m4a_src)

    dst = MP4(str(m4a_dst))
    assert dst.tags["\xa9nam"] == ["403 Forbidden"]
    assert dst.tags["\xa9ART"] == ["AshE"]
    assert dst.tags["aART"] == ["AshE"]
    assert dst.tags["\xa9alb"] == ["Indigo & Gold"]
    assert dst.tags["\xa9day"] == ["2081"]
    assert dst.tags["\xa9gen"] == ["Darkwave / Synthpop"]
    assert dst.tags["\xa9lyr"] == ["Check who you pinged"]
    assert "pingd" not in dst.tags["\xa9lyr"][0]
    assert "covr" in dst.tags


def test_compose_vocal_stem_mix_preserves_stereo_backing_and_matches_vocal_rms():
    sr = 48000
    n = int(sr * 2.0)
    t = np.arange(n, dtype=np.float32) / sr
    # Wide stereo backing (opposite phase on L/R)
    backing_sig = 0.2 * np.sin(2 * np.pi * 220 * t)
    orig_backing = np.stack([backing_sig, -backing_sig], axis=1).astype(np.float32)
    # Centered original vocal
    vocal_sig = 0.15 * np.sin(2 * np.pi * 440 * t)
    orig_vocals = np.stack([vocal_sig, vocal_sig], axis=1).astype(np.float32)
    # Centered repainted vocal at 0.5x amplitude
    gen_vocals = (orig_vocals * 0.5).astype(np.float32)

    mixed = compose_vocal_stem_mix(
        orig_backing=orig_backing,
        orig_vocals=orig_vocals,
        gen_vocals=gen_vocals,
        sample_rate=sr,
        rel_start_s=0.5,
        rel_end_s=1.0,
        crossfade_s=0.030,
        match_rms=True,
        max_gain_db=6.5,
    )

    s_i, e_i = int(0.5 * sr), int(1.0 * sr)
    # Stereo side channel (L - R) comes purely from orig_backing and must be untouched (0 dB delta)
    side_orig = (orig_backing[s_i:e_i, 0] - orig_backing[s_i:e_i, 1])
    side_mixed = (mixed[s_i:e_i, 0] - mixed[s_i:e_i, 1])
    assert float(np.max(np.abs(side_mixed - side_orig))) < 1e-5

    # Vocal-only RMS matching brings 0.5x vocal right back onto orig_vocals
    orig_total = orig_backing + orig_vocals
    assert float(np.max(np.abs(mixed[s_i:e_i] - orig_total[s_i:e_i]))) < 1e-4

    # Outside crossfade region stays bit-identical to orig_backing + orig_vocals
    cf = int(round(0.030 * sr))
    assert np.array_equal(mixed[: s_i - cf], orig_total[: s_i - cf])
    assert np.array_equal(mixed[e_i + cf :], orig_total[e_i + cf :])


def test_compose_vocal_stem_mix_recovers_stereo_width_and_eq():
    sr = 48000
    n = int(sr * 2.0)
    t = np.arange(n, dtype=np.float32) / sr
    rng = np.random.default_rng(7)
    orig_backing = np.zeros((n, 2), dtype=np.float32)
    # Wide stereo original vocal with rich mid + high energy
    mono_v = (0.12 * np.sin(2 * np.pi * 600 * t) + 0.08 * np.sin(2 * np.pi * 3200 * t)).astype(np.float32)
    side_v = (0.05 * rng.standard_normal(n)).astype(np.float32)
    orig_vocals = np.stack([mono_v + side_v, mono_v - side_v], axis=1).astype(np.float32)
    # Narrow mono, duller repainted vocal (high band attenuated -4 dB)
    dull_v = (0.12 * np.sin(2 * np.pi * 600 * t) + 0.05 * np.sin(2 * np.pi * 3200 * t)).astype(np.float32)
    gen_vocals = np.stack([dull_v, dull_v], axis=1).astype(np.float32)

    mixed = compose_vocal_stem_mix(
        orig_backing=orig_backing,
        orig_vocals=orig_vocals,
        gen_vocals=gen_vocals,
        sample_rate=sr,
        rel_start_s=0.5,
        rel_end_s=1.5,
        crossfade_s=0.030,
        match_rms=True,
        match_eq=True,
        match_stereo=True,
    )

    s_i, e_i = int(0.5 * sr), int(1.5 * sr)
    o_m = 0.5 * (orig_vocals[s_i:e_i, 0] + orig_vocals[s_i:e_i, 1])
    o_s = 0.5 * (orig_vocals[s_i:e_i, 0] - orig_vocals[s_i:e_i, 1])
    m_m = 0.5 * (mixed[s_i:e_i, 0] + mixed[s_i:e_i, 1])
    m_s = 0.5 * (mixed[s_i:e_i, 0] - mixed[s_i:e_i, 1])
    sm_orig = float(np.sqrt(np.mean(o_s ** 2)) / np.sqrt(np.mean(o_m ** 2)))
    sm_mix = float(np.sqrt(np.mean(m_s ** 2)) / np.sqrt(np.mean(m_m ** 2)))
    assert abs(20.0 * np.log10(sm_mix / sm_orig)) < 1.0


def test_run_repaint_master_passes_canonical_lyrics_override(tmp_path: Path, monkeypatch):
    from sr6core.media import repaint

    src_audio = tmp_path / "src.m4a"
    src_audio.write_bytes(b"fake")
    out_audio = tmp_path / "out.m4a"
    lyrics_file = tmp_path / "lyrics.txt"
    canonical = "Hold onto the foo tonight\n"
    lyrics_file.write_text(canonical, encoding="utf-8")

    pcm = np.zeros((48000, 2), dtype=np.float32)
    captured_encode: list[dict] = []
    captured_jobs_lyrics: list[str] = []

    monkeypatch.setattr(repaint, "decode_audio_f32", lambda *a, **kw: pcm.copy())
    monkeypatch.setattr(repaint, "write_wav_f32", lambda *a, **kw: None)

    def fake_run_jobs(**kw):
        captured_jobs_lyrics.append(kw["lyrics"])
        raw_wav = tmp_path / "raw.wav"
        raw_wav.write_bytes(b"fake")
        return [{"id": "span1_seed42", "start_s": 0.1, "end_s": 0.5, "raw_wav": str(raw_wav), "success": True}]

    def fake_encode(**kw):
        captured_encode.append(kw)
        return kw["out_path"]

    monkeypatch.setattr(repaint, "run_repaint_jobs", fake_run_jobs)
    monkeypatch.setattr(repaint, "encode_and_tag_output", fake_encode)

    # Case A: canonical lyrics preserved even when phonetic_subs alter conditioning lyrics
    run_repaint(
        audio_path=src_audio,
        spans=["0.1:0.5"],
        caption="test",
        out_path=out_audio,
        lyrics_path=lyrics_file,
        phonetic_subs=("foo=bar",),
        seeds="42",
    )
    assert "bar" in captured_jobs_lyrics[-1]
    assert "foo" not in captured_jobs_lyrics[-1]
    assert captured_encode[-1]["lyrics_override"] == canonical

    # Case B: omitting lyrics_path passes None so existing source ©lyr is not overwritten with ""
    run_repaint(
        audio_path=src_audio,
        spans=["0.1:0.5"],
        caption="test",
        out_path=out_audio,
        lyrics_path=None,
        seeds="42",
    )
    assert captured_encode[-1]["lyrics_override"] is None


