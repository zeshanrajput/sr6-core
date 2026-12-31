"""Unit tests for `sr6core.media.lyrics_sync`, FFmpeg ASS path escaping, and MeFeed `<track>` support."""

from __future__ import annotations

from pathlib import Path, PureWindowsPath

import pytest

from sr6core.media.lyrics_sync import (
    align_lyrics_to_words,
    parse_lyrics_with_speakers,
    render_ass,
    render_srt,
    render_vtt,
    sync_lyrics,
)
from sr6core.media.models import LyricCue, TimedWord
from sr6core.media.mv_builder import _escape_ffmpeg_filter_path
from sr6core.narrative.mefeed import add_mefeed_post


def test_parse_lyrics_with_speakers_song_package(tmp_path: Path):
    pkg = tmp_path / "demo_song_package.md"
    pkg.write_text(
        """# Song Package: Demo Duet

## Production Spec
- **Engine:** `flowmusic`
- **Profile:** `kpop`
- **BPM / Key:** `132 BPM`
- **Style Prompt:** Glossy synthpop
- **Exclude Styles:** heavy metal

## Lyrics
[Intro]
[Sparkling koto plucks over glossy Rhodes chords]

[Verse 1 - Vocal A, bright soprano]
Sticky table, singing out of key,
Tangled mic cord, booth made just for three.

[Verse 1 - Vocal B, cool alto]
Half the city sleeping on the beat,

[Chorus - Dual Female Vocals, stacked harmonies]
Ne-ma-wa-shi, tend the root!

[Dance Break - Sparkling koto solo]

[Final Chorus - Dual Female Vocals]
Ne-ma-wa-shi, watch it bloom!

[Outro - Airy dual vocal tag]
Stay right here~
""",
        encoding="utf-8",
    )
    cues = parse_lyrics_with_speakers(pkg)
    assert len(cues) == 6
    assert cues[0].speaker == "Ash"
    assert cues[1].speaker == "Ash"
    assert cues[2].speaker == "E"
    assert cues[3].speaker == "AshE"
    assert cues[4].speaker == "AshE"
    assert cues[5].speaker == "AshE"
    assert cues[0].section == "Verse 1"
    assert cues[3].section == "Chorus"
    assert all(not c.text.startswith("[") for c in cues)


def test_parse_lyrics_with_speakers_plain_txt(tmp_path: Path):
    txt = tmp_path / "lyrics.txt"
    txt.write_text(
        """[Intro — Fender Rhodes & Rain]

[Verse 1 — Aisling]
Cold pipes leak in the dark,

[Bridge — Étaín]
Suits crack crab by the bay,

[Chorus — Dual Harmony]
Give us grace tonight.
""",
        encoding="utf-8",
    )
    cues = parse_lyrics_with_speakers(txt)
    assert [c.speaker for c in cues] == ["Ash", "E", "AshE"]
    assert [c.text for c in cues] == [
        "Cold pipes leak in the dark,",
        "Suits crack crab by the bay,",
        "Give us grace tonight.",
    ]


def test_align_lyrics_monotonic_and_repeated_chorus_disambiguation():
    cues = [
        LyricCue(index=1, text="Indigo and gold", speaker="AshE", section="Chorus"),
        LyricCue(index=2, text="Neon city fades", speaker="Ash", section="Verse"),
        LyricCue(index=3, text="Indigo and gold", speaker="AshE", section="Final Chorus"),
    ]
    whisper_words = [
        # First chorus around 2s
        TimedWord(text="indigo", start_s=2.0, end_s=2.4),
        TimedWord(text="and", start_s=2.4, end_s=2.55),
        TimedWord(text="gold", start_s=2.55, end_s=3.1),
        # Verse around 10s (intentionally missing so it must interpolate)
        # Final chorus around 20s
        TimedWord(text="indigo", start_s=20.0, end_s=20.5),
        TimedWord(text="and", start_s=20.5, end_s=20.65),
        TimedWord(text="gold", start_s=20.65, end_s=21.2),
    ]
    aligned = align_lyrics_to_words(cues, whisper_words, max_duration=25.0)
    assert len(aligned) == 3
    # First chorus anchored near 2s, NOT jumped to 20s
    assert 1.8 <= aligned[0].start_s <= 2.2
    # Final chorus anchored near 20s
    assert 19.8 <= aligned[2].start_s <= 20.2
    # Unanchored middle cue interpolated monotonically between them
    assert aligned[0].end_s <= aligned[1].start_s < aligned[1].end_s <= aligned[2].start_s
    assert aligned[-1].end_s <= 25.0
    # Strict per-word monotonicity
    for cue in aligned:
        assert len(cue.words) == len(cue.text.split())
        for prev_w, cur_w in zip(cue.words, cue.words[1:]):
            assert prev_w.end_s <= cur_w.start_s


def test_align_lyrics_clamps_to_max_duration():
    cues = [LyricCue(index=1, text="We run through rain", speaker="Ash")]
    whisper_words = [
        TimedWord(text="we", start_s=9.0, end_s=9.2),
        TimedWord(text="run", start_s=9.2, end_s=9.5),
        TimedWord(text="through", start_s=9.5, end_s=9.9),
        TimedWord(text="rain", start_s=10.5, end_s=12.0),  # past max_duration
    ]
    aligned = align_lyrics_to_words(cues, whisper_words, max_duration=10.0)
    assert 0.0 <= aligned[0].start_s < aligned[0].end_s <= 10.0


