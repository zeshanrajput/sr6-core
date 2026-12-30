"""
TTS Audio Narration Generator Engine for SR6 Campaign Chapters.
Uses Kokoro TTS PyTorch GPU Engine with 'af_heart' voice, natural Shadowrun pronunciation rules,
markdown symbol filtering, link/embed stripping, dialogue cadence smoothing, Goldilocks token chunking,
anti-click raised-cosine micro-fades, float32 peak limiting, and 160kbps MP3 encoding.
"""

import os
import re
import sys
from typing import List, Tuple, Optional
import numpy as np

MARKDOWN_IMAGE_EMBED_RE = re.compile(r'!\[[^\]]*\]\([^)\n]*\)(?:\{[^}\n]*\})?')


def clean_markdown_for_tts(text: str) -> str:
    """Strips markdown links, image embeds, header tags, decorative symbols, U+FFFD artifacts, quotation marks, and formatting."""
    # 0. Normalize Unicode smart quotes, dashes, ellipses, and strip U+FFFD replacement characters
    text = text.replace('\ufffd', '')
    text = text.replace('“', '"').replace('”', '"')
    text = text.replace('‘', "'").replace('’', "'")
    text = text.replace('—', ', ').replace('–', ', ')
    text = text.replace('…', '...')
    
    # 1. Remove Markdown image embeds (including optional Pandoc/Quarto {...} attributes)
    text = MARKDOWN_IMAGE_EMBED_RE.sub('', text)
    
    # 2. Convert Markdown links [text](url) to just text
    text = re.sub(r'\[(.*?)\]\(.*?\)', r'\1', text)
    
    # 3. Strip standalone URLs and angle bracket URLs
    text = re.sub(r'<https?://[^>]+>', '', text)
    text = re.sub(r'https?://\S+', '', text)
    
    # 4. Remove / convert Quarto callouts and shortcodes
    text = re.sub(r':::\s*\{\s*\.callout-warning\s*\}', 'Warning. ', text, flags=re.IGNORECASE)
    text = re.sub(r':::\s*\{\s*\.callout-important\s*\}', 'Important. ', text, flags=re.IGNORECASE)
    text = re.sub(r':::\s*\{\s*\.callout-caution\s*\}', 'Caution. ', text, flags=re.IGNORECASE)
    text = re.sub(r':::\s*\{\s*\.callout-tip\s*\}', 'Tip. ', text, flags=re.IGNORECASE)
    text = re.sub(r':::\s*\{\s*\.callout-note\s*\}', 'Note. ', text, flags=re.IGNORECASE)
    text = re.sub(r':::\s*\{\s*\.callout-[a-zA-Z0-9_-]+\s*\}', '', text)
    text = re.sub(r'^\s*:::\s*$', '', text, flags=re.MULTILINE)
    text = re.sub(r'\{\{<.*?>\}\}', '', text)
    
    # 5. Remove HTML tags
    text = re.sub(r'<[^>]+>', '', text)
    
    # 6. Strip leading YAML frontmatter if present and normalize section breaks (---, ***, ___)
    raw_lines = text.splitlines()
    if raw_lines and raw_lines[0].strip() == "---":
        for fm_idx in range(1, min(len(raw_lines), 60)):
            if raw_lines[fm_idx].strip() == "---":
                raw_lines = raw_lines[fm_idx + 1:]
                break

    lines = []
    for line in raw_lines:
        stripped = line.strip()
        if re.match(r'^(?:---+|\*{3,}|_{3,}|={3,}|(?:\*\s+){2,}\*|(?:-\s+){2,}-)$', stripped):
            lines.append("<SCENE_PAUSE>")
            continue
        # Strip header markers (# Title -> Title)
        stripped = re.sub(r'^#{1,6}\s*', '', stripped)
        # Strip blockquotes (> Quote -> Quote)
        stripped = re.sub(r'^>\s*', '', stripped)
        # Strip list markers (- item, * item, 1. item -> item)
        stripped = re.sub(r'^[\*\-\+]\s+', '', stripped)
        stripped = re.sub(r'^\d+\.\s+', '', stripped)
        lines.append(stripped)
        
    text = "\n".join(lines)
    
    # 7. Convert italicized mindspeech / non-acoustic dialogue (*...*) to spoken double quotes for TTS cadence
    text = re.sub(r'(?<!\*)\*([A-Z0-9][^*]+?[.,?!])\*(?!\*)', r'"\1"', text)

    # 8. Strip inline code backticks, bold, italic, strikethrough markers (single-line safe; preserve <SCENE_PAUSE>)
    text = re.sub(r'```.*?```', '', text, flags=re.DOTALL)
    text = re.sub(r'`([^`\n]+)`', r'\1', text)
    text = re.sub(r'\*\*([^*\n]+)\*\*', r'\1', text)
    text = re.sub(r'\*([^*\n]+)\*', r'\1', text)
    text = "\n".join(
        line if line == "<SCENE_PAUSE>" else re.sub(r'_([^_\n]+)_', r'\1', re.sub(r'__([^_\n]+)__', r'\1', line))
        for line in text.splitlines()
    )
    text = re.sub(r'~~([^~\n]+)~~', r'\1', text)
    
    # 9. Clean up stray markdown symbols like orphan --- or *** in prose
    text = re.sub(r'\s*---+\s*', ' -- ', text)
    text = re.sub(r'\s*\*\*\*+\s*', ' ', text)
    
    return text


