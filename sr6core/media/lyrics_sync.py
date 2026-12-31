"""
Subcommand: `sr6 media lyrics-sync`

Aligns canonical song lyrics (with Ash / E / AshE speaker tags) against master
audio using local `faster-whisper` word timestamps + global monotonic DP
alignment (with normalized-position tie-breaking for repeated choruses).

Emits:
- WebVTT (`.vtt`) with `<v Ash>` / `<v E>` / `<v AshE>` voice tags (and optional inline word timestamps)
- SubRip (`.srt`) clean plain text for YouTube CC upload
- Optional Advanced SubStation Alpha (`.ass`) styled karaoke file with `\\kf` fill sweeps
- Optional editable cue JSON (`.lyrics.json`) for zero-cost re-exports via `--from-json`
"""

from __future__ import annotations

import difflib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sr6core.media.gpu_lock import GPUResourceLock
from sr6core.media.models import LyricCue, TimedWord
from sr6core.media.song_prep import parse_song_package
from sr6core.media.triage import probe_duration

_BRACKET_LINE_RE = re.compile(r"^\s*\[([^\]]+)\]\s*$")
_TOKEN_RE = re.compile(r"[^\w']+", re.UNICODE)
_INSTRUMENTAL_KEYWORDS = (
    "intro",
    "outro",
    "dance break",
    "instrumental",
    "guitar solo",
    "synth solo",
    "keytar",
    "turnaround",
    "beat switch",
    "sudden ",
    "sparkling ",
    "fender rhodes",
    "bright crisp",
    "silence stop",
    "snare fill",
    "fade out",
    "ad-lib",
)
_SECTION_KEYWORDS = (
    "verse",
    "pre-chorus",
    "pre chorus",
    "chorus",
    "bridge",
    "hook",
    "refrain",
    "outro",
    "intro",
    "tag",
    "coda",
)

# ASS colors are &HAABBGGRR (alpha 00 = opaque)
_ASS_SPEAKER_STYLES = {
    # Ash: pastel-indigo #d8b4fe -> BGR FEB4D8
    "Ash": ("&H00FEB4D8", "&H00A855F7", "&H0020102E"),
    # E: solar-gold #fcd34d -> BGR 4DD3FC
    "E": ("&H004DD3FC", "&H000B9EF5", "&H00241A08"),
    # AshE: bright white #f8fafc with indigo highlight fill
    "AshE": ("&H00FCFAF8", "&H00FEB4D8", "&H00181224"),
}


def _detect_speaker_from_header(header: str, current_speaker: str) -> str:
    low = header.lower()
    if any(k in low for k in ("dual", "harmony", "duet", "both", "unison", "ensemble")):
        return "AshE"
    has_a = bool(re.search(r"\b(vocal\s*a|aisling|ash)\b", low))
    has_b = bool(re.search(r"\b(vocal\s*b|étaín|etain)\b", low))
    if has_a and has_b:
        return "AshE"
    if has_a:
        return "Ash"
    if has_b:
        return "E"
    # Bare chorus / pre-chorus headers default to duet unless explicitly solo above
    if re.search(r"\b(pre[-\s]?chorus|final chorus|chorus)\b", low):
        return "AshE"
    return current_speaker


def _is_section_name(header: str) -> Optional[str]:
    low = header.lower().strip()
    for kw in _SECTION_KEYWORDS:
        if low.startswith(kw):
            # Take portion before '-' or '—' for a clean short section label
            short = re.split(r"\s[-—–]\s|,", header, maxsplit=1)[0].strip()
            return short
    return None


def _is_instrumental_bracket(header: str) -> bool:
    low = header.lower().strip()
    return any(k in low for k in _INSTRUMENTAL_KEYWORDS)


def extract_lyrics_text(lyrics_path: Path) -> str:
    """Read raw lyrics body from a Song Package markdown file or plain lyric file."""
    raw = lyrics_path.read_text(encoding="utf-8")
    if re.search(r"^#\s*Song Package:", raw, re.MULTILINE) and re.search(
        r"^##\s*Lyrics\b", raw, re.MULTILINE
    ):
        spec = parse_song_package(lyrics_path)
        return spec.lyrics
    return raw


