"""
Subcommand 1: `sr6 media song-prep`

Validates a coupled `lyric-craft` Song Package (`--require-package --strict`),
enforces the Exclude Isolation Rule, emits a clean `flowmusic.app` JSON bundle,
and optionally generates audio directly via the official `google-genai` Lyria API.
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sr6core.media.models import SongPackageSpec

NEGATIVE_STYLE_RE = re.compile(r"\b(no|without|not|avoid|never)\b", re.IGNORECASE)
_DATA_URI_RE = re.compile(
    r"^data:([^;,]+)?(?:;[^,]*)?;base64,(.*)$",
    re.IGNORECASE | re.DOTALL,
)
AUDIO_MIME_EXTENSIONS: Dict[str, str] = {
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/mp3": "mp3",
    "audio/mpeg": "mp3",
    "audio/m4a": "m4a",
    "audio/x-m4a": "m4a",
    "audio/mp4": "m4a",
    "audio/flac": "flac",
    "audio/x-flac": "flac",
    "audio/ogg": "ogg",
    "audio/opus": "opus",
    "audio/aac": "aac",
    "audio/x-aac": "aac",
    "audio/aiff": "aiff",
    "audio/webm": "webm",
    "audio/l16": "pcm",
}


def extract_output_audio(audio_obj: Any) -> Optional[Tuple[bytes, str]]:
    """Decode a Lyria/Interactions `output_audio` payload into `(raw_bytes, file_ext)`.

    Supports raw `bytes`/`bytearray`, SDK `AudioContent`-like objects, and dicts
    with `data` (base64 string, `data:` URI, or bytes) and optional `mime_type`.
    Returns `None` when no non-empty audio bytes are present.
    """
    if audio_obj is None:
        return None

    if isinstance(audio_obj, (bytes, bytearray)):
        raw_bytes = bytes(audio_obj)
        return (raw_bytes, "mp3") if raw_bytes else None

    if isinstance(audio_obj, dict):
        data = audio_obj.get("data")
        mime_type = audio_obj.get("mime_type")
    else:
        data = getattr(audio_obj, "data", None)
        mime_type = getattr(audio_obj, "mime_type", None)

    uri_mime: Optional[str] = None
    if isinstance(data, str):
        text = data.strip()
        if not text:
            return None
        match = _DATA_URI_RE.match(text)
        if match:
            uri_mime = match.group(1)
            text = match.group(2)
        raw_bytes = base64.b64decode(text)
    elif isinstance(data, (bytes, bytearray)):
        raw_bytes = bytes(data)
    else:
        return None

    if not raw_bytes:
        return None

    raw_mime = mime_type if (mime_type and str(mime_type).strip()) else (uri_mime or "audio/mp3")
    clean_mime = str(raw_mime).split(";", 1)[0].strip().lower() or "audio/mp3"
    ext = AUDIO_MIME_EXTENSIONS.get(clean_mime, "mp3")
    return raw_bytes, ext


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "track"


def parse_song_package(package_path: Path) -> SongPackageSpec:
    """Parse a coupled lyric-craft Song Package markdown file into `SongPackageSpec`."""
    raw = package_path.read_text(encoding="utf-8")

    title_m = re.search(r"^#\s*Song Package:\s*(.+)$", raw, re.MULTILINE)
    title = title_m.group(1).strip() if title_m else package_path.stem

    def _field(label: str) -> str:
        pat = rf"^\s*-\s*\*\*{re.escape(label)}:\*\*\s*(.+)$"
        m = re.search(pat, raw, re.MULTILINE)
        return m.group(1).strip().strip("`") if m else ""

    lyrics_m = re.search(r"^##\s*Lyrics\s*\n(.*)", raw, re.MULTILINE | re.DOTALL)
    lyrics = lyrics_m.group(1).strip() if lyrics_m else ""

    return SongPackageSpec(
        title=title,
        engine=_field("Engine") or "flowmusic",
        profile=_field("Profile") or "synthpop",
        bpm_key=_field("BPM / Key"),
        style_prompt=_field("Style Prompt"),
        exclude_styles=_field("Exclude Styles"),
        phonetic_notes=_field("Phonetic Notes"),
        lyrics=lyrics,
        source_path=str(package_path),
    )


def check_exclude_isolation(spec: SongPackageSpec) -> List[str]:
    """Return any negated-style warnings inside `Style Prompt`."""
    hits = NEGATIVE_STYLE_RE.findall(spec.style_prompt)
    if hits:
        return [
            f"Exclude Isolation violation: Style Prompt contains negation word(s) {sorted(set(hits))}. "
            "Move unwanted pulls to `Exclude Styles`."
        ]
    return []


def run_lyric_lint(package_path: Path) -> subprocess.CompletedProcess[str]:
    """Run `.agents/skills/lyric-craft/scripts/lint_lyrics.py --require-package --strict`."""
    repo_root = Path(__file__).resolve().parents[2]
    linter = repo_root / ".agents" / "skills" / "lyric-craft" / "scripts" / "lint_lyrics.py"
    return subprocess.run(
        [sys.executable, str(linter), str(package_path), "--require-package", "--strict"],
        capture_output=True,
        text=True,
    )


def prep_song_package(
    package_path: Path,
    generate: bool = False,
    model: str = "lyria-4",
    out_dir: Path = Path("scratch"),
) -> Dict[str, Any]:
    """Validate, bundle, and optionally generate a song package."""
    if not package_path.is_file():
        raise FileNotFoundError(f"Song package not found: {package_path}")

    spec = parse_song_package(package_path)
    isolation_errors = check_exclude_isolation(spec)
    if isolation_errors:
        raise ValueError("\n".join(isolation_errors))

    lint_proc = run_lyric_lint(package_path)
    if lint_proc.returncode != 0:
        raise RuntimeError(
            f"lyric-craft lint failed (exit {lint_proc.returncode}):\n{lint_proc.stdout}\n{lint_proc.stderr}"
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    slug = _slugify(spec.title)
    bundle_path = out_dir / f"{slug}_song_bundle.json"
    bundle_path.write_text(
        json.dumps(spec.model_dump(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    result: Dict[str, Any] = {
        "spec": spec.model_dump(),
        "bundle_path": str(bundle_path),
        "lint_output": lint_proc.stdout.strip(),
        "generated_audio": None,
    }

    if generate:
        from dotenv import load_dotenv
        from google import genai

        load_dotenv()
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required for --generate.")
        client = genai.Client(api_key=api_key)
        prompt = f"Style: {spec.style_prompt}\nBPM/Key: {spec.bpm_key}\n"
        if spec.exclude_styles:
            prompt += f"Avoid: {spec.exclude_styles}\n"
        if spec.lyrics:
            prompt += f"\nLyrics:\n{spec.lyrics}"
        interaction = client.interactions.create(model=model, input=prompt)
        extracted = extract_output_audio(getattr(interaction, "output_audio", None))
        if extracted is not None:
            raw_bytes, ext = extracted
            audio_out = out_dir / f"{slug}.{ext}"
            audio_out.write_bytes(raw_bytes)
            result["generated_audio"] = str(audio_out)

    return result