_PRONUNCIATION_CACHE = None


def get_pronunciation_dictionary() -> Tuple[dict, list]:
    """
    Loads pronunciation dictionary terms and regex patterns from external YAML files.
    Discovers:
      1. Base dictionary in sr6-core (reference/pronunciations.yaml or sr6core/pronunciations.yaml)
      2. Workspace dictionary in current directory (reference/pronunciations.yaml or pronunciations.yaml)
    Merges them (workspace rules override/extend defaults).
    """
    global _PRONUNCIATION_CACHE
    if _PRONUNCIATION_CACHE is not None:
        return _PRONUNCIATION_CACHE

    import yaml
    from pathlib import Path

    merged_terms = {}
    merged_patterns = []

    search_files = [
        Path(__file__).resolve().parent.parent / "reference" / "pronunciations.yaml",
        Path(__file__).resolve().parent / "pronunciations.yaml",
        Path.cwd() / "reference" / "pronunciations.yaml",
        Path.cwd() / "pronunciations.yaml",
    ]

    loaded_any = False
    for p in search_files:
        if p.exists() and p.is_file():
            try:
                with open(p, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f) or {}
                if "terms" in data and isinstance(data["terms"], dict):
                    merged_terms.update(data["terms"])
                    loaded_any = True
                if "patterns" in data and isinstance(data["patterns"], list):
                    merged_patterns.extend(data["patterns"])
                    loaded_any = True
            except Exception as e:
                print(f"[Warning] Failed to load pronunciation file '{p}': {e}")

    _PRONUNCIATION_CACHE = (merged_terms, merged_patterns)
    return _PRONUNCIATION_CACHE


_PHONEME_LINK_SPLIT_RE = re.compile(r'(\[[^\]]+\]\(/[^)]+/\))')


def _apply_outside_phoneme_links(text: str, transform) -> str:
    """Applies a regex transform only outside Kokoro [word](/IPA/) spans."""
    parts = _PHONEME_LINK_SPLIT_RE.split(text)
    for idx in range(0, len(parts), 2):
        if parts[idx]:
            parts[idx] = transform(parts[idx])
    return "".join(parts)


