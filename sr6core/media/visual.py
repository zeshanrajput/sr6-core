"""
Subcommand 5: `sr6 media visual`

Generates WebP stills (`gemini-nano-banana-3`) or videos (`gemini-omni-1.2-flash`)
via the official `google-genai` SDK with `@Reference` anchor resolution from
`characters/<id>/reference/visual_anchors.md` and automatic WebP hygiene.
"""

from __future__ import annotations

import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from sr6core.character.manager import CharacterManager
from sr6core.media.models import VisualAnchorEntry, VisualShotSpec


def parse_visual_anchors(char_id: str) -> Dict[str, VisualAnchorEntry]:
    """Parse `@Alias` image references and anti-bleed notes from `visual_anchors.md`."""
    cm = CharacterManager()
    cinfo = cm.get_character(char_id)
    if not cinfo or not cinfo.get("exists"):
        return {}
    cfile = Path(cinfo["path"])
    char_dir = cfile.parent if cfile.is_file() else cfile
    va_path = char_dir / "reference" / "visual_anchors.md"
    anchors: Dict[str, VisualAnchorEntry] = {}

    images_dir = char_dir / "images"
    if images_dir.is_dir():
        for img in sorted(images_dir.glob("*.webp")):
            stem = img.stem
            anchors[stem.lower()] = VisualAnchorEntry(alias=f"@{stem}", image_path=str(img))
            if stem.startswith("ref_"):
                short = stem[4:]
                anchors[short.lower()] = VisualAnchorEntry(alias=f"@{short}", image_path=str(img))

    if va_path.is_file():
        text = va_path.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"`([^`]+\.(?:webp|png|jpg))`", text, re.IGNORECASE):
            rel = m.group(1)
            candidate = char_dir / "images" / Path(rel).name
            if candidate.is_file():
                key = candidate.stem.lower()
                anchors.setdefault(key, VisualAnchorEntry(alias=f"@{candidate.stem}", image_path=str(candidate)))
    return anchors


def resolve_refs(char_id: str, ref_names: List[str]) -> List[VisualAnchorEntry]:
    """Resolve `@Alias` strings to `VisualAnchorEntry` records."""
    anchors = parse_visual_anchors(char_id)
    resolved: List[VisualAnchorEntry] = []
    for raw in ref_names:
        key = raw.strip().lstrip("@").lower()
        if not key:
            continue
        if key in anchors:
            resolved.append(anchors[key])
        else:
            raise FileNotFoundError(f"Reference '@{key}' not found in visual_anchors/images for '{char_id}'.")
    return resolved


def save_as_webp(raw_bytes: bytes, out_path: Path, quality: int = 90) -> Path:
    """Convert raw image bytes to `.webp` via Pillow and return final `.webp` path."""
    import io
    from PIL import Image

    webp_path = out_path.with_suffix(".webp")
    webp_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(io.BytesIO(raw_bytes)) as im:
        im.save(webp_path, format="WEBP", quality=quality, method=6)
    return webp_path


def generate_visual_asset(
    char_id: str,
    shot: VisualShotSpec,
) -> Dict[str, Any]:
    """Generate a single image (`.webp`) or video (`.mp4`) via official `google-genai`."""
    from dotenv import load_dotenv
    from google import genai

    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY is required for `sr6 media visual`.")

    resolved_refs = resolve_refs(char_id, shot.refs)
    client = genai.Client(api_key=api_key)
    out_path = Path(shot.out)

    if shot.video:
        inputs: List[Any] = [shot.prompt]
        for ref in resolved_refs:
            inputs.append(client.files.upload(file=ref.image_path))
        if shot.first_frame:
            inputs.append(client.files.upload(file=shot.first_frame))
        if shot.last_frame:
            inputs.append(client.files.upload(file=shot.last_frame))
        interaction = client.interactions.create(
            model="gemini-omni-1.2-flash",
            input=inputs,
        )
        video_bytes = getattr(interaction, "output_video", None)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if video_bytes:
            out_path.write_bytes(video_bytes)
        return {"output": str(out_path), "mode": "video", "refs": [r.alias for r in resolved_refs]}

    # Image generation -> enforce WebP hygiene
    inputs = [shot.prompt]
    for ref in resolved_refs:
        inputs.append(client.files.upload(file=ref.image_path))
    interaction = client.interactions.create(
        model="gemini-nano-banana-3",
        input=inputs,
    )
    img_bytes = getattr(interaction, "output_image", None)
    final_path = save_as_webp(img_bytes, out_path) if img_bytes else out_path.with_suffix(".webp")
    return {"output": str(final_path), "mode": "image", "refs": [r.alias for r in resolved_refs]}


def run_visual_batch(char_id: str, batch_yaml: Path, concurrency: int = 4) -> List[Dict[str, Any]]:
    """Run multiple visual shot specs concurrently."""
    raw = yaml.safe_load(batch_yaml.read_text(encoding="utf-8")) or []
    shots = [VisualShotSpec.model_validate(item) for item in raw]
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        return list(pool.map(lambda s: generate_visual_asset(char_id, s), shots))
