"""
Deterministic reverse-chronological MeFeed post publisher (`uv run sr6 story mefeed-add`).

Inserts a properly formatted `## <Title>` post section immediately after the Pinned
tracklist header (before all older feed posts) with optional OOC timeline tag,
byline/metadata blockquote, validated WebP image still, `<audio>` / `<video>` blocks,
and inline or file-loaded Markdown/HTML body.
"""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from sr6core.character.manager import CharacterManager

_WIDTH_RE = re.compile(r"^\d+(?:\.\d+)?(?:%|px)?$")


def _validate_asset_src(src: str, field_name: str, require_webp: bool = False) -> str:
    """Trim and validate a media/image source string against newlines and markdown/WebP hygiene."""
    cleaned = src.strip()
    if not cleaned:
        raise ValueError(f"{field_name} cannot be blank.")
    if any(ch in cleaned for ch in ("\r", "\n")):
        raise ValueError(f"{field_name} must be a single line (got {cleaned!r}).")
    if require_webp:
        if ")" in cleaned:
            raise ValueError(f"{field_name} must not contain raw ')' characters; URL-encode as %29.")
        if not cleaned.lower().startswith(("http://", "https://")):
            bare = re.split(r"[?#]", cleaned, maxsplit=1)[0]
            if Path(bare).suffix.lower() != ".webp":
                raise ValueError(f"{field_name} must use a .webp image path (got {cleaned!r}).")
    return cleaned


def _validate_image_width(width: str) -> str:
    """Allow safe numeric widths matching `site_compiler._transform_quarto_syntax` (e.g. '85%', '400px', '400')."""
    cleaned = width.strip()
    if not _WIDTH_RE.fullmatch(cleaned):
        raise ValueError(
            f"Invalid image width {width!r}; expected e.g. '85%', '400px', or '400'."
        )
    return cleaned


def _sanitize_md_alt(text: str) -> str:
    """Collapse newlines and swap square brackets so `site_compiler`'s image regex parses cleanly."""
    collapsed = re.sub(r"\s+", " ", text).strip()
    return collapsed.replace("[", "(").replace("]", ")")