def clean_pronunciation(text: str) -> str:
    """Applies comprehensive pronunciation corrections for Shadowrun terms, currency, acronyms, honorifics, and contextual heteronyms using external YAML dictionary."""
    # 0. Standalone ~ as host name / home directory
    text = re.sub(r'(?<=[\s(\[\'"`])~(?=[\s)\]\'"`.,;!?]|$)', 'tilde', text)
    text = re.sub(r'^~(?=[\s)\]\'"`.,;!?]|$)', 'tilde', text)

    # Dialogue machine/spirit code formatting (e.g. AGENT_OF_ORDER / SANITIZE_INPUT -> AGENT OF ORDER. SANITIZE INPUT.)
    def _clean_spirit_code(m):
        raw = m.group(0)
        cleaned = raw.replace('_', ' ').replace(' / ', '. ').replace('/', '. ')
        return cleaned
    text = re.sub(r'\b[A-Z0-9_]{3,}(?:\s*/\s*[A-Z0-9_]{3,})+\b', _clean_spirit_code, text)

    # Load external dictionaries
    terms, patterns = get_pronunciation_dictionary()

    # Phase 1: Contextual pre-patterns (run before generic terms so heteronym overrides win cleanly)
    for pat in patterns:
        if pat.get("phase") == "pre" and pat.get("match") and pat.get("replace") is not None:
            m, r = pat["match"], pat["replace"]
            text = _apply_outside_phoneme_links(text, lambda s, _m=m, _r=r: re.sub(_m, _r, s, flags=re.IGNORECASE))

    # Phase 2: Exact term replacements (sorted by length descending so longer compound phrases match first)
    sorted_terms = sorted(terms.items(), key=lambda x: len(x[0]), reverse=True)
    for term, replacement in sorted_terms:
        escaped = re.escape(term)
        ipa_link = re.match(r'^\[([^\]]+)\]\(/([^/]+)/\)$', replacement)
        # Support possessives automatically if term is a clean alphanumeric word
        if re.match(r'^\w+$', term):
            pattern = rf'\b{escaped}(\'s)?\b'
            if ipa_link:
                disp, ipa = ipa_link.group(1), ipa_link.group(2)
                def _sub_ipa(match, _d=disp, _i=ipa):
                    if match.group(1):
                        suf = "ɪz" if _i.endswith(("s", "z", "ʃ", "ʒ", "ʧ", "ʤ")) else "z"
                        return f"[{_d}'s](/{_i}{suf}/)"
                    return f"[{_d}](/{_i}/)"
                text = _apply_outside_phoneme_links(text, lambda s, _p=pattern, _fn=_sub_ipa: re.sub(_p, _fn, s, flags=re.IGNORECASE))
            else:
                rep = rf'{replacement}\1'
                text = _apply_outside_phoneme_links(text, lambda s, _p=pattern, _r=rep: re.sub(_p, _r, s, flags=re.IGNORECASE))
        else:
            pattern = rf'(?<!\w){escaped}(?!\w)'
            text = _apply_outside_phoneme_links(text, lambda s, _p=pattern, _r=replacement: re.sub(_p, _r, s, flags=re.IGNORECASE))

    # Phase 3: Post-patterns (default legacy/suffix catch-alls)
    for pat in patterns:
        if pat.get("phase") == "pre":
            continue
        m = pat.get("match")
        r = pat.get("replace")
        if m and r is not None:
            text = _apply_outside_phoneme_links(text, lambda s, _m=m, _r=r: re.sub(_m, _r, s, flags=re.IGNORECASE))

    return text.replace('\\', '')


def normalize_dialogue_cadence(text: str) -> str:
    """Smooths out repeated dialogue words and broken staccato sentence openers."""
    lines = text.splitlines()
    cleaned = []
    for line in lines:
        # Normalize double dashes/em-dashes to a single clean space or dash
        l = re.sub(r'\s*--+\s*', ' ', line)
        cleaned.append(l)
    return "\n".join(cleaned)


def estimate_token_count(text: str) -> int:
    """Rough heuristic for token count based on whitespace and punctuation splitting."""
    return int(len(text.split()) * 1.3)


def split_into_narration_chunks(text: str, pacing: str = "balanced") -> List[Tuple[str, float]]:
    """
    Splits processed prose into natural sentence and paragraph units with calibrated pause pacing.
    
    Pacing Profiles:
      - 'tight':    0.10s sentence, 0.25s paragraph (rapid pacing)
      - 'balanced': 0.32s sentence, 0.55s paragraph (recommended half-way: natural breathing room)
      - 'spacious': 0.50s sentence, 1.00s paragraph (slower audiobook pace)
    """
    if pacing == "tight":
        s_pause, p_pause, scene_pause = 0.10, 0.25, 0.60
    elif pacing == "spacious":
        s_pause, p_pause, scene_pause = 0.50, 1.00, 1.50
    else:  # 'balanced' (default)
        s_pause, p_pause, scene_pause = 0.32, 0.55, 1.00

    paragraphs = [p.strip() for p in text.split('\n') if p.strip()]
    chunks: List[Tuple[str, float]] = []

    for p_idx, para in enumerate(paragraphs):
        if para == "<SCENE_PAUSE>":
            chunks.append(("", scene_pause))
            continue

        # Split paragraph into discrete sentences for precise inter-sentence pause control
        sentences = [s.strip() for s in re.split(r'(?<=[.!?…])\s+', para) if s.strip()]
        
        for s_idx, sentence in enumerate(sentences):
            is_last_in_para = (s_idx == len(sentences) - 1)
            is_last_in_doc = is_last_in_para and (p_idx == len(paragraphs) - 1)
            
            if is_last_in_doc:
                pause = 0.20
            elif is_last_in_para:
                pause = p_pause
            else:
                pause = s_pause

            chunks.append((sentence, pause))

    return chunks


