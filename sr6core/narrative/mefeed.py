"""
Deterministic reverse-chronological MeFeed post publisher (`uv run sr6 story mefeed-add`).

Inserts a properly formatted `## <Title>` post section immediately after the Pinned
tracklist header (before all older feed posts) with OOC timeline tag and validated
`<audio>` / `<video controls poster="...">` blocks.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from sr6core.character.manager import CharacterManager


def add_mefeed_post(
    char_id: str,
    title: str,
    date_label: Optional[str] = None,
    mission: Optional[str] = None,
    audio_src: Optional[str] = None,
    video_src: Optional[str] = None,
    poster_src: Optional[str] = None,
    body: str = "",
    dry_run: bool = False,
    mefeed_path_override: Optional[Path] = None,
) -> Dict[str, Any]:
    """Insert a new reverse-chronological post into `chapters/mefeed.qmd`."""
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

    lines: List[str] = [header_title, ""]
    if meta_parts:
        lines.append(f"*(OOC Timeline: {' · '.join(meta_parts)})*")
        lines.append("")
    if video_src:
        poster_attr = f' poster="{poster_src}"' if poster_src else ""
        lines.append(f'<video controls preload="metadata" width="100%"{poster_attr} src="{video_src}"></video>')
        lines.append("")
    if audio_src:
        lines.append(f'<audio controls preload="metadata" src="{audio_src}"></audio>')
        lines.append("")
    if body.strip():
        lines.append(body.strip())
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
        "dry_run": dry_run,
        "post_block": post_block,
    }