def test_render_vtt_srt_and_ass():
    cues = [
        LyricCue(
            index=1,
            text="Keep the lights on",
            speaker="Ash",
            start_s=1.25,
            end_s=3.5,
            words=[
                TimedWord(text="Keep", start_s=1.25, end_s=1.75),
                TimedWord(text="the", start_s=1.75, end_s=2.0),
                TimedWord(text="lights", start_s=2.0, end_s=2.75),
                TimedWord(text="on", start_s=2.75, end_s=3.5),
            ],
        ),
        LyricCue(
            index=2,
            text="Stay right here",
            speaker="E",
            start_s=4.0,
            end_s=6.0,
            words=[
                TimedWord(text="Stay", start_s=4.0, end_s=4.6),
                TimedWord(text="right", start_s=4.6, end_s=5.2),
                TimedWord(text="here", start_s=5.2, end_s=6.0),
            ],
        ),
    ]

    vtt = render_vtt(cues, karaoke_tags=False)
    assert vtt.startswith("WEBVTT\n")
    assert "00:00:01.250 --> 00:00:03.500" in vtt
    assert "<v Ash>Keep the lights on</v>" in vtt
    assert "<v E>Stay right here</v>" in vtt

    vtt_k = render_vtt(cues, karaoke_tags=True)
    assert "<00:00:01.750>" in vtt_k

    srt = render_srt(cues)
    assert "00:00:01,250 --> 00:00:03,500" in srt
    assert "<v " not in srt
    assert "Keep the lights on" in srt

    ass = render_ass(cues, title="Test Track", karaoke=True)
    assert "Style: Ash," in ass
    assert "Style: E," in ass
    assert "Style: AshE," in ass
    assert "&H00FEB4D8" in ass  # Ash pastel-indigo BGR
    assert "&H004DD3FC" in ass  # E solar-gold BGR
    assert r"{\kf50}Keep" in ass


def test_escape_ffmpeg_filter_path(tmp_path: Path):
    native = tmp_path / "nemawashi_mv" / "Ash's captions.ass"
    escaped_native = _escape_ffmpeg_filter_path(native)
    assert r"\'" in escaped_native
    assert ":" not in escaped_native.replace("\\:", "")
    assert "\\" not in escaped_native.replace("\\:", "").replace("\\'", "")

    win = PureWindowsPath(r"C:\GitHub\sr6-core\characters\AshE\media\nemawashi_mv\captions.ass")
    escaped_win = _escape_ffmpeg_filter_path(win)
    assert "C\\:" in escaped_win
    assert "\\" not in escaped_win.replace("\\:", "").replace("\\'", "")


def test_mefeed_add_with_captions(tmp_path: Path):
    mf = tmp_path / "mefeed.qmd"
    mf.write_text("# `@AshE_Official`\n\n## Pinned: Tracklist\n\n---\n\n## Older Post\n\nHi.\n", encoding="utf-8")

    # captions without video fails
    with pytest.raises(ValueError, match="requires video_src"):
        add_mefeed_post(
            char_id="AshE",
            title="Bad",
            captions_src="../media/test.vtt",
            mefeed_path_override=mf,
        )

    # non-.vtt local captions fails
    with pytest.raises(ValueError, match=r"\.vtt"):
        add_mefeed_post(
            char_id="AshE",
            title="Bad Ext",
            video_src="../media/test.mp4",
            captions_src="../media/test.srt",
            mefeed_path_override=mf,
        )

    # valid video + captions emits <source> and <track>
    res = add_mefeed_post(
        char_id="AshE",
        title="Captioned Drop",
        video_src="../media/test_mv.mp4",
        poster_src="../images/test_cover.webp",
        captions_src="../media/test_mv.vtt",
        mefeed_path_override=mf,
    )
    block = res["post_block"]
    assert '<source src="../media/test_mv.mp4" type="video/mp4">' in block
    assert '<track kind="captions" src="../media/test_mv.vtt" srclang="en" label="Lyrics (EN)" default>' in block


def test_sync_lyrics_prompt_is_opt_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    audio = tmp_path / "song.m4a"
    audio.write_bytes(b"fake")
    lyrics = tmp_path / "lyrics.txt"
    lyrics.write_text("[Verse 1 - Ash]\nKeep the lights on\n", encoding="utf-8")

    seen_prompts: list[str] = []

    def fake_transcribe(audio_path: Path, model_size: str = "small", initial_prompt: str = ""):
        seen_prompts.append(initial_prompt)
        return [TimedWord(text="keep", start_s=1.0, end_s=1.4)]

    monkeypatch.setattr("sr6core.media.lyrics_sync.transcribe_words_whisper", fake_transcribe)

    # Default: no initial_prompt auto-fed
    sync_lyrics(
        audio_path=audio,
        lyrics_path=lyrics,
        out_stem=tmp_path / "out_default",
        max_duration=10.0,
    )
    # Explicit opt-in prompt is forwarded
    sync_lyrics(
        audio_path=audio,
        lyrics_path=lyrics,
        out_stem=tmp_path / "out_prompt",
        max_duration=10.0,
        initial_prompt="Nemawashi, obi, sake",
    )

    assert seen_prompts == ["", "Nemawashi, obi, sake"]
