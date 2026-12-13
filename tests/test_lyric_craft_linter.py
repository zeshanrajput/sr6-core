"""Unit and integration tests for .agents/skills/lyric-craft/scripts/lint_lyrics.py."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / ".agents" / "skills" / "lyric-craft" / "scripts" / "lint_lyrics.py"

spec = importlib.util.spec_from_file_location("lint_lyrics", SCRIPT_PATH)
assert spec and spec.loader
lint_lyrics = importlib.util.module_from_spec(spec)
sys.modules["lint_lyrics"] = lint_lyrics
spec.loader.exec_module(lint_lyrics)


def run_linter(content: str, *extra_args: str, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    target = tmp_path / "draft.md"
    target.write_text(content, encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(SCRIPT_PATH), str(target), *extra_args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_cmudict_and_hiatus_syllable_accuracy() -> None:
    """Verify CMUdict + hiatus fallback fixes previous regex [aeiouy]+ undercounts."""
    assert lint_lyrics.count_word_syllables("playing") == 2
    assert lint_lyrics.count_word_syllables("crying") == 2
    assert lint_lyrics.count_word_syllables("quiet") == 2
    assert lint_lyrics.count_word_syllables("everywhere") == 3
    assert lint_lyrics.count_word_syllables("Ramune") == 3
    assert lint_lyrics.count_word_syllables("Four-oh-three") == 3
    assert lint_lyrics.count_word_syllables("handle's") == 2
    assert lint_lyrics.count_word_syllables("Shiawase") == 4
    assert lint_lyrics.count_word_syllables("Lagniappe") == 2
    # Compound decomposition & non-English CV-Ce loanwords
    assert lint_lyrics.count_word_syllables("armorlink") == 3
    assert lint_lyrics.count_word_syllables("cyberware") == 3
    assert lint_lyrics.count_word_syllables("kaze") == 2
    assert lint_lyrics.count_word_syllables("yume") == 2
    assert lint_lyrics.count_word_syllables("namaste") == 3


def test_adlib_parentheses_vs_stage_directions() -> None:
    """Short sung backing ad-libs are allowed; stage directions or speaker tags are errors."""
    lead, valid, bad = lint_lyrics.strip_valid_adlibs("Hashtag Not A Gun Adept! (Not a gun adept!)")
    assert lead == "Hashtag Not A Gun Adept!"
    assert valid == ["Not a gun adept!"]
    assert bad == []

    lead2, valid2, bad2 = lint_lyrics.strip_valid_adlibs("Walk away slow (whispering softly)")
    assert lead2 == "Walk away slow"
    assert valid2 == []
    assert bad2 == ["(whispering softly)"]

    _, valid3, bad3 = lint_lyrics.strip_valid_adlibs("(A) Table six in the corner booth")
    assert valid3 == []
    assert bad3 == ["(A)"]


def test_require_package_and_negative_style_prompt_warning(tmp_path: Path) -> None:
    """--require-package fails on bare lyrics and warns on negative words in Style Prompt."""
    bare = "[Verse 1]\nTable six in the corner booth\n"
    res_bare = run_linter(bare, "--require-package", "--strict", tmp_path=tmp_path)
    assert res_bare.returncode == 1
    assert "Missing coupled Song Package headers" in res_bare.stdout

    neg_pkg = """# Song Package: Test

## Narrative & Style Rationale
- **TTRPG Context:** Post-run Capitol Hill cafe clapback.
- **Recommended Style (`synthpop`):** Fits Seattle darkwave identity.

## Production Spec
- **Engine:** `flowmusic`
- **Profile:** `synthpop`
- **Style Prompt:** Darkwave synthpop, 124 BPM, no city pop, without ukulele
- **Exclude Styles:** stadium country

## Lyrics
[Verse 1]
Table six in the corner booth
Two cheap decks and a borrowed tooth

[Pre-Chorus]
Hands off the wire
Check who you pinged

[Chorus]
Four-oh-three, locked out cold
Keep it on the grid, my dear
"""
    res_neg = run_linter(neg_pkg, "--require-package", "--strict", tmp_path=tmp_path)
    assert res_neg.returncode == 1
    assert "Negative keyword" in res_neg.stdout


def test_self_rhyme_vs_intentional_refrain_and_phonetic_traps(tmp_path: Path) -> None:
    """Catch accidental self-rhymes, raw digits/symbols, and un-phoneticized lore terms."""
    bad_draft = """[Verse 1]
One sweet smile and a sharp-edged line
You dropped your cards and crossed the line
Paid 403 nuyen to MCT #win
"""
    res = run_linter(bad_draft, "--genre", "pop", "--strict", tmp_path=tmp_path)
    assert res.returncode == 1
    assert "Accidental self-rhyme" in res.stdout
    assert "Raw digits in sung lyric (403)" in res.stdout
    assert "Raw symbol(s) '#'" in res.stdout
    assert "Un-phoneticized lore/foreign term 'nuyen'" in res.stdout

    # Intentional full-line mantra repeat should NOT trigger accidental self-rhyme
    mantra_draft = """[Chorus]