def parse_lyrics_with_speakers(lyrics_path: Path) -> List[LyricCue]:
    """Parse canonical lyrics into ordered `LyricCue` items with Ash / E / AshE speakers."""
    body = extract_lyrics_text(lyrics_path)
    cues: List[LyricCue] = []
    speaker = "AshE"
    section = ""
    in_code_fence = False

    for raw_line in body.splitlines():
        line = raw_line.strip()
        if line.startswith("```"):
            in_code_fence = not in_code_fence
            continue
        if not line:
            continue

        # Handle standalone markdown heading lines after ## Lyrics (stop if a new ## section starts)
        if re.match(r"^#{1,2}\s+", line):
            if cues:
                break
            continue

        m = _BRACKET_LINE_RE.match(line)
        if m:
            header = m.group(1).strip()
            sec = _is_section_name(header)
            if sec is not None:
                section = sec
            if not _is_instrumental_bracket(header):
                speaker = _detect_speaker_from_header(header, speaker)
            continue

        # Skip inline markdown formatting-only lines (e.g. horizontal rules)
        if re.fullmatch(r"[-*_]{3,}", line):
            continue

        cues.append(
            LyricCue(
                index=len(cues) + 1,
                text=line,
                speaker=speaker,
                section=section,
            )
        )

    return cues


def _normalize_word(word: str) -> str:
    """Normalize a word token for phonetic-friendly alignment matching."""
    cleaned = word.lower().replace("’", "'").replace("‘", "'")
    cleaned = cleaned.replace("-", "")
    cleaned = _TOKEN_RE.sub("", cleaned)
    return cleaned.strip("'")


def _split_display_words(line: str) -> List[str]:
    """Split a lyric line into whitespace-delimited display tokens preserving punctuation."""
    return [tok for tok in line.split() if tok.strip()]


def transcribe_words_whisper(
    audio_path: Path,
    model_size: str = "small",
    initial_prompt: str = "",
) -> List[TimedWord]:
    """Transcribe word-level timestamps using `faster-whisper` under `GPUResourceLock`.

    `vad_filter=False` is intentionally used so sung vocals over dense
    instrumentation are not dropped by Silero speech VAD.
    """
    from faster_whisper import WhisperModel

    def _run_model(device: str, compute_type: str) -> List[TimedWord]:
        model = WhisperModel(model_size, device=device, compute_type=compute_type)
        kwargs: Dict[str, Any] = {
            "word_timestamps": True,
            "vad_filter": False,
            "condition_on_previous_text": False,
        }
        if initial_prompt.strip():
            kwargs["initial_prompt"] = initial_prompt.strip()[:800]
        segments, _ = model.transcribe(str(audio_path), **kwargs)
        words: List[TimedWord] = []
        for seg in segments:
            seg_words = getattr(seg, "words", None) or []
            for w in seg_words:
                txt = (getattr(w, "word", "") or "").strip()
                if not txt:
                    continue
                ws = float(getattr(w, "start", seg.start))
                we = float(getattr(w, "end", max(ws + 0.05, seg.end)))
                if we < ws:
                    we = ws + 0.05
                words.append(TimedWord(text=txt, start_s=ws, end_s=we))
        return words

    with GPUResourceLock():
        try:
            return _run_model("cuda", "float16")
        except Exception:
            return _run_model("cpu", "int8")


