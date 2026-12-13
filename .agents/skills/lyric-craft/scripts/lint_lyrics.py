"""Prosody, phonetic syllable-budget, pronunciation-trap, and production-package linter for song lyrics."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import re
import sys
from pathlib import Path

import pronouncing
import yaml


@dataclass(frozen=True)
class SectionBudget:
    min_syl: int
    ideal_max: int
    hard_cap: int


@dataclass(frozen=True)
class GenreProfile:
    name: str
    school: str
    verse: SectionBudget
    pre: SectionBudget
    chorus: SectionBudget
    bridge: SectionBudget
    max_verse_diff: int = 2
    sustained_chorus: bool = True
    allow_mantra_repeats: bool = False
    max_total_lines: int = 46
    max_total_syllables: int = 380


PROFILES: dict[str, GenreProfile] = {
    "synthpop": GenreProfile(
        name="synthpop",
        school="Max Martin Melodic Math (Synthpop / Darkwave)",
        verse=SectionBudget(5, 8, 9),
        pre=SectionBudget(3, 6, 8),
        chorus=SectionBudget(4, 8, 9),
        bridge=SectionBudget(4, 8, 9),
        max_verse_diff=2,
        sustained_chorus=True,
        max_total_lines=44,
        max_total_syllables=360,
    ),
    "electronic": GenreProfile(
        name="electronic",
        school="Electronic Mantra & Negative Space (French-Touch / House / Club)",
        verse=SectionBudget(2, 6, 8),
        pre=SectionBudget(2, 5, 7),
        chorus=SectionBudget(2, 6, 7),
        bridge=SectionBudget(2, 6, 7),
        max_verse_diff=2,
        sustained_chorus=True,
        allow_mantra_repeats=True,
        max_total_lines=36,
        max_total_syllables=220,
    ),
    "pop-punk": GenreProfile(
        name="pop-punk",
        school="Driving 8th-Note Riff & Gang-Vocal Anthem (Pop-Punk / Grunge / Rock)",
        verse=SectionBudget(6, 10, 11),
        pre=SectionBudget(4, 8, 10),
        chorus=SectionBudget(5, 9, 11),
        bridge=SectionBudget(4, 9, 11),
        max_verse_diff=2,
        sustained_chorus=True,
        max_total_lines=54,
        max_total_syllables=520,
    ),
    "ballad": GenreProfile(
        name="ballad",
        school="Pat Pattison Prosodic Motion & Rubato Storytelling (Ballad / Folk)",
        verse=SectionBudget(5, 10, 11),
        pre=SectionBudget(4, 8, 10),
        chorus=SectionBudget(4, 9, 15),
        bridge=SectionBudget(4, 10, 11),
        max_verse_diff=2,
        sustained_chorus=True,
        max_total_lines=34,
        max_total_syllables=270,
    ),
    "rnb": GenreProfile(
        name="rnb",
        school="Melismatic Pocket & Syncopated Space (R&B / Neo-Soul)",
        verse=SectionBudget(4, 8, 9),
        pre=SectionBudget(3, 6, 8),
        chorus=SectionBudget(3, 8, 15),
        bridge=SectionBudget(3, 8, 9),
        max_verse_diff=2,
        sustained_chorus=True,
        max_total_lines=34,
        max_total_syllables=270,
    ),
    "hiphop": GenreProfile(
        name="hiphop",
        school="Percussive Flow Grid (Hip-Hop / Hyperpop / Rap)",
        verse=SectionBudget(7, 14, 16),
        pre=SectionBudget(5, 11, 13),
        chorus=SectionBudget(5, 11, 13),
        bridge=SectionBudget(6, 13, 15),
        max_verse_diff=3,
        sustained_chorus=False,
        max_total_lines=64,
        max_total_syllables=720,
    ),
    "industrial": GenreProfile(
        name="industrial",
        school="Aggro Minimalist Stomp (Industrial / EBM)",
        verse=SectionBudget(4, 8, 9),
        pre=SectionBudget(3, 6, 8),
        chorus=SectionBudget(3, 7, 8),
        bridge=SectionBudget(3, 8, 9),
        max_verse_diff=2,
        sustained_chorus=False,
        max_total_lines=44,
        max_total_syllables=360,
    ),
    "darksynth": GenreProfile(
        name="darksynth",
        school="Midtempo Cyber-Bass & Synthwave Pulse (Darksynth / Vexelstrom)",
        verse=SectionBudget(4, 7, 8),
        pre=SectionBudget(3, 6, 7),
        chorus=SectionBudget(3, 7, 8),
        bridge=SectionBudget(3, 7, 8),
        max_verse_diff=2,
        sustained_chorus=True,
        allow_mantra_repeats=True,
        max_total_lines=32,
        max_total_syllables=220,
    ),
    "big-beat": GenreProfile(
        name="big-beat",
        school="Breakbeat / DnB Rave Hook & Kinetic Mantra (Big-Beat / Breakcore)",
        verse=SectionBudget(3, 7, 8),
        pre=SectionBudget(2, 5, 7),
        chorus=SectionBudget(2, 6, 7),
        bridge=SectionBudget(3, 7, 8),
        max_verse_diff=2,
        sustained_chorus=False,
        allow_mantra_repeats=True,
        max_total_lines=38,
        max_total_syllables=260,
    ),
    "trip-hop": GenreProfile(
        name="trip-hop",
        school="Downtempo Noir Atmosphere & Spy-Thriller Tension (Trip-Hop / Cloud-Noir)",
        verse=SectionBudget(5, 9, 10),
        pre=SectionBudget(3, 7, 8),
        chorus=SectionBudget(4, 8, 9),
        bridge=SectionBudget(4, 9, 10),
        max_verse_diff=2,
        sustained_chorus=True,
        max_total_lines=28,
        max_total_syllables=210,
    ),
    "cyber-metal": GenreProfile(
        name="cyber-metal",
        school="Chrome-Rock / Industrial-Metal Riff & Anthemic Shout (Cyber-Metal / Samurai)",
        verse=SectionBudget(5, 10, 12),
        pre=SectionBudget(4, 8, 10),
        chorus=SectionBudget(4, 9, 11),
        bridge=SectionBudget(4, 10, 12),
        max_verse_diff=2,
        sustained_chorus=False,
        max_total_lines=48,
        max_total_syllables=430,
    ),
    "nola-brass": GenreProfile(
        name="nola-brass",
        school="Second-Line Syncopation & Call-and-Response (NOLA Brass / Swamp-Blues / Torch Jazz)",
        verse=SectionBudget(5, 10, 11),
        pre=SectionBudget(4, 8, 9),
        chorus=SectionBudget(4, 9, 10),
        bridge=SectionBudget(4, 9, 10),
        max_verse_diff=2,
        sustained_chorus=True,
        max_total_lines=44,
        max_total_syllables=360,
    ),
    "jpop-anisong": GenreProfile(
        name="jpop-anisong",
        school="A-Melo / B-Melo / Sabi High-Velocity Lift (Neo-Tokyo J-Pop / Anisong / J-Rock)",
        verse=SectionBudget(6, 10, 12),
        pre=SectionBudget(5, 9, 11),
        chorus=SectionBudget(6, 10, 12),
        bridge=SectionBudget(5, 10, 12),
        max_verse_diff=2,
        sustained_chorus=True,
        max_total_lines=54,
        max_total_syllables=520,
    ),
    "kpop": GenreProfile(
        name="kpop",
        school="Multi-Texture Switch-Up & Killing-Part Hook (Seoul K-Pop)",
        verse=SectionBudget(5, 12, 14),
        pre=SectionBudget(4, 8, 10),
        chorus=SectionBudget(4, 8, 10),
        bridge=SectionBudget(4, 9, 11),
        max_verse_diff=3,
        sustained_chorus=True,
        max_total_lines=54,
        max_total_syllables=520,
    ),
    "global-fusion": GenreProfile(
        name="global-fusion",
        school="Cross-Cultural Groove & Code-Switched Hook ('Sapphire' Global Pop Fusion)",
        verse=SectionBudget(5, 9, 10),
        pre=SectionBudget(4, 7, 9),
        chorus=SectionBudget(4, 8, 10),
        bridge=SectionBudget(4, 9, 10),
        max_verse_diff=2,
        sustained_chorus=True,
        max_total_lines=44,
        max_total_syllables=360,
    ),
}

GENRE_ALIASES: dict[str, str] = {
    "pop": "synthpop",
    "darkwave": "synthpop",
    "dream-pop": "synthpop",
    "indie-electro": "synthpop",
    "art-pop": "synthpop",
    "body-heat": "synthpop",
    "mantra": "electronic",
    "club": "electronic",
    "french-touch": "electronic",
    "rock": "pop-punk",
    "grunge": "pop-punk",
    "post-punk": "pop-punk",
    "coldwave": "pop-punk",
    "dance-punk": "pop-punk",
    "folk": "ballad",
    "acoustic": "ballad",
    "soul": "rnb",
    "rap": "hiphop",
    "hyperpop": "hiphop",
    "rage-rap": "hiphop",
    "trap-metal": "hiphop",
    "glitch-hop": "hiphop",
    "cyber-rap": "hiphop",
    "ebm": "industrial",
    "synthwave": "darksynth",
    "midtempo-bass": "darksynth",
    "cyber-bass": "darksynth",
    "vexelstrom": "darksynth",
    "breakbeat": "big-beat",
    "dnb": "big-beat",
    "drum-and-bass": "big-beat",
    "acid-techno": "big-beat",
    "breakcore": "big-beat",
    "rave": "big-beat",
    "downtempo": "trip-hop",
    "noir-electronic": "trip-hop",
    "phantom-liberty": "trip-hop",
    "cloud-noir": "trip-hop",
    "nu-metal": "cyber-metal",
    "industrial-metal": "cyber-metal",
    "chrome-rock": "cyber-metal",
    "samurai": "cyber-metal",
    "post-hardcore": "cyber-metal",
    "blues-brass": "nola-brass",
    "second-line": "nola-brass",
    "jazz-torch": "nola-brass",
    "jazz-noir": "nola-brass",
    "jpop": "jpop-anisong",
    "jrock": "jpop-anisong",
    "sapphire": "global-fusion",
    "world-pop": "global-fusion",
    "cyber-choral": "global-fusion",
}

ALL_GENRE_CHOICES = sorted(set(PROFILES) | set(GENRE_ALIASES))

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
    ("burn", "yearn"),
    ("tears", "fears"),
    ("knees", "please"),
]

HARSH_ENDINGS = ("sts", "sks", "kts", "dths", "pts")

WEAK_LINE_ENDINGS = {
    "the", "a", "an", "of", "and", "or", "but", "with", "than", "nor",
}

COMMON_HETERONYMS = {
    "bow", "bows", "bowed", "bowing",
    "lead", "leads",
    "tear", "tears",
    "wind", "winds", "winding",
    "wound", "wounds",
    "read",
    "live", "lives",
    "row", "rows",
    "close",
}

STAGE_DIRECTION_PARENS = re.compile(
    r"\b(whisper(?:ing|ed|s)?|spoken|soft(?:ly)?|loud(?:ly)?|belt(?:ing)?|falsetto|"
    r"harmon(?:y|ies)|duet|both|solo|synth|guitar|bass|drum(?:s)?|riff|fade(?:\s+out)?|"
    r"echo|reverb|laugh(?:s|ing)?|sigh(?:s|ing)?|scream(?:s|ing)?|vocal(?:s)?|"
    r"intro|outro|arpeggio|keytar|cello|brass|pause|beat|instrument(?:al)?)\b",
    re.IGNORECASE,
)

SPEAKER_TAG_PARENS = re.compile(r"^\(\s*(?:[A-Z]|Vocal\s*[A-Z0-9]+|Ash|Aisling|E|Étaín|Etain)\s*\)$", re.IGNORECASE)

SECTION_HEADER_PREFIX = re.compile(
    r"^(intro|verse|pre[-\s]?chorus|chorus|post[-\s]?chorus|hook|refrain|bridge|"
    r"spoken(?:\s+break|\s+interlude)?|instrumental(?:\s+break)?|interlude|"
    r"(?:guitar|keytar|synth|brass|cello|drum|bass|sax)\s+solo|solo|"
    r"drop|filter\s+build|build|beat\s+switch|dance\s+break|breakdown|"
    r"final\s+chorus|final\s+refrain|outro|ending|coda|end)\b",
    re.IGNORECASE,
)

STYLE_NEGATION_RE = re.compile(r"\b(no|not|without|avoid|never|exclude|excluding)\b", re.IGNORECASE)
RAW_DIGIT_RE = re.compile(r"\b\d+\b")
RAW_SYMBOL_RE = re.compile(r"[#¥$%@/&+]")

SIBILANT_PHONEMES = {"S", "Z", "SH", "ZH", "CH", "JH"}

# Known multi-syllable loanwords / domain terms not in CMUdict
KNOWN_OOV_SYLLABLES: dict[str, int] = {
    "ramune": 3,
    "keytar": 2,
    "synthpop": 2,
    "darkwave": 2,
    "hyperpop": 3,
    "anisong": 3,
    "kime": 2,
    "sabi": 2,
    "sitare": 3,
    "wargi": 2,
    "chamke": 2,
    "beignet": 2,
    "beignets": 2,
    "lagniappe": 2,
    "nuyen": 2,
    "nuyens": 2,
    "aisling": 2,
    "etain": 2,
    "étaín": 2,
    "shiawase": 4,
    "cyberdeck": 3,
    "commlink": 2,
    "gridlink": 2,
}

IPA_TERM_SYLLABLES: dict[str, int] = {
    "étaín": 2,
    "etain": 2,
    "aro": 3,
    "aros": 3,
    "apds": 4,
    "asdf": 4,
    "cas": 3,
    "goshintai": 3,
    "apophenian": 5,
}


def load_sr6_pronunciations() -> tuple[dict[str, str], list[tuple[re.Pattern[str], str, str]]]:
    """Load canonical term mappings (single-word and multi-word) from reference/pronunciations.yaml."""
    repo_root = Path(__file__).resolve().parents[4]
    yaml_path = repo_root / "reference" / "pronunciations.yaml"
    if not yaml_path.exists():
        return {}, []
    try:
        data = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
        terms = data.get("terms") or {}
        single: dict[str, str] = {}
        multi: list[tuple[re.Pattern[str], str, str]] = []
        for k, v in terms.items():
            ks, vs = str(k), str(v)
            k_low = ks.lower()
            single[k_low] = vs
            if " " in k_low:
                pat = re.compile(r"\b" + re.escape(ks) + r"\b", re.IGNORECASE)
                multi.append((pat, ks, vs))
        return single, multi
    except Exception:
        return {}, []


SR6_PRONUNCIATIONS, SR6_MULTI_PRONUNCIATIONS = load_sr6_pronunciations()


def try_cmudict_compound_or_inflection(low: str) -> int | None:
    """Resolve English compounds (e.g. armorlink, cyberware) and inflections via CMUdict before OOV fallback."""
    # Common inflections of CMUdict stems
    if len(low) > 4 and low.endswith("ing"):
        for stem in (low[:-3], low[:-3] + "e"):
            p = pronouncing.phones_for_word(stem)
            if p:
                return pronouncing.syllable_count(p[0]) + 1
    if len(low) > 4 and low.endswith("ed"):
        for stem in (low[:-2], low[:-1]):
            p = pronouncing.phones_for_word(stem)
            if p:
                last_ph = re.sub(r"\d", "", p[0].split()[-1])
                return pronouncing.syllable_count(p[0]) + (1 if last_ph in {"T", "D"} else 0)
    if len(low) > 4 and low.endswith("ly"):
        p = pronouncing.phones_for_word(low[:-2])
        if p:
            return pronouncing.syllable_count(p[0]) + 1

    # Two-part English compounds (e.g., armor+link, cyber+ware, street+lamp)
    if len(low) >= 6:
        for idx in range(3, len(low) - 2):
            left, right = low[:idx], low[idx:]
            pl = pronouncing.phones_for_word(left)
            pr = pronouncing.phones_for_word(right)
            if pl and pr:
                return pronouncing.syllable_count(pl[0]) + pronouncing.syllable_count(pr[0])
    return None


def fallback_syllable_count(word: str) -> int:
    """Hiatus-, glide-, and loanword-aware heuristic for true OOV / non-English words."""
    clean = word.lower()
    if clean in KNOWN_OOV_SYLLABLES:
        return KNOWN_OOV_SYLLABLES[clean]

    alpha = re.sub(r"[^a-z]", "", clean)
    if not alpha:
        return 0
    if alpha in KNOWN_OOV_SYLLABLES:
        return KNOWN_OOV_SYLLABLES[alpha]
    if len(alpha) <= 3:
        groups = re.findall(r"[aeiouy]+", alpha)
        return max(1, len(groups))

    # Separate consonant-glide 'y' before a vowel (e.g., playing -> pla-ing, kayak -> ka-ak, yume -> cume)
    processed = re.sub(r"^y(?=[aeiou])", "c", alpha)
    processed = re.sub(r"(?<=[aeiou])y(?=[aeiou])", "c", processed)

    # Split common two-syllable vowel hiatuses
    for pattern, repl in [
        (r"([aeiou])(ing)$", r"\1-\2"),
        (r"quie", "qui-e"),
        (r"([prt])io([tnm])", r"\1i-o\2"),
        (r"cha([o])", r"cha-\1"),
        (r"po(em)", r"po-\1"),
        (r"ru(in)", r"ru-\1"),
        (r"fl(uid)", r"flu-\1"),
        (r"ne(on)", r"ne-\1"),
        (r"di(o|a)\b", r"di-\1"),
    ]:
        processed = re.sub(pattern, repl, processed)

    # Because standard English words/compounds are already resolved by CMUdict, remaining OOV tokens
    # ending in a single vowel 'e' (e.g. Japanese kaze/yume/ramune, Punjabi chamke/sitare, Hindi namaste)
    # pronounce final '-e' unless ending in French '-que'/'-gue' or English '-le'.
    if processed.endswith(("que", "gue")) and len(processed) > 4:
        processed = processed[:-2]

    groups = re.findall(r"[aeiouy]+", processed)
    return max(1, len(groups))


def count_single_token_syllables(token: str) -> int:
    """Count syllables for a single un-hyphenated word using SR6 YAML, CMUdict, then fallback."""
    low = token.lower().strip("'")
    if not low:
        return 0

    if low in IPA_TERM_SYLLABLES:
        return IPA_TERM_SYLLABLES[low]
    if low in KNOWN_OOV_SYLLABLES:
        return KNOWN_OOV_SYLLABLES[low]

    if low in SR6_PRONUNCIATIONS:
        mapped = SR6_PRONUNCIATIONS[low]
        if not mapped.startswith("["):
            parts = re.findall(r"[A-Za-z']+", mapped)
            if parts and not (len(parts) == 1 and parts[0].lower() == low):
                return sum(count_single_token_syllables(p) for p in parts)

    phones = pronouncing.phones_for_word(low)
    if phones:
        return pronouncing.syllable_count(phones[0])

    compound_syl = try_cmudict_compound_or_inflection(low)
    if compound_syl is not None:
        return compound_syl

    # Possessive / contraction "'s" handling (e.g., handle's, mother's, Seattle's)
    if low.endswith("'s") and len(low) > 2:
        base = low[:-2]
        base_phones = pronouncing.phones_for_word(base)
        if base_phones:
            last_phone = re.sub(r"\d", "", base_phones[0].split()[-1])
            extra = 1 if last_phone in SIBILANT_PHONEMES else 0
            return pronouncing.syllable_count(base_phones[0]) + extra
        extra = 1 if base.endswith(("s", "x", "z", "ch", "sh", "ce", "ge", "se")) else 0
        return fallback_syllable_count(base) + extra

    # Poetic elisions like pow'r, heav'n
    if "'" in low:
        unapost = low.replace("'", "")
        p2 = pronouncing.phones_for_word(unapost)
        if p2:
            return max(1, pronouncing.syllable_count(p2[0]) - 1)

    return fallback_syllable_count(low)


def count_word_syllables(word: str) -> int:
    """Count syllables across potentially hyphenated tokens (e.g. Four-oh-three)."""
    if "-" in word:
        parts = [p for p in word.split("-") if p]
        return sum(count_single_token_syllables(p) for p in parts)
    return count_single_token_syllables(word)


def strip_valid_adlibs(line: str) -> tuple[str, list[str], list[str]]:
    """Separate main lead lyric from (backing ad-libs), returning (lead_line, valid_adlibs, bad_parens)."""
    valid_adlibs: list[str] = []
    bad_parens: list[str] = []

    def _classify(match: re.Match[str]) -> str:
        full = match.group(0)
        inner = match.group(1).strip()
        words = re.findall(r"[A-Za-z0-9']+", inner)
        if (
            not inner
            or SPEAKER_TAG_PARENS.match(full)
            or STAGE_DIRECTION_PARENS.search(inner)
            or len(words) > 5
        ):
            bad_parens.append(full)
        else:
            valid_adlibs.append(inner)
        return " "

    lead_line = re.sub(r"\(([^)]*)\)", _classify, line)
    lead_line = re.sub(r"\s+", " ", lead_line).strip()
    return lead_line, valid_adlibs, bad_parens


def count_line_syllables(lead_line: str) -> int:
    words = re.findall(r"[A-Za-z0-9\u00C0-\u024F'-]+", lead_line)
    return sum(count_word_syllables(w) for w in words if any(ch.isalpha() for ch in w))


@dataclass
class PackageMetadata:
    is_package: bool = False
    has_rationale: bool = False
    engine: str | None = None
    profile: str | None = None
    style_prompt: str | None = None
    exclude_styles: str | None = None
    phonetic_notes: str = ""
    lyrics_text: str = ""
    lyrics_start_line: int = 1


def extract_package(text: str) -> PackageMetadata:
    """Detect and parse a coupled Song Package if Markdown headers/spec fields exist."""
    lines = text.splitlines()
    has_package_header = any(
        re.match(r"^#{1,3}\s+(Song Package|Narrative\s*&\s*Style Rationale|Production Spec|Lyrics)\b", ln.strip(), re.IGNORECASE)
        for ln in lines
    )
    if not has_package_header:
        return PackageMetadata(is_package=False, lyrics_text=text, lyrics_start_line=1)

    meta = PackageMetadata(is_package=True)
    lyrics_lines: list[str] = []
    in_lyrics = False
    in_code_fence = False
    lyrics_start = 1

    for idx, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if re.match(r"^#{1,3}\s+Narrative\s*&\s*Style Rationale\b", stripped, re.IGNORECASE):
            meta.has_rationale = True
            in_lyrics = False
            continue
        if re.match(r"^#{1,3}\s+Lyrics\b", stripped, re.IGNORECASE):
            in_lyrics = True
            lyrics_start = idx + 1
            continue
        if in_lyrics:
            if stripped.startswith("```"):
                if not in_code_fence and not lyrics_lines:
                    in_code_fence = True
                    lyrics_start = idx + 1
                    continue
                elif in_code_fence:
                    in_code_fence = False
                    break
            if not in_code_fence and re.match(r"^#{1,3}\s+\S+", stripped):
                break
            lyrics_lines.append(raw)
            continue

        # Parse spec bullets outside ## Lyrics
        m_field = re.match(r"^[-*]\s*\*\*([^*:]+):?\*\*:?\s*(.*)$", stripped)
        if m_field:
            key = m_field.group(1).strip().lower()
            val = m_field.group(2).strip().strip("`")
            if key == "engine":
                meta.engine = val.lower()
            elif key in ("profile", "genre"):
                meta.profile = val.lower()
            elif key == "style prompt":
                meta.style_prompt = val
            elif key in ("exclude styles", "excluded styles"):
                meta.exclude_styles = val
            elif key == "phonetic notes":
                meta.phonetic_notes = val

    meta.lyrics_text = "\n".join(lyrics_lines) if lyrics_lines else ""
    meta.lyrics_start_line = lyrics_start
    return meta


@dataclass
class LyricLine:
    lineno: int
    raw: str
    is_directive: bool = False


def parse_sections(text: str, start_lineno: int = 1) -> list[tuple[str, list[LyricLine]]]:
    sections: list[tuple[str, list[LyricLine]]] = []
    current_name = "Header"
    current_lines: list[LyricLine] = []
    has_opened_section = False

    for offset, raw in enumerate(text.splitlines()):
        lineno = start_lineno + offset
        line = raw.strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            inner = line[1:-1].strip()
            if SECTION_HEADER_PREFIX.match(inner) or not has_opened_section:
                if has_opened_section:
                    sections.append((current_name, current_lines))
                elif current_lines:
                    sections.append((current_name, current_lines))
                current_name = inner
                current_lines = []
                has_opened_section = True
            else:
                # Instrumental / stage directive inside an existing section (e.g. under [Intro] or [Outro])
                current_lines.append(LyricLine(lineno=lineno, raw=line, is_directive=True))
        else:
            current_lines.append(LyricLine(lineno=lineno, raw=line, is_directive=False))

    if has_opened_section or current_lines:
        sections.append((current_name, current_lines))
    return sections


def classify_section_budget(sec_name: str, profile: GenreProfile) -> tuple[str, SectionBudget | None]:
    low = sec_name.lower()
    if any(k in low for k in ("spoken",)):
        return "spoken", None
    if any(k in low for k in ("intro", "outro", "instrumental", "solo", "drop", "build", "dance break", "interlude", "ending", "coda")):
        if low.startswith("outro"):
            return "outro", profile.chorus
        return "instrumental", None
    if "pre-chorus" in low or "pre chorus" in low or "prechorus" in low:
        return "pre", profile.pre
    if "chorus" in low or "hook" in low or "refrain" in low:
        return "chorus", profile.chorus
    if "bridge" in low or "breakdown" in low:
        return "bridge", profile.bridge
    if "verse" in low:
        return "verse", profile.verse
    return "other", profile.verse


def line_stress_contour(lead_line: str) -> str:
    """Return compact DA/dum lexical stress contour from CMUdict where available."""
    words = re.findall(r"[A-Za-z0-9\u00C0-\u024F']+", lead_line)
    parts: list[str] = []
    for w in words:
        low = w.lower().strip("'")
        if not low:
            continue
        phones = pronouncing.phones_for_word(low)
        if phones:
            st = pronouncing.stresses(phones[0])
            beats = "-".join("DA" if c in ("1", "2") else "dum" for c in st)
            parts.append(beats)
        else:
            syl = count_word_syllables(w)
            parts.append("-".join(["?"] * max(1, syl)))
    return " ".join(parts)


def find_unphoneticized_lore_terms(lead_line: str, phonetic_notes: str) -> list[tuple[str, str]]:
    """Detect single- and multi-word terms in reference/pronunciations.yaml whose spoken form differs."""
    flagged: list[tuple[str, str]] = []
    seen_spans: list[tuple[int, int]] = []
    notes_low = phonetic_notes.lower()

    for pat, raw_key, mapped in SR6_MULTI_PRONUNCIATIONS:
        for m in pat.finditer(lead_line):
            if raw_key.lower() in notes_low:
                continue
            if mapped.lower().replace(" ", "").replace("-", "") == raw_key.lower().replace(" ", "").replace("-", ""):
                continue
            flagged.append((m.group(0), mapped))
            seen_spans.append((m.start(), m.end()))

    for m in re.finditer(r"[A-Za-z0-9\u00C0-\u024F'-]+", lead_line):
        if any(s <= m.start() and m.end() <= e for s, e in seen_spans):
            continue
        tok = m.group(0)
        clean_tok = re.sub(r"'s$", "", tok)
        low = clean_tok.lower()
        if low in ("wasn't", "breathed", "breathes", "bow", "bows", "bowed", "bowing", "pieter", "brynne"):
            continue
        if low in SR6_PRONUNCIATIONS:
            mapped = SR6_PRONUNCIATIONS[low]
            if mapped.lower().replace(" ", "").replace("-", "") == low.replace("-", ""):
                continue
            if low in notes_low:
                continue
            flagged.append((clean_tok, mapped))
    return flagged


def resolve_genre(name: str) -> GenreProfile:
    key = name.lower().strip()
    key = GENRE_ALIASES.get(key, key)
    if key not in PROFILES:
        raise ValueError(f"Unknown genre/profile '{name}'. Choices: {', '.join(ALL_GENRE_CHOICES)}")
    return PROFILES[key]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Lint song lyrics and coupled production packages for prosody, CMU phonetics, genre syllable budgets, and AI slop."
    )
    parser.add_argument("path", help="Path to lyrics/package file, or '-' for stdin")
    parser.add_argument(
        "--genre",
        choices=ALL_GENRE_CHOICES,
        default=None,
        help="Target musical style profile (auto-detected from Production Spec if omitted; defaults to synthpop)",
    )
    parser.add_argument(
        "--engine",
        choices=["flowmusic", "synthv"],
        default=None,
        help="Target vocal engine (defaults to flowmusic unless specified in Production Spec)",
    )
    parser.add_argument(
        "--require-package",
        action="store_true",
        help="Require full coupled Song Package (Narrative Rationale, Style Prompt, Exclude Styles, Lyrics)",
    )
    parser.add_argument(
        "--show-stress",
        action="store_true",
        help="Print CMUdict DA-dum lexical stress contours beneath each lyric line",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero on warnings as well as errors",
    )
    args = parser.parse_args()

    raw_text = sys.stdin.read() if args.path == "-" else Path(args.path).read_text(encoding="utf-8")
    pkg = extract_package(raw_text)

    errors = 0
    warnings = 0
    infos = 0

    engine = (args.engine or pkg.engine or "flowmusic").lower()
    if engine not in ("flowmusic", "synthv"):
        print(f"[WARN] Unrecognized engine '{engine}' in spec; defaulting to 'flowmusic'")
        warnings += 1
        engine = "flowmusic"

    genre_input = args.genre or pkg.profile or "synthpop"
    try:
        profile = resolve_genre(genre_input)
    except ValueError as exc:
        print(f"[ERROR] {exc}")
        return 1

    print(f"=== Lyric Craft Linter | profile={profile.name} ({profile.school}) | engine={engine} ===")

    if args.require_package and not pkg.is_package:
        print(
            "[ERROR] Missing coupled Song Package headers (expected '## Narrative & Style Rationale', '## Production Spec', and '## Lyrics')."
        )
        errors += 1

    if pkg.is_package:
        if not pkg.has_rationale:
            print("[WARN] Song Package is missing '## Narrative & Style Rationale' (TTRPG context & style choice review).")
            warnings += 1
        if engine == "flowmusic":
            if not pkg.style_prompt:
                print("[ERROR] Flowmusic package is missing '- **Style Prompt:**' in '## Production Spec'.")
                errors += 1
            else:
                neg_match = STYLE_NEGATION_RE.search(pkg.style_prompt)
                if neg_match:
                    print(
                        f"[WARN] Negative keyword '{neg_match.group(0)}' inside Style Prompt (keyword parsers may activate unwanted styles; move exclusions to '- **Exclude Styles:**')."
                    )
                    warnings += 1
            if not pkg.exclude_styles:
                print("[WARN] Flowmusic package is missing '- **Exclude Styles:**' anti-drift tags in '## Production Spec'.")
                warnings += 1
        if not pkg.lyrics_text.strip():
            print("[ERROR] Song Package '## Lyrics' section is empty.")
            return 1

    lyrics_body = pkg.lyrics_text if pkg.is_package else raw_text
    sections = parse_sections(lyrics_body, start_lineno=pkg.lyrics_start_line)

    verse_counts: dict[str, list[int]] = {}
    kind_syllables: dict[str, list[int]] = {"verse": [], "pre": [], "chorus": []}
    total_sung_lines = 0
    total_sung_syllables = 0

    for sec_name, lines in sections:
        sec_kind, budget = classify_section_budget(sec_name, profile)
        is_chorus = sec_kind == "chorus"
        is_spoken = sec_kind == "spoken"
        sec_syllables: list[int] = []
        end_words_with_line: list[tuple[int, str, str]] = []

        print(f"\n[{sec_name}]")
        for item in lines:
            lineno, line = item.lineno, item.raw
            if item.is_directive:
                print(f"  L{lineno:02d} [DIRECTIVE] {line}")
                continue

            lead_line, valid_adlibs, bad_parens = strip_valid_adlibs(line)

            for bp in bad_parens:
                print(
                    f"  L{lineno:02d} [ERROR] Stage direction or oversized cue in parentheses {bp} (AI engines sing parentheses aloud; move directions to [Square Brackets]): {line}"
                )
                errors += 1

            if engine == "synthv" and valid_adlibs:
                print(
                    f"  L{lineno:02d} [WARN] Inline ad-lib ({', '.join(valid_adlibs)}) in SynthV mode — assign backing vocals to Track 2 in .svp."
                )
                warnings += 1

            is_quoted_spoken = is_spoken or (lead_line.startswith('"') and lead_line.endswith('"'))
            syl = count_line_syllables(lead_line)

            if not is_quoted_spoken:
                sec_syllables.append(syl)

            status = "SPOKEN" if is_quoted_spoken else "OK"
            if not is_quoted_spoken and budget is not None:
                if syl > budget.hard_cap:
                    status = f"WARN >{budget.hard_cap}"
                    warnings += 1
                elif syl > budget.ideal_max:
                    status = f"OK (tight: {budget.min_syl}-{budget.ideal_max})"

            adlib_note = f"  (+ad-lib: {', '.join(valid_adlibs)})" if valid_adlibs else ""
            print(f"  L{lineno:02d} [{syl:2d} syl | {status}] {lead_line}{adlib_note}")
            if args.show_stress and lead_line and not is_quoted_spoken:
                print(f"       [STRESS] {line_stress_contour(lead_line)}")

            # Raw digits & raw symbols check for flowmusic vocal lines
            if engine == "flowmusic" and lead_line:
                digits = RAW_DIGIT_RE.findall(lead_line)
                if digits:
                    print(
                        f"       [ERROR] Raw digits in sung lyric ({', '.join(digits)}) — spell phonetically (e.g. '403' -> 'Four-oh-three')."
                    )
                    errors += 1
                symbols = RAW_SYMBOL_RE.findall(lead_line)
                if symbols:
                    uniq_sym = "".join(dict.fromkeys(symbols))
                    print(
                        f"       [ERROR] Raw symbol(s) '{uniq_sym}' in sung lyric — spell out as sung words (e.g. 'Hashtag', 'new yen', 'and')."
                    )
                    errors += 1

            lower_line = lead_line.lower()
            for pattern in BANNED_SLOP:
                if re.search(pattern, lower_line):
                    print(f"       [WARN] Banned AI-lyric slop matched ({pattern})")
                    warnings += 1

            # Pronunciation & heteronym checks
            if engine == "flowmusic" and lead_line:
                lore_hits = find_unphoneticized_lore_terms(lead_line, pkg.phonetic_notes)
                for raw_term, phonetic_val in lore_hits:
                    print(
                        f"       [WARN] Un-phoneticized lore/foreign term '{raw_term}' (flowmusic lacks pronunciations.yaml -> '{phonetic_val}'; spell phonetically, cut lore jargon, or confirm in '- **Phonetic Notes:**')."
                    )
                    warnings += 1

            words = re.findall(r"[a-z\u00e0-\u024f']+", lower_line)
            clean_words = [w.strip("'") for w in words if w.strip("'")]

            for w in clean_words:
                if w in COMMON_HETERONYMS and w not in pkg.phonetic_notes.lower():
                    print(
                        f"       [INFO] Heteronym '{w}' — verify surrounding context disambiguates pronunciation (or document in Phonetic Notes / ARPABET)."
                    )
                    infos += 1

            if clean_words and not is_quoted_spoken:
                last_word = re.sub(r"[^a-z\u00e0-\u024f]", "", clean_words[-1])
                if last_word:
                    norm_line = re.sub(r"[^a-z0-9]+", " ", lower_line).strip()
                    end_words_with_line.append((lineno, last_word, norm_line))

                    if last_word in WEAK_LINE_ENDINGS:
                        print(
                            f"       [WARN] Weak function word '{last_word}' stranded at line ending."
                        )
                        warnings += 1

                    if is_chorus and profile.sustained_chorus and last_word.endswith(HARSH_ENDINGS):
                        print(f"       [WARN] Harsh consonant-cluster Chorus ending: '{last_word}'")
                        warnings += 1

        # Accidental self-rhyme check within 4-line windows (ignoring intentional full-line hook repeats)
        for i in range(len(end_words_with_line)):
            l1, w1, norm1 = end_words_with_line[i]
            for j in range(i + 1, min(i + 4, len(end_words_with_line))):
                l2, w2, norm2 = end_words_with_line[j]
                if w1 == w2 and norm1 != norm2:
                    print(
                        f"  [WARN] Accidental self-rhyme in [{sec_name}]: '{w1}' ends both L{l1:02d} and L{l2:02d} (rewrite one ending or repeat the full refrain intentionally)."
                    )
                    warnings += 1
                    break

        end_word_set = {w for _, w, _ in end_words_with_line}
        for w1, w2 in CLICHE_RHYMES:
            if w1 in end_word_set and w2 in end_word_set:
                print(f"  [WARN] Cliché greeting-card rhyme pair in [{sec_name}]: {w1}/{w2}")
                warnings += 1

        if sec_kind in kind_syllables and sec_syllables:
            kind_syllables[sec_kind].extend(sec_syllables)
        if sec_name != "Header":
            total_sung_lines += len(sec_syllables)
            total_sung_syllables += sum(sec_syllables)

        sec_low = sec_name.lower()
        if sec_low.startswith("verse 1"):
            verse_counts["v1"] = sec_syllables
        elif sec_low.startswith("verse 2"):
            verse_counts["v2"] = sec_syllables

    if kind_syllables["verse"] and kind_syllables["pre"] and kind_syllables["chorus"]:
        avg_v = sum(kind_syllables["verse"]) / len(kind_syllables["verse"])
        avg_p = sum(kind_syllables["pre"]) / len(kind_syllables["pre"])
        avg_c = sum(kind_syllables["chorus"]) / len(kind_syllables["chorus"])
        if abs(avg_v - avg_p) < 0.6 and abs(avg_v - avg_c) < 0.6:
            print(
                f"\n[WARN] Flat section contrast: Verse ({avg_v:.1f} syl), Pre-Chorus ({avg_p:.1f} syl), and Chorus ({avg_c:.1f} syl) share nearly identical line lengths (AI generators risk repeating one monotonous cadence)."
            )
            warnings += 1

    if "v1" in verse_counts and "v2" in verse_counts:
        v1, v2 = verse_counts["v1"], verse_counts["v2"]
        if len(v1) != len(v2):
            print(
                f"\n[WARN] Verse 1 ({len(v1)} lines) vs Verse 2 ({len(v2)} lines) line-count asymmetry."
            )
            warnings += 1
        else:
            for idx, (c1, c2) in enumerate(zip(v1, v2), start=1):
                if abs(c1 - c2) > profile.max_verse_diff:
                    print(
                        f"\n[WARN] Verse 1 vs Verse 2 line {idx} symmetry mismatch: {c1} vs {c2} syllables (max diff ±{profile.max_verse_diff} for {profile.name})"
                    )
                    warnings += 1

    if engine == "flowmusic":
        if total_sung_lines > profile.max_total_lines:
            print(
                f"\n[WARN] Total sung lines ({total_sung_lines}) exceeds {profile.name} flowmusic pacing cap ({profile.max_total_lines} lines) — risk of double-time vocal cramming or 3:30 cutoff."
            )
            warnings += 1
        if total_sung_syllables > profile.max_total_syllables:
            print(
                f"\n[WARN] Total sung syllables ({total_sung_syllables}) exceeds {profile.name} flowmusic pacing cap ({profile.max_total_syllables} syl) — tighten verses/choruses for natural breath."
            )
            warnings += 1

    print(
        f"\nSummary: {errors} error(s), {warnings} warning(s), {infos} phonetic note(s) "
        f"[profile={profile.name}, engine={engine}, lines={total_sung_lines}, syllables={total_sung_syllables}]"
    )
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