Indigo and gold,
Lighting up the rain.
Too fast to hold,
Too bright to cage.
Indigo and gold,
Watch the skyline fade.
"""
    res_mantra = run_linter(mantra_draft, "--genre", "electronic", "--strict", tmp_path=tmp_path)
    assert res_mantra.returncode == 0
    assert "Accidental self-rhyme" not in res_mantra.stdout


def test_valid_coupled_nola_brass_package_passes_strict(tmp_path: Path) -> None:
    """A complete coupled NOLA brass Song Package auto-detects profile and passes --strict."""
    pkg = """# Song Package: Second-Line Override

## Narrative & Style Rationale
- **TTRPG Context:** Post-SMH 2083-02 celebration in New Orleans with River People friends.
- **Recommended Style (`nola-brass`):** Fuses AshE's dual-vocal synth hook with Bourbon Street second-line brass.
- **Alternate Directions Considered:** Gothic coffin-cello torch jazz (`jazz-torch`) or pure `electronic` bounce remix.

## Production Spec
- **Engine:** `flowmusic`
- **Profile:** `nola-brass`
- **BPM / Key:** `118 BPM, G minor`
- **Style Prompt:** New Orleans second-line brass fused with dark synthpop, 118 BPM, G minor, syncopated snare roll, dirty sousaphone bass, punchy trumpet stabs, overdriven electric guitar, dual-female-vocal call-and-response harmonies
- **Exclude Styles:** sterile euro-trance, acoustic campfire folk, bro-country
- **Phonetic Notes:** 'ben-yay' spelled phonetically for beignet if used; all numbers spelled out.

## Lyrics
[Intro]
[Syncopated second-line snare rimshot, dirty sousaphone riff and keytar stab]

[Verse 1 - Female Vocal A, warm]
Powdered sugar on a velvet sleeve,
Brass is rolling down on Burgundy.
Painted eggs inside a gilded hall,
Watched the white jack-rabbit jump the wall.

[Pre-Chorus - Both]
Hear that snare drum talk,
Step right on the chalk!

[Chorus - Duet Harmony]
Marching through the humid rain, (hey now!)
Let the trumpets clear the lane!
Gold and violet on the street,
Second-line beneath our feet!

[Verse 2 - Female Vocal B, cool]
Velvet ropes and crystal on the tray,
Slipped the lock and danced the night away.
Every horn on Bourbon knows the score,
Leave the calling card beside the door.

[Final Chorus - Duet Harmony]
Marching through the humid rain, (hey now!)
Let the trumpets clear the lane!
Gold and violet on the street,
Second-line beneath our feet!

[Brass Solo]
[Dirty sousaphone, wailing trumpet, and overdriven electric guitar trading bars]

[Outro]
Second-line beneath our feet...
"""
    res = run_linter(pkg, "--require-package", "--strict", "--show-stress", tmp_path=tmp_path)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "profile=nola-brass" in res.stdout
    assert "Status: PASS" in res.stdout


def test_cyberpunk_profiles_and_aliases_resolve() -> None:
    """All 4 cyberpunk profiles and media-inspired aliases resolve cleanly."""
    assert lint_lyrics.resolve_genre("darksynth").name == "darksynth"
    assert lint_lyrics.resolve_genre("vexelstrom").name == "darksynth"
    assert lint_lyrics.resolve_genre("big-beat").name == "big-beat"
    assert lint_lyrics.resolve_genre("dnb").name == "big-beat"
    assert lint_lyrics.resolve_genre("trip-hop").name == "trip-hop"
    assert lint_lyrics.resolve_genre("phantom-liberty").name == "trip-hop"
    assert lint_lyrics.resolve_genre("cyber-metal").name == "cyber-metal"
    assert lint_lyrics.resolve_genre("samurai").name == "cyber-metal"
    assert lint_lyrics.resolve_genre("dream-pop").name == "synthpop"
    assert lint_lyrics.resolve_genre("post-punk").name == "pop-punk"
    assert lint_lyrics.resolve_genre("rage-rap").name == "hiphop"
    assert lint_lyrics.resolve_genre("cyber-choral").name == "global-fusion"


def test_flowmusic_total_line_pacing_budget(tmp_path: Path) -> None:
    """Overstuffed slow-BPM ballads warn under flowmusic --strict, but not under synthv."""
    long_ballad = "\n".join(
        ["[Verse 1]"]
        + [f"Walking through the rain on avenue {w}" for w in ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty")]
        + ["[Chorus]"]
        + [f"Hold the quiet line until the morning {w}" for w in ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty")]
    )
    res_flow = run_linter(long_ballad, "--genre", "ballad", "--engine", "flowmusic", "--strict", tmp_path=tmp_path)
    assert res_flow.returncode == 1
    assert "exceeds ballad flowmusic pacing cap" in res_flow.stdout

    res_synthv = run_linter(long_ballad, "--genre", "ballad", "--engine", "synthv", tmp_path=tmp_path)
    assert "exceeds ballad flowmusic pacing cap" not in res_synthv.stdout