def _word_similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def _monotonic_dp_align(
    canon_norms: List[str],
    whisper_norms: List[str],
    sim_threshold: float = 0.50,
    gap_penalty: float = -0.35,
) -> Dict[int, int]:
    """Global Needleman-Wunsch monotonic alignment mapping canonical idx -> whisper idx.

    Adds a mild normalized-position tie-breaker (`|i/N - j/M|`) so repeated
    choruses stay anchored to their corresponding occurrence in the song.
    """
    n = len(canon_norms)
    m = len(whisper_norms)
    if n == 0 or m == 0:
        return {}

    neg_inf = -1e9
    dp: List[List[float]] = [[neg_inf] * (m + 1) for _ in range(n + 1)]
    bt: List[List[int]] = [[0] * (m + 1) for _ in range(n + 1)]  # 1=diag, 2=up(skip canon), 3=left(skip whisp)

    dp[0][0] = 0.0
    for i in range(1, n + 1):
        dp[i][0] = dp[i - 1][0] + gap_penalty * 0.5
        bt[i][0] = 2
    for j in range(1, m + 1):
        dp[0][j] = dp[0][j - 1] + gap_penalty * 0.15
        bt[0][j] = 3

    for i in range(1, n + 1):
        ci = canon_norms[i - 1]
        pos_i = (i - 0.5) / n
        row_dp = dp[i]
        prev_dp = dp[i - 1]
        row_bt = bt[i]
        for j in range(1, m + 1):
            # Up: skip canonical word
            best = prev_dp[j] + gap_penalty * 0.5
            move = 2

            # Left: skip Whisper word (cheaper because Whisper may emit ad-libs/duplicates)
            cand_left = row_dp[j - 1] + gap_penalty * 0.15
            if cand_left > best:
                best = cand_left
                move = 3

            # Diag: match canonical word to Whisper word
            sim = _word_similarity(ci, whisper_norms[j - 1])
            if sim >= sim_threshold:
                pos_j = (j - 0.5) / m
                pos_penalty = 0.65 * abs(pos_i - pos_j)
                match_score = (sim * 2.0) - 0.55 - pos_penalty
                cand_diag = prev_dp[j - 1] + match_score
                if cand_diag > best:
                    best = cand_diag
                    move = 1

            row_dp[j] = best
            row_bt[j] = move

    # Backtrack
    mapping: Dict[int, int] = {}
    i, j = n, m
    while i > 0 or j > 0:
        move = bt[i][j]
        if move == 1 and i > 0 and j > 0:
            mapping[i - 1] = j - 1
            i -= 1
            j -= 1
        elif move == 2 and i > 0:
            i -= 1
        elif j > 0:
            j -= 1
        else:
            break
    return mapping


def _char_weight(word: str) -> float:
    return float(max(1, len(_normalize_word(word)) or len(word)))


def _interpolate_words(
    display_words: List[str],
    anchors: Dict[int, Tuple[float, float]],
    cue_start: float,
    cue_end: float,
) -> List[TimedWord]:
    """Produce monotonic per-word timings across `display_words` within `[cue_start, cue_end]`."""
    k = len(display_words)
    if k == 0:
        return []

    starts: List[Optional[float]] = [None] * k
    ends: List[Optional[float]] = [None] * k
    for idx, (ws, we) in anchors.items():
        starts[idx] = max(cue_start, min(ws, cue_end))
        ends[idx] = max(starts[idx], min(we, cue_end))

    # Find contiguous runs of unanchored words and interpolate by character weight
    i = 0
    while i < k:
        if starts[i] is not None:
            i += 1
            continue
        j = i
        while j < k and starts[j] is None:
            j += 1
        left_t = ends[i - 1] if i > 0 and ends[i - 1] is not None else cue_start
        right_t = starts[j] if j < k and starts[j] is not None else cue_end
        if right_t < left_t:
            right_t = left_t
        weights = [_char_weight(display_words[idx]) for idx in range(i, j)]
        total_w = sum(weights) or 1.0
        cur = left_t
        for offset, w in enumerate(weights):
            frac = w / total_w
            nxt = cur + (right_t - left_t) * frac
            starts[i + offset] = cur
            ends[i + offset] = nxt
            cur = nxt
        i = j

    # Ensure strictly monotonic non-overlapping boundaries
    result: List[TimedWord] = []
    prev_end = cue_start
    for idx, text in enumerate(display_words):
        ws = max(prev_end, float(starts[idx] if starts[idx] is not None else prev_end))
        we = float(ends[idx] if ends[idx] is not None else ws + 0.05)
        if we <= ws:
            we = min(cue_end, ws + 0.05)
        if we < ws:
            we = ws
        ws = max(cue_start, min(ws, cue_end))
        we = max(ws, min(we, cue_end))
        result.append(TimedWord(text=text, start_s=round(ws, 3), end_s=round(we, 3)))
        prev_end = we

    # Stretch final word to cue_end if close, keeping words neatly filling the cue
    if result and result[-1].end_s < cue_end and (cue_end - result[-1].end_s) < 0.05:
        result[-1].end_s = round(cue_end, 3)
    return result