def apply_micro_fade(pcm_samples, sample_rate: int, fade_ms: float = 7.0):
    """Applies a raised-cosine micro fade-in and fade-out to eliminate splice click/pop artifacts."""
    import numpy as np
    if len(pcm_samples) == 0:
        return pcm_samples

    fade_len = int(sample_rate * (fade_ms / 1000.0))
    if fade_len <= 0 or len(pcm_samples) < fade_len * 2:
        return pcm_samples

    fade_in_curve = 0.5 * (1.0 - np.cos(np.pi * np.arange(fade_len) / fade_len))
    fade_out_curve = 0.5 * (1.0 + np.cos(np.pi * np.arange(fade_len) / fade_len))

    pcm_float = pcm_samples.astype(np.float32)
    pcm_float[:fade_len] *= fade_in_curve
    pcm_float[-fade_len:] *= fade_out_curve
    return pcm_float


NON_NARRATIVE_FILES = {"dronomancy.md", "dronomancy.qmd", "rules_combat.qmd", "rules_matrix.qmd", "tasks.md", "identity_core.md"}


def is_narrative_chapter(file_path: str) -> bool:
    """Returns True if file_path is a narrative chapter (e.g. '01 The Weight of Zero.md' or '01_transaction.md'). Excludes rules/guides."""
    filename = os.path.basename(file_path).lower()
    if filename in NON_NARRATIVE_FILES:
        return False
    # Check if filename starts with chapter number digits (e.g., '01', '19', '22') followed by space, underscore, or hyphen
    return bool(re.match(r'^\d{2}[\s_-]+', filename))