def add_mefeed_post(
    char_id: str,
    title: str,
    date_label: Optional[str] = None,
    mission: Optional[str] = None,
    audio_src: Optional[str] = None,
    video_src: Optional[str] = None,
    poster_src: Optional[str] = None,
    captions_src: Optional[str] = None,
    image_src: Optional[str] = None,
    image_alt: Optional[str] = None,
    image_width: Optional[str] = None,
    posted_by: Optional[str] = None,
    meta_line: Optional[str] = None,
    body: str = "",
    body_file: Optional[Path] = None,
    dry_run: bool = False,
    mefeed_path_override: Optional[Path] = None,
) -> Dict[str, Any]:
    """Insert a new reverse-chronological post into `chapters/mefeed.qmd`."""
    if body.strip() and body_file is not None:
        raise ValueError("Pass either body or body_file, not both.")
    if (image_alt is not None or image_width is not None) and not image_src:
        raise ValueError("image_alt and image_width require image_src.")
    if captions_src and not video_src:
        raise ValueError("captions_src requires video_src.")

    resolved_body = Path(body_file).read_text(encoding="utf-8") if body_file is not None else body
    clean_image = _validate_asset_src(image_src, "image_src", require_webp=True) if image_src else None
    clean_width = _validate_image_width(image_width) if image_width else None
    clean_poster = _validate_asset_src(poster_src, "poster_src", require_webp=True) if poster_src else None
    clean_video = _validate_asset_src(video_src, "video_src") if video_src else None
    clean_captions = _validate_asset_src(captions_src, "captions_src") if captions_src else None
    if clean_captions and not clean_captions.lower().startswith(("http://", "https://")):
        bare_cap = re.split(r"[?#]", clean_captions, maxsplit=1)[0]
        if Path(bare_cap).suffix.lower() != ".vtt":
            raise ValueError(f"captions_src must use a .vtt caption path (got {clean_captions!r}).")
    clean_audio = _validate_asset_src(audio_src, "audio_src") if audio_src else None

    if mefeed_path_override is not None:
        mefeed_path = mefeed_path_override
    else:
        cm = CharacterManager()
        cinfo = cm.get_character(char_id)
        if not cinfo or not cinfo.get("exists"):
            raise ValueError(f"Unknown character portfolio: {char_id}")
        cfile = Path(cinfo["path"])
        char_dir = cfile.parent if cfile.is_file() else cfile
        mefeed_path = char_dir / "chapters" / "mefeed.qmd"

    if not mefeed_path.is_file():
        raise FileNotFoundError(f"MeFeed file not found: {mefeed_path}")

    raw = mefeed_path.read_text(encoding="utf-8")

    header_title = f"## {title.strip()}"
    if mission and mission.lower() not in title.lower():
        header_title += f" *({mission})*"

    meta_parts: List[str] = []
    if mission:
        meta_parts.append(mission)
    if date_label:
        meta_parts.append(date_label)

    byline_parts: List[str] = []
    if posted_by and posted_by.strip():
        handle = posted_by.strip().strip("`")
        byline_parts.append(f"**Posted by `{handle}`**")
    if meta_line and meta_line.strip():
        clean_meta = re.sub(r"\s+", " ", meta_line).strip()
        byline_parts.append(f"*{clean_meta}*")

    lines: List[str] = [header_title, ""]
    if meta_parts:
        lines.append(f"*(OOC Timeline: {' · '.join(meta_parts)})*")
        lines.append("")
    if byline_parts:
        lines.append(f"> {' · '.join(byline_parts)}")
        lines.append("")
    if clean_image:
        alt_text = _sanitize_md_alt(image_alt if image_alt and image_alt.strip() else title)
        width_attr = f'{{width="{clean_width}"}}' if clean_width else ""
        lines.append(f"![{alt_text}]({clean_image}){width_attr}")
        lines.append("")
    if clean_video:
        poster_attr = f' poster="{html.escape(clean_poster, quote=True)}"' if clean_poster else ""
        if clean_captions:
            lines.append(
                f'<video controls preload="metadata" width="100%"{poster_attr}>'
                f'<source src="{html.escape(clean_video, quote=True)}" type="video/mp4">'
                f'<track kind="captions" src="{html.escape(clean_captions, quote=True)}" '
                f'srclang="en" label="Lyrics (EN)" default>'
                f'</video>'
            )
        else:
            lines.append(
                f'<video controls preload="metadata" width="100%"{poster_attr} '
                f'src="{html.escape(clean_video, quote=True)}"></video>'
            )
        lines.append("")
    if clean_audio:
        lines.append(
            f'<audio controls preload="metadata" src="{html.escape(clean_audio, quote=True)}"></audio>'
        )
        lines.append("")
    if resolved_body.strip():
        lines.append(resolved_body.strip())
        lines.append("")
    lines.append("---")
    lines.append("")

    post_block = "\n".join(lines)

    # Locate the first post `## ` AFTER any Pinned `## ` section
    h2_matches = list(re.finditer(r"(?m)^##\s+.*$", raw))
    insert_pos: Optional[int] = None
    if h2_matches:
        first_is_pinned = "pinned" in h2_matches[0].group(0).lower()
        if first_is_pinned and len(h2_matches) >= 2:
            insert_pos = h2_matches[1].start()
        elif not first_is_pinned:
            insert_pos = h2_matches[0].start()

    if insert_pos is None:
        updated = raw.rstrip() + "\n\n---\n\n" + post_block
    else:
        updated = raw[:insert_pos] + post_block + "\n" + raw[insert_pos:]

    if not dry_run:
        mefeed_path.write_text(updated, encoding="utf-8")

    return {
        "char_id": char_id,
        "title": title,
        "mefeed_path": str(mefeed_path),
        "image_src": clean_image,
        "dry_run": dry_run,
        "post_block": post_block,
    }