def align_lyrics_to_words(
    cues: List[LyricCue],
    whisper_words: List[TimedWord],
    max_duration: float,
    max_cue_dur: float = 6.0,
) -> List[LyricCue]:
    """Align canonical `LyricCue`s to Whisper word timestamps within `[0.0, max_duration]`."""
    if not cues:
        return []
    safe_max = max(0.5, float(max_duration))

    # Flatten canonical tokens with back-references to (cue_idx, word_idx_in_cue)
    cue_display_words: List[List[str]] = [_split_display_words(c.text) for c in cues]
    canon_norms: List[str] = []
    canon_refs: List[Tuple[int, int]] = []
    for ci, dwords in enumerate(cue_display_words):
        for wi, dw in enumerate(dwords):
            norm = _normalize_word(dw)
            if norm:
                canon_norms.append(norm)
                canon_refs.append((ci, wi))

    # Filter Whisper tokens to valid normalized words inside [0, safe_max]
    valid_whisper: List[TimedWord] = []
    whisper_norms: List[str] = []
    for w in whisper_words:
        norm = _normalize_word(w.text)
        if not norm:
            continue
        if w.start_s > safe_max:
            continue
        ws = max(0.0, min(w.start_s, safe_max))
        we = max(ws + 0.02, min(w.end_s, safe_max))
        valid_whisper.append(TimedWord(text=w.text, start_s=ws, end_s=we))
        whisper_norms.append(norm)

    alignment = _monotonic_dp_align(canon_norms, whisper_norms)

    # Collect per-cue anchored word timings
    cue_anchors: List[Dict[int, Tuple[float, float]]] = [{} for _ in cues]
    for c_flat_idx, w_idx in alignment.items():
        ci, wi = canon_refs[c_flat_idx]
        ww = valid_whisper[w_idx]
        cue_anchors[ci][wi] = (ww.start_s, ww.end_s)

    # First pass: derive raw [start, end] for anchored cues (extrapolating unanchored lead/tail)
    raw_starts: List[Optional[float]] = [None] * len(cues)
    raw_ends: List[Optional[float]] = [None] * len(cues)
    char_per_sec_rate = 0.065

    for ci, anchors in enumerate(cue_anchors):
        if not anchors:
            continue
        dwords = cue_display_words[ci]
        first_wi = min(anchors)
        last_wi = max(anchors)
        first_t = anchors[first_wi][0]
        last_t = anchors[last_wi][1]
        lead_chars = sum(len(_normalize_word(w)) for w in dwords[:first_wi])
        tail_chars = sum(len(_normalize_word(w)) for w in dwords[last_wi + 1 :])
        cs = max(0.0, first_t - lead_chars * char_per_sec_rate)
        ce = min(safe_max, last_t + tail_chars * char_per_sec_rate)
        if ce - cs > max_cue_dur:
            ce = min(safe_max, cs + max_cue_dur)
        if ce <= cs:
            ce = min(safe_max, cs + 0.8)
        raw_starts[ci] = cs
        raw_ends[ci] = ce

    # Second pass: resolve unanchored cues proportionally by character count in surrounding gaps
    anchored_indices = [i for i, s in enumerate(raw_starts) if s is not None]
    if not anchored_indices:
        # Pure fallback if Whisper returned zero matching words: distribute evenly across track
        weights = [float(max(1, len(c.text))) for c in cues]
        total_w = sum(weights) or 1.0
        cur = 0.0
        for ci, w in enumerate(weights):
            dur = min(max_cue_dur, max(0.8, safe_max * (w / total_w)))
            cs = min(cur, max(0.0, safe_max - 0.25))
            ce = min(safe_max, cs + dur)
            raw_starts[ci] = cs
            raw_ends[ci] = ce
            cur = ce
    else:
        i = 0
        while i < len(cues):
            if raw_starts[i] is not None:
                i += 1
                continue
            j = i
            while j < len(cues) and raw_starts[j] is None:
                j += 1
            left_bound = float(raw_ends[i - 1]) if i > 0 and raw_ends[i - 1] is not None else 0.0
            right_bound = float(raw_starts[j]) if j < len(cues) and raw_starts[j] is not None else safe_max
            if right_bound <= left_bound:
                right_bound = min(safe_max, left_bound + 0.5 * (j - i))
            weights = [float(max(1, len(cues[k].text))) for k in range(i, j)]
            total_w = sum(weights) or 1.0
            span = max(0.25 * (j - i), right_bound - left_bound)
            cur = left_bound
            for offset, w in enumerate(weights):
                slot = span * (w / total_w)
                dur = min(max_cue_dur, slot)
                cs = cur
                ce = min(right_bound if j < len(cues) else safe_max, cs + max(0.35, dur))
                raw_starts[i + offset] = cs
                raw_ends[i + offset] = ce
                cur += slot
            i = j

    # Third pass: enforce strict monotonicity & clamp within [0.0, safe_max]
    out_cues: List[LyricCue] = []
    prev_end = 0.0
    for ci, orig in enumerate(cues):
        cs = max(0.0, min(float(raw_starts[ci] or 0.0), safe_max - 0.1))
        ce = max(cs + 0.1, min(float(raw_ends[ci] or (cs + 1.0)), safe_max))
        if cs < prev_end:
            cs = prev_end
        # Guarantee strictly valid ordering even near end of audio
        if cs > safe_max - 0.05:
            cs = max(0.0, safe_max - 0.05)
        if ce <= cs:
            ce = min(safe_max, cs + 0.05)
        if ce - cs > max_cue_dur:
            ce = min(safe_max, cs + max_cue_dur)
        cs = round(cs, 3)
        ce = round(max(cs + 0.05, ce), 3)
        if ce > safe_max:
            ce = round(safe_max, 3)
            cs = round(min(cs, max(0.0, ce - 0.05)), 3)

        words = _interpolate_words(cue_display_words[ci], cue_anchors[ci], cs, ce)
        out_cues.append(
            LyricCue(
                index=ci + 1,
                text=orig.text,
                speaker=orig.speaker,
                section=orig.section,
                start_s=cs,
                end_s=ce,
                words=words,
            )
        )
        prev_end = ce

    return out_cues