def extract_chapter_metadata(file_path: str, char_id: Optional[str] = None) -> dict:
    """Extracts rich metadata for a chapter file (character, book title, track number, chapter title, arc)."""
    import yaml
    from pathlib import Path

    file_path = os.path.abspath(file_path)
    filename = os.path.basename(file_path)
    file_dir = os.path.dirname(file_path)

    # 1. Parse track number and default title from filename
    track_num = None
    m = re.match(r'^(\d{1,3})[\s_-]+(.*)$', os.path.splitext(filename)[0])
    if m:
        try:
            track_num = int(m.group(1))
        except ValueError:
            pass
        title = m.group(2).replace('_', ' ').strip()
    else:
        title = os.path.splitext(filename)[0].replace('_', ' ').strip()

    # 2. Parse title from markdown level 1 heading if available
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line_s = line.strip()
                if line_s.startswith("# ") and not line_s.startswith("##"):
                    title = line_s[2:].strip()
                    break
    except Exception:
        pass

    # Strip redundant leading track number from title if present
    title = re.sub(r'^\d{1,3}[\s_.:-]+', '', title).strip()

    # 3. Locate character dossier & Quarto config
    character_info = {}
    quarto_title = None
    current_dir = Path(file_dir)
    for p in [current_dir, current_dir.parent, current_dir.parent.parent]:
        # Check _quarto.yml
        q_yml = p / "_quarto.yml"
        if q_yml.exists() and not quarto_title:
            try:
                with open(q_yml, "r", encoding="utf-8") as f:
                    q_data = yaml.safe_load(f)
                    quarto_title = q_data.get("book", {}).get("title") or q_data.get("project", {}).get("title")
            except Exception:
                pass

        # Check *_master.yaml
        if not character_info:
            master_yamls = list(p.glob("*_master.yaml"))
            if master_yamls:
                try:
                    with open(master_yamls[0], "r", encoding="utf-8") as f:
                        c_data = yaml.safe_load(f)
                        c_id = master_yamls[0].name.replace("_master.yaml", "")
                        character_info = {
                            "id": c_id,
                            "handle": c_data.get("identity", {}).get("handle", c_id.title()),
                            "real_name": c_data.get("identity", {}).get("real_name", "N/A"),
                            "metatype": c_data.get("identity", {}).get("metatype", "Unknown"),
                            "role": c_data.get("identity", {}).get("role", "Shadowrunner")
                        }
                except Exception:
                    pass

    # Fallback to CharacterManager if char_id is provided or character_info is missing
    if char_id or not character_info.get("id"):
        from sr6core.character.manager import CharacterManager
        cm = CharacterManager()
        if char_id:
            c = cm.get_character(char_id)
            if c:
                c_data = c.get("data", {})
                character_info = {
                    "id": char_id,
                    "handle": c_data.get("identity", {}).get("handle", char_id.title()),
                    "real_name": c_data.get("identity", {}).get("real_name", "N/A"),
                    "metatype": c_data.get("identity", {}).get("metatype", "Unknown"),
                    "role": c_data.get("identity", {}).get("role", "Shadowrunner")
                }
        else:
            repo_name = Path(file_dir).parent.name.lower()
            for known_id in ["velvet", "reiko", "venn", "yuriko", "union"]:
                if known_id in repo_name or known_id in Path(file_dir).name.lower():
                    c = cm.get_character(known_id)
                    if not c:
                        alias_map = {"yuriko": "reiko", "union": "venn"}
                        if known_id in alias_map:
                            c = cm.get_character(alias_map[known_id])
                    if c:
                        c_data = c.get("data", {})
                        character_info = {
                            "id": known_id,
                            "handle": c_data.get("identity", {}).get("handle", known_id.title()),
                            "real_name": c_data.get("identity", {}).get("real_name", "N/A"),
                            "metatype": c_data.get("identity", {}).get("metatype", "Unknown"),
                            "role": c_data.get("identity", {}).get("role", "Shadowrunner")
                        }
                    break

    cid = character_info.get("id", "shadowrun")
    handle = character_info.get("handle", cid.title())
    real_name = character_info.get("real_name", "")
    artist = f"{handle} ({real_name})" if real_name and real_name != "N/A" else handle
    album = quarto_title or f"Shadowrun 6e: {handle}"

    return {
        "title": title,
        "track_num": track_num,
        "character_id": cid,
        "handle": handle,
        "real_name": real_name,
        "metatype": character_info.get("metatype", "Unknown"),
        "role": character_info.get("role", "Shadowrunner"),
        "artist": artist,
        "album": album,
        "genre": "Audiobook",
        "date": "2026",
        "comment": f"Shadowrun 6e Campaign Audio Narration // Character: {cid}"
    }


def apply_id3_metadata(mp3_path: str, meta: dict) -> bool:
    """Applies standard ID3v2.3 tags and custom TXXX frames to an MP3 file using Mutagen."""
    try:
        from mutagen.id3 import ID3, ID3NoHeaderError, TIT2, TPE1, TPE2, TALB, TRCK, TCON, TDRC, COMM, TXXX
    except ImportError:
        print("[Warning] mutagen not installed. Skipping ID3 metadata tagging.")
        return False

    try:
        try:
            audio = ID3(mp3_path)
        except ID3NoHeaderError:
            audio = ID3()

        # Standard ID3 tags
        if meta.get("title"):
            track_prefix = f"{meta['track_num']:02d} " if meta.get("track_num") else ""
            audio.add(TIT2(encoding=3, text=f"{track_prefix}{meta['title']}"))
        if meta.get("artist"):
            audio.add(TPE1(encoding=3, text=meta["artist"]))
        if meta.get("handle"):
            audio.add(TPE2(encoding=3, text=meta["handle"]))
        if meta.get("album"):
            audio.add(TALB(encoding=3, text=meta["album"]))
        if meta.get("track_num"):
            audio.add(TRCK(encoding=3, text=str(meta["track_num"])))
        if meta.get("genre"):
            audio.add(TCON(encoding=3, text=meta["genre"]))
        if meta.get("date"):
            audio.add(TDRC(encoding=3, text=str(meta["date"])))
        if meta.get("comment"):
            audio.add(COMM(encoding=3, lang="eng", desc="Description", text=meta["comment"]))

        # Custom Shadowrun TXXX tags for programmatic filtering and selection
        audio.add(TXXX(encoding=3, desc="CHARACTER", text=meta.get("character_id", "")))
        audio.add(TXXX(encoding=3, desc="CHARACTER_HANDLE", text=meta.get("handle", "")))
        audio.add(TXXX(encoding=3, desc="REAL_NAME", text=meta.get("real_name", "")))
        audio.add(TXXX(encoding=3, desc="METATYPE", text=meta.get("metatype", "")))
        audio.add(TXXX(encoding=3, desc="ROLE", text=meta.get("role", "")))
        audio.add(TXXX(encoding=3, desc="CAMPAIGN", text="Shadowrun 6e"))

        audio.save(mp3_path, v2_version=3)
        return True
    except Exception as e:
        print(f"[Warning] Failed applying ID3 tags to {mp3_path}: {e}")
        return False


