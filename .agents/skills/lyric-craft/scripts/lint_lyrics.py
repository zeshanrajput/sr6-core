"""Prosody, syllable-budget, and AI-slop linter for song lyrics."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

GENRE_CAPS = {
    "pop": 9,
    "ballad": 11,
    "hiphop": 15,
}

BANNED_SLOP = [
    r"\bneon\b",
    r"\bshadows?\b",
    r"\becho(?:es)?\b",
    r"\bwhispers?\b",
    r"\bstatic\b",
    r"\bghost in the machine\b",
    r"\bsymphony\b",
    r"\bchains?\b",
    r"\bunchained\b",
    r"\bashes\b",
    r"\bphoenix\b",
    r"\belectric veins\b",
    r"\bdigital dreams?\b",
    r"\bbinary\b",
    r"\bshatter(?:ed|ing|s)?\b",
    r"\bendless night\b",
    r"\bdancing in the dark\b",
    r"\bpulse\b",
    r"\bheartbeat\b",
]

CLICHE_RHYMES = [
    ("fire", "desire"),
    ("heart", "apart"),
    ("night", "light"),
    ("fly", "sky"),
    ("forever", "together"),
]

HARSH_ENDINGS = ("sts", "sks", "kts", "dths", "pts")

COMMON_MONOSYLLABLES = {
    "are", "aye", "bye", "eye", "eyes", "fire", "hour", "our", "ours",
    "there", "their", "theyre", "where", "were", "here", "youre", "were",
    "the", "one", "once", "some", "come", "done", "gone", "love", "move",
    "give", "live", "have", "make", "take", "wake", "fade", "cage", "line",
    "mind", "ride", "side", "time", "wide", "edge", "rain", "hold", "gold",
    "fast", "glass", "blur", "her", "down", "rail", "three", "two", "go",
    "name", "fly", "night", "bright", "can", "all", "on", "in", "to", "for",
}


def count_word_syllables(word: str) -> int:
    clean = re.sub(r"[^a-z]", "", word.lower())
    if not clean:
        return 0
    if clean in COMMON_MONOSYLLABLES:
        return 1

    # Remove silent trailing 'e', 'es', 'ed' when preceded by a consonant/vowel pattern
    if len(clean) > 3 and clean.endswith("ed") and clean[-3] not in "td":
        clean = clean[:-2]
    elif len(clean) > 3 and clean.endswith("es") and clean[-3] not in "sxz":
        clean = clean[:-2]
    elif len(clean) > 2 and clean.endswith("e") and not clean.endswith("le"):
        clean = clean[:-1]

    groups = re.findall(r"[aeiouy]+", clean)
    count = len(groups)

    if len(clean) > 2 and clean.endswith("le") and clean[-3] not in "aeiouy":
        count += 1

    return max(1, count)


def count_line_syllables(line: str) -> int:
    words = re.findall(r"[A-Za-z0-9']+", line)
    return sum(count_word_syllables(w) for w in words)


def parse_sections(text: str) -> list[tuple[str, list[tuple[int, str]]]]:
    sections: list[tuple[str, list[tuple[int, str]]]] = []
    current_name = "Header"
    current_lines: list[tuple[int, str]] = []

    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            if current_lines:
                sections.append((current_name, current_lines))
            current_name = line[1:-1].strip()
            current_lines = []
        else:
            current_lines.append((lineno, line))

    if current_lines:
        sections.append((current_name, current_lines))
    return sections


def main() -> int:
    parser = argparse.ArgumentParser(description="Lint song lyrics for prosody, syllable budgets, and AI slop.")
    parser.add_argument("path", help="Path to lyrics file, or '-' for stdin")
    parser.add_argument("--genre", choices=sorted(GENRE_CAPS), default="pop")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero on warnings as well as errors")
    args = parser.parse_args()

    text = sys.stdin.read() if args.path == "-" else Path(args.path).read_text(encoding="utf-8")
    cap = GENRE_CAPS[args.genre]
    sections = parse_sections(text)

    errors = 0
    warnings = 0
    verse_counts: dict[str, list[int]] = {}

    for sec_name, lines in sections:
        sec_lower = sec_name.lower()
        is_chorus = "chorus" in sec_lower
        sec_syllables: list[int] = []
        end_words: set[str] = set()

        print(f"\n[{sec_name}]")
        for lineno, line in lines:
            if re.search(r"\([^)]*\)", line):
                print(
                    f"  L{lineno:02d} [ERROR] Inline parenthetical (AI engines may sing this aloud; move to [Bracket Tag]): {line}"
                )
                errors += 1

            syl = count_line_syllables(line)
            sec_syllables.append(syl)
            status = "OK"
            if syl > cap:
                status = f"WARN >{cap}"
                warnings += 1
            print(f"  L{lineno:02d} [{syl:2d} syl | {status}] {line}")

            lower_line = line.lower()
            for pattern in BANNED_SLOP:
                if re.search(pattern, lower_line):
                    print(f"       [WARN] Banned AI-lyric slop matched ({pattern})")
                    warnings += 1

            words = re.findall(r"[a-z]+", lower_line)
            if words:
                last_word = words[-1]
                end_words.add(last_word)
                if is_chorus and last_word.endswith(HARSH_ENDINGS):
                    print(f"       [WARN] Harsh consonant-cluster Chorus ending: '{last_word}'")
                    warnings += 1

        for w1, w2 in CLICHE_RHYMES:
            if w1 in end_words and w2 in end_words:
                print(f"  [WARN] Cliché greeting-card rhyme pair in [{sec_name}]: {w1}/{w2}")
                warnings += 1

        if sec_lower.startswith("verse 1"):
            verse_counts["v1"] = sec_syllables
        elif sec_lower.startswith("verse 2"):
            verse_counts["v2"] = sec_syllables

    if "v1" in verse_counts and "v2" in verse_counts:
        v1, v2 = verse_counts["v1"], verse_counts["v2"]
        if len(v1) == len(v2):
            for idx, (c1, c2) in enumerate(zip(v1, v2), start=1):
                if abs(c1 - c2) > 2:
                    print(f"\n[WARN] Verse 1 vs Verse 2 line {idx} symmetry mismatch: {c1} vs {c2} syllables")
                    warnings += 1

    print(f"\nSummary: {errors} error(s), {warnings} warning(s) [genre={args.genre}, cap={cap}]")
    if errors > 0 or (args.strict and warnings > 0):
        print("Status: FAIL")
        return 1
    if warnings > 0:
        print("Status: WARN")
        return 0
    print("Status: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