def _fmt_vtt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    h, rem = divmod(ms_total, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def _fmt_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    h, rem = divmod(ms_total, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _fmt_ass_time(seconds: float) -> str:
    cs_total = max(0, int(round(seconds * 100)))
    h, rem = divmod(cs_total, 360_000)
    m, rem = divmod(rem, 6_000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _escape_ass_text(text: str) -> str:
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")


def render_vtt(cues: List[LyricCue], karaoke_tags: bool = False) -> str:
    """Render WebVTT captions with `<v Ash>` / `<v E>` / `<v AshE>` voice tags."""
    lines: List[str] = ["WEBVTT", ""]
    for cue in cues:
        lines.append(str(cue.index))
        lines.append(f"{_fmt_vtt_time(cue.start_s)} --> {_fmt_vtt_time(cue.end_s)}")
        speaker = cue.speaker if cue.speaker in ("Ash", "E", "AshE") else "AshE"
        if karaoke_tags and cue.words:
            parts: List[str] = []
            for idx, w in enumerate(cue.words):
                if idx > 0:
                    parts.append(f"<{_fmt_vtt_time(w.start_s)}>")
                parts.append(w.text)
            payload = " ".join(parts)
        else:
            payload = cue.text
        lines.append(f"<v {speaker}>{payload}</v>")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_srt(cues: List[LyricCue]) -> str:
    """Render clean YouTube-ready SubRip (`.srt`) captions without voice markup."""
    lines: List[str] = []
    for cue in cues:
        lines.append(str(cue.index))
        lines.append(f"{_fmt_srt_time(cue.start_s)} --> {_fmt_srt_time(cue.end_s)}")
        lines.append(cue.text)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_ass(
    cues: List[LyricCue],
    title: str = "AshE",
    width: int = 1280,
    height: int = 720,
    karaoke: bool = True,
) -> str:
    """Render styled ASS subtitles with Ash/E/AshE speaker styles and optional `\\kf` karaoke fill."""
    header = [
        "[Script Info]",
        f"Title: {title}",
        "ScriptType: v4.00+",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
    ]
    for style_name, (primary, secondary, back) in _ASS_SPEAKER_STYLES.items():
        # PrimaryColour = filled/active highlight; SecondaryColour = unfilled karaoke text in \kf
        if karaoke:
            p_col, s_col = secondary, primary
        else:
            p_col, s_col = primary, secondary
        header.append(
            f"Style: {style_name},Outfit,42,{p_col},{s_col},&H00090914,{back},"
            "-1,0,0,0,100,100,0,0,1,3,1.5,2,60,60,44,1"
        )
    header.extend([
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ])

    for cue in cues:
        style = cue.speaker if cue.speaker in _ASS_SPEAKER_STYLES else "AshE"
        if karaoke and cue.words:
            pieces: List[str] = []
            for idx, w in enumerate(cue.words):
                cs = max(1, int(round((w.end_s - w.start_s) * 100)))
                suffix = " " if idx < len(cue.words) - 1 else ""
                pieces.append(f"{{\\kf{cs}}}{_escape_ass_text(w.text)}{suffix}")
            body = "".join(pieces)
        else:
            body = _escape_ass_text(cue.text)
        header.append(
            f"Dialogue: 0,{_fmt_ass_time(cue.start_s)},{_fmt_ass_time(cue.end_s)},{style},{style},0,0,0,,{body}"
        )

    return "\n".join(header) + "\n"


def sync_lyrics(
    audio_path: Path,
    lyrics_path: Optional[Path] = None,
    out_stem: Optional[Path] = None,
    model_size: str = "small",
    max_duration: Optional[float] = None,
    emit_ass: bool = False,
    ass_path: Optional[Path] = None,
    vtt_karaoke: bool = False,
    save_json: bool = False,
    from_json: Optional[Path] = None,
    title: Optional[str] = None,
    initial_prompt: str = "",
) -> Dict[str, Any]:
    """Align lyrics to master audio (or reload from JSON) and emit `.vtt`, `.srt`, and optional `.ass`/`.json`."""
    if not audio_path.is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    stem_path = out_stem if out_stem is not None else audio_path.with_suffix("")
    stem_path.parent.mkdir(parents=True, exist_ok=True)
    duration = float(max_duration) if max_duration is not None else probe_duration(audio_path)
    doc_title = title or stem_path.name

    if from_json is not None:
        raw_cues = json.loads(from_json.read_text(encoding="utf-8"))
        if isinstance(raw_cues, dict) and "cues" in raw_cues:
            raw_cues = raw_cues["cues"]
        aligned = [LyricCue.model_validate(item) for item in raw_cues]
    else:
        if lyrics_path is None:
            raise ValueError("Provide --lyrics (or --from-json to re-export edited cues).")
        if not lyrics_path.is_file():
            raise FileNotFoundError(f"Lyrics file not found: {lyrics_path}")
        cues = parse_lyrics_with_speakers(lyrics_path)
        whisper_words = transcribe_words_whisper(
            audio_path=audio_path,
            model_size=model_size,
            initial_prompt=initial_prompt,
        )
        aligned = align_lyrics_to_words(cues, whisper_words, max_duration=duration)

    vtt_file = stem_path.with_suffix(".vtt")
    srt_file = stem_path.with_suffix(".srt")
    vtt_file.write_text(render_vtt(aligned, karaoke_tags=vtt_karaoke), encoding="utf-8")
    srt_file.write_text(render_srt(aligned), encoding="utf-8")

    result: Dict[str, Any] = {
        "cues": len(aligned),
        "duration_s": round(duration, 3),
        "last_cue_end_s": round(aligned[-1].end_s, 3) if aligned else 0.0,
        "vtt_path": str(vtt_file),
        "srt_path": str(srt_file),
        "ass_path": None,
        "json_path": None,
    }

    if emit_ass or ass_path is not None:
        target_ass = ass_path if ass_path is not None else stem_path.with_suffix(".ass")
        target_ass.parent.mkdir(parents=True, exist_ok=True)
        target_ass.write_text(
            render_ass(aligned, title=doc_title, karaoke=True),
            encoding="utf-8",
        )
        result["ass_path"] = str(target_ass)

    if save_json:
        json_file = stem_path.with_name(f"{stem_path.name}.lyrics.json")
        payload = {
            "title": doc_title,
            "audio": str(audio_path),
            "duration_s": round(duration, 3),
            "cues": [c.model_dump() for c in aligned],
        }
        json_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        result["json_path"] = str(json_file)

    return result