def read_narration_metadata(mp3_path: str) -> Optional[dict]:
    """Reads ID3 and TXXX metadata from an MP3 file."""
    try:
        from mutagen.id3 import ID3
    except ImportError:
        return None
    try:
        tags = ID3(mp3_path)
        txxx = {}
        for tag in tags.getall("TXXX"):
            txxx[tag.desc] = tag.text[0] if tag.text else ""

        return {
            "path": mp3_path,
            "filename": os.path.basename(mp3_path),
            "title": str(tags.get("TIT2", "")),
            "artist": str(tags.get("TPE1", "")),
            "album": str(tags.get("TALB", "")),
            "track": str(tags.get("TRCK", "")),
            "genre": str(tags.get("TCON", "")),
            "character_id": txxx.get("CHARACTER", ""),
            "handle": txxx.get("CHARACTER_HANDLE", ""),
            "real_name": txxx.get("REAL_NAME", ""),
            "metatype": txxx.get("METATYPE", ""),
            "role": txxx.get("ROLE", ""),
        }
    except Exception:
        return None


def retag_narratives(target_path: str = ".", char_id: Optional[str] = None) -> List[dict]:
    """Scans and updates ID3 tags on existing MP3 narration files without re-synthesizing audio."""
    import glob
    results = []
    abs_target = os.path.abspath(target_path)

    if os.path.isfile(abs_target):
        if abs_target.endswith(".mp3"):
            # Find matching markdown file in same folder or parent
            base = os.path.splitext(os.path.basename(abs_target))[0]
            md_cand = os.path.join(os.path.dirname(os.path.dirname(abs_target)), base + ".md")
            if not os.path.exists(md_cand):
                md_cand = os.path.join(os.path.dirname(abs_target), base + ".md")
            meta = extract_chapter_metadata(md_cand if os.path.exists(md_cand) else abs_target, char_id=char_id)
            if apply_id3_metadata(abs_target, meta):
                results.append(meta)
        elif abs_target.endswith(".md") or abs_target.endswith(".qmd"):
            meta = extract_chapter_metadata(abs_target, char_id=char_id)
            base = os.path.splitext(os.path.basename(abs_target))[0]
            mp3_cand = os.path.join(os.path.dirname(abs_target), "audio", base + ".mp3")
            if os.path.exists(mp3_cand) and apply_id3_metadata(mp3_cand, meta):
                results.append(meta)
    else:
        # Target is directory
        # 1. Match markdown chapters in target_path or target_path/chapters
        search_dirs = [abs_target, os.path.join(abs_target, "narrative"), os.path.join(abs_target, "chapters")]
        for s_dir in search_dirs:
            if not os.path.exists(s_dir):
                continue
            for md_file in glob.glob(os.path.join(s_dir, "*.md")) + glob.glob(os.path.join(s_dir, "*.qmd")):
                if not is_narrative_chapter(md_file):
                    continue
                meta = extract_chapter_metadata(md_file, char_id=char_id)
                base = os.path.splitext(os.path.basename(md_file))[0]
                mp3_cand = os.path.join(os.path.dirname(md_file), "audio", base + ".mp3")
                if os.path.exists(mp3_cand):
                    if apply_id3_metadata(mp3_cand, meta):
                        meta["mp3_path"] = mp3_cand
                        results.append(meta)

    return results


