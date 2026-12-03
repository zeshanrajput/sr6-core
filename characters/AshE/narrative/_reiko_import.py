"""Runtime helper for importing Reiko canon chapters into AshE's Quarto book."""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from urllib.parse import quote, unquote

_AUDIO_TAG_RE = re.compile(
    r'<audio\b[^>]*\bsrc=["\']audio/([^"\']+)["\'][^>]*>\s*</audio>',
    re.IGNORECASE,
)
_IMAGE_EMBED_RE = re.compile(r'!\[([^\]]*)\]\(\.\./images/([^)\s]+)\)')

_ASHE_DIR = Path(__file__).resolve().parents[1]
_REIKO_DIR = Path(__file__).resolve().parents[2] / "reiko"


def _rewrite_audio(match: re.Match[str]) -> str:
    """Replace a single-src Reiko audio tag with multi-source fallbacks."""
    raw_file = unquote(match.group(1))
    encoded = quote(raw_file)
    return (
        '<audio controls style="width: 100%; margin-bottom: 20px;">\n'
        f'  <source src="audio/{encoded}" type="audio/mpeg">\n'
        f'  <source src="../../reiko/narrative/audio/{encoded}" type="audio/mpeg">\n'
        f'  <source src="../../../reiko/narrative/audio/{encoded}" type="audio/mpeg">\n'
        "</audio>"
    )


def _sync_image(match: re.Match[str]) -> str:
    """Copy referenced Reiko WebP artwork into AshE's image gallery if needed."""
    alt_text = match.group(1)
    raw_rel = unquote(match.group(2))
    src = _REIKO_DIR / "images" / raw_rel
    dst = _ASHE_DIR / "images" / raw_rel
    if src.is_file() and not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    encoded = quote(raw_rel)
    return f"![{alt_text}](../images/{encoded})"


def render_reiko_chapter(filename: str) -> None:
    """Read a Reiko narrative file, adapt assets, and print Markdown to stdout."""
    src_path = _REIKO_DIR / "narrative" / filename
    text = src_path.read_text(encoding="utf-8")

    # Strip the source H1 line so the wrapper .qmd owns the chapter title cleanly.
    lines = text.splitlines()
    if lines and lines[0].lstrip().startswith("# "):
        lines = lines[1:]
        while lines and not lines[0].strip():
            lines = lines[1:]

    body = "\n".join(lines)
    body = _AUDIO_TAG_RE.sub(_rewrite_audio, body)
    body = _IMAGE_EMBED_RE.sub(_sync_image, body)

    reiko_html = quote(Path(filename).with_suffix(".html").name)
    callout = (
        '::: {.callout-note appearance="minimal"}\n'
        "*Imported live from [Reiko's Chronicle]"
        f"(../../reiko/narrative/{reiko_html}) in chronological sequence for AshE's Arc 1.*\n"
        ":::\n\n"
    )
    print(callout + body)