def list_narratives(target_path: str = ".", char_id: Optional[str] = None) -> List[dict]:
    """Lists narrative MP3 files, their metadata tags, and filters by character ID if specified."""
    import glob
    from pathlib import Path
    narratives = []
    abs_target = os.path.abspath(target_path)

    # Search for audio folders
    mp3_candidates = []
    if os.path.isfile(abs_target) and abs_target.endswith(".mp3"):
        mp3_candidates = [abs_target]
    else:
        for root, dirs, files in os.walk(abs_target):
            dirs[:] = [d for d in dirs if d not in ("_book", ".quarto", "scratch", ".venv", "_site")]
            for file in files:
                if file.endswith(".mp3") and "audio" in root.lower():
                    mp3_candidates.append(os.path.join(root, file))

    for mp3 in sorted(mp3_candidates):
        meta = read_narration_metadata(mp3)
        if meta:
            if char_id and meta.get("character_id", "").lower() != char_id.lower():
                continue
            narratives.append(meta)

    return narratives


def generate_narration(file_path: str, output_mp3: Optional[str] = None, pacing: str = "balanced", voice: str = "af_heart", char_id: Optional[str] = None, pipeline: Optional[object] = None) -> Tuple[Optional[str], Optional[str]]:
    """Synthesizes TTS narration audio from Markdown chapter file using Kokoro TTS GPU Engine (af_heart voice) into high-fidelity 160kbps MP3 format and embeds rich ID3 character metadata tags."""
    if not os.path.exists(file_path):
        return None, f"Chapter file '{file_path}' not found."

    if not is_narrative_chapter(file_path):
        return None, f"Skipping non-narrative file '{os.path.basename(file_path)}' (narration only applies to numbered narrative chapters)."

    try:
        from kokoro import KPipeline
        import torch
        import lameenc
    except ImportError:
        return None, "Kokoro narration dependencies (kokoro, torch, lameenc) not installed in current environment."

    device = "cuda" if torch.cuda.is_available() else "cpu"
    device_name = torch.cuda.get_device_name(0) if device == "cuda" else "CPU"

    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()

    if not output_mp3:
        output_dir = os.path.join(os.path.dirname(file_path), "audio")
        os.makedirs(output_dir, exist_ok=True)
        # Sniff explicit audio tag in markdown header (e.g. <audio controls src="audio/12_Iron.mp3" ...>)
        m = re.search(r'<audio[^>]+src=(["\'])(?:.*?/)?(.*?\.mp3)\1', content, flags=re.IGNORECASE)
        if m:
            base_name = m.group(2)
        else:
            base_name = os.path.splitext(os.path.basename(file_path))[0] + ".mp3"
        output_mp3 = os.path.join(output_dir, base_name)

    # Preprocessing pipeline
    clean_text = clean_markdown_for_tts(content)
    clean_text = clean_pronunciation(clean_text)
    clean_text = normalize_dialogue_cadence(clean_text)

    if not clean_text.strip():
        return None, "No speakable text found in file."

    if pacing == "tight":
        p_pause, scene_pause = 0.25, 0.60
    elif pacing == "spacious":
        p_pause, scene_pause = 0.65, 1.20
    else:  # 'balanced' (default)
        p_pause, scene_pause = 0.40, 0.85

    if pipeline is None:
        print(f"[*] Kokoro TTS Inference Device: {device.upper()} ({device_name}) [Voice: {voice}, Pacing: {pacing.upper()}]")
        print(f"[*] Initializing Kokoro PyTorch pipeline (voice: '{voice}')...")
        pipeline = KPipeline(lang_code='a', device=device)

    sample_rate = 24000
    pcm_float_segments = []

    # Split on <SCENE_PAUSE> BEFORE invoking Kokoro so Kokoro never phonemizes or speaks the placeholder
    scene_blocks = [blk.strip() for blk in re.split(r'(?:\s*<SCENE_PAUSE>\s*)+', clean_text) if blk.strip()]

    try:
        for blk_idx, block_text in enumerate(scene_blocks):
            if blk_idx > 0:
                pcm_float_segments.append(np.zeros(int(sample_rate * scene_pause), dtype=np.float32))

            last_text_index = None
            generator = pipeline(block_text, voice=voice, speed=1.0)
            for res in generator:
                audio_tensor = getattr(res, "audio", None)
                if audio_tensor is None and isinstance(res, (list, tuple)) and len(res) >= 3:
                    audio_tensor = res[2]

                if audio_tensor is not None and len(audio_tensor) > 0:
                    if hasattr(audio_tensor, "numpy"):
                        samples_float32 = audio_tensor.detach().cpu().numpy().astype(np.float32)
                    else:
                        samples_float32 = np.array(audio_tensor, dtype=np.float32)

                    faded_samples = apply_micro_fade(samples_float32, sample_rate, fade_ms=4.0)

                    # Add natural paragraph pause when transitioning between distinct paragraphs
                    curr_idx = getattr(res, "text_index", None)
                    if last_text_index is not None and curr_idx is not None and curr_idx != last_text_index:
                        pcm_float_segments.append(np.zeros(int(sample_rate * p_pause), dtype=np.float32))

                    pcm_float_segments.append(faded_samples)
                    last_text_index = curr_idx
    except Exception as e:
        print(f"[Warning] Error during Kokoro synthesis: {e}")

    if not pcm_float_segments:
        return None, "Failed to generate audio samples."

    full_pcm_float = np.concatenate(pcm_float_segments)

    # Peak normalization & limiting (-1.0 dBFS)
    peak_val = np.max(np.abs(full_pcm_float))
    if peak_val > 0.0:
        target_peak = 0.89  # -1.01 dBFS
        full_pcm_float = full_pcm_float * (target_peak / peak_val)

    # Convert to int16 PCM
    full_pcm_int16 = (full_pcm_float * 32767.0).astype(np.int16)

    # Encode PCM to high-fidelity 160 kbps MP3 using lameenc
    encoder = lameenc.Encoder()
    encoder.set_bit_rate(160)
    encoder.set_in_sample_rate(sample_rate)
    encoder.set_channels(1)
    encoder.set_quality(2)

    pcm_bytes = full_pcm_int16.tobytes()
    mp3_bytes = encoder.encode(pcm_bytes) + encoder.flush()

    with open(output_mp3, "wb") as f:
        f.write(mp3_bytes)

    # Apply rich ID3 metadata tags
    meta = extract_chapter_metadata(file_path, char_id=char_id)
    apply_id3_metadata(output_mp3, meta)

    duration_sec = len(full_pcm_int16) / sample_rate
    print(f"[OK] Generated audio narration: {output_mp3} ({duration_sec:.1f} sec, {len(mp3_bytes)} bytes, 160kbps, tagged: {meta['handle']})")
    return output_mp3, None


def batch_generate_narrations(target_path: str = ".", pacing: str = "balanced", voice: str = "af_heart", char_id: Optional[str] = None) -> List[Tuple[str, Optional[str]]]:
    """Batch synthesizes TTS narration audio for all numbered narrative chapters in target directory, reusing the Kokoro pipeline."""
    import glob
    abs_target = os.path.abspath(target_path)
    search_dirs = [abs_target, os.path.join(abs_target, "narrative"), os.path.join(abs_target, "chapters")]
    chapter_files = []
    seen = set()
    for s_dir in search_dirs:
        if not os.path.exists(s_dir):
            continue
        for ext in ["*.md", "*.qmd"]:
            for f in sorted(glob.glob(os.path.join(s_dir, ext))):
                if is_narrative_chapter(f) and f not in seen:
                    chapter_files.append(f)
                    seen.add(f)

    # Sort chapter files numerically by leading track number
    def _sort_key(p):
        fname = os.path.basename(p)
        m = re.match(r'^(\d+)', fname)
        return int(m.group(1)) if m else 999
    chapter_files.sort(key=_sort_key)

    if not chapter_files:
        print(f"[Notice] No narrative chapters found to synthesize in '{target_path}'.")
        return []

    try:
        from kokoro import KPipeline
        import torch
    except ImportError:
        print("[Error] Kokoro narration dependencies not installed.")
        return []

    device = "cuda" if torch.cuda.is_available() else "cpu"
    device_name = torch.cuda.get_device_name(0) if device == "cuda" else "CPU"
    print(f"[*] Kokoro TTS Batch Pipeline: Initializing on {device.upper()} ({device_name}) [Voice: {voice}, Pacing: {pacing.upper()}] for {len(chapter_files)} chapters...")
    pipeline = KPipeline(lang_code='a', device=device)

    results = []
    for idx, chap in enumerate(chapter_files, 1):
        print(f"\n[{idx}/{len(chapter_files)}] Synthesizing '{os.path.basename(chap)}'...")
        out_mp3, err = generate_narration(chap, pacing=pacing, voice=voice, char_id=char_id, pipeline=pipeline)
        results.append((out_mp3 or chap, err))

    return results




