"""
Subcommand 2: `sr6 media master-song`

Applies optional FFmpeg vocal/mastering presets, scrubs leaky generator metadata
and writes clean Sixth World `2081` MP4 atoms via `mutagen`, optionally splits
offline GPU stems via `demucs`, and optionally publishes to `character-media-v1`.
"""

from __future__ import annotations

import io
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from sr6core.character.manager import CharacterManager
from sr6core.media.gpu_lock import GPUResourceLock
from sr6core.media.song_prep import parse_song_package

# DSP presets are for dry Synthesizer V `.wav` vocal renders only.
# Already-mastered FlowMusic `.m4a` tracks must use default `preset="none"` (`-c:a copy`).
MASTERING_PRESETS: Dict[str, str] = {
    "diaphragm_warm": "lowpass=f=7800,equalizer=f=3600:width_type=o:width=1.2:g=-1.5,loudnorm=I=-16:LRA=18:TP=-1.5,apad=pad_dur=2",
    "cyberpunk": "chorus=0.5:0.9:50|60|40:0.4|0.32|0.3:0.25|0.4|0.3:2|2.3|1.3,loudnorm=I=-14:LRA=11:TP=-1.0",
}


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "track"


def resolve_artist_name(cinfo: Dict[str, Any], fallback: str) -> str:
    """Resolve a harmonized MP4 artist tag from a CharacterManager dossier dict.

    `CharacterManager.get_character()` does not expose a top-level ``handle`` key;
    handles live under ``config.handle`` (``characters.yaml``) and
    ``data.identity.handle`` (``*_master.yaml``), while ``name`` may include
    display subtitles such as ``"AshE (Étaín & Aisling)"``.
    """
    cfg = cinfo.get("config") if isinstance(cinfo.get("config"), dict) else {}
    data = cinfo.get("data") if isinstance(cinfo.get("data"), dict) else {}
    identity = data.get("identity") if isinstance(data.get("identity"), dict) else {}
    for candidate in (
        cinfo.get("handle"),
        cfg.get("handle"),
        identity.get("handle"),
        cinfo.get("name"),
        fallback,
    ):
        if candidate is None:
            continue
        text = str(candidate).strip()
        if not text:
            continue
        cleaned = re.sub(r"\s*\([^)]*\)\s*$", "", text).strip()
        if cleaned:
            return cleaned
    return fallback


def scrub_and_tag_m4a(
    m4a_path: Path,
    title: str,
    artist: str,
    album: str = "",
    date: str = "2081",
    genre: str = "",
    lyrics: str = "",
    cover_path: Optional[Path] = None,
) -> None:
    """Wipe all leaky generator atoms and write canonical Sixth World MP4 tags."""
    from mutagen.mp4 import MP4, MP4Cover

    audio = MP4(str(m4a_path))
    audio.delete()
    audio["\xa9nam"] = [title]
    audio["\xa9ART"] = [artist]
    audio["aART"] = [artist]
    if album:
        audio["\xa9alb"] = [album]
    audio["\xa9day"] = [date]
    if genre:
        audio["\xa9gen"] = [genre]
    if lyrics:
        audio["\xa9lyr"] = [lyrics]

    if cover_path and cover_path.is_file():
        from PIL import Image

        with Image.open(cover_path) as im:
            rgb = im.convert("RGB")
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=92)
            audio["covr"] = [MP4Cover(buf.getvalue(), imageformat=MP4Cover.FORMAT_JPEG)]

    audio.save()


def master_song(
    audio_path: Path,
    char_id: str,
    pkg_path: Optional[Path] = None,
    title: Optional[str] = None,
    album: Optional[str] = None,
    preset: str = "none",
    cover_path: Optional[Path] = None,
    stems: bool = False,
    publish: bool = False,
    slug: Optional[str] = None,
    force_preset: bool = False,
) -> Dict[str, Any]:
    """Master audio, scrub metadata to 2081, optionally split stems, and optionally publish."""
    if not audio_path.is_file():
        raise FileNotFoundError(f"Input audio not found: {audio_path}")

    cm = CharacterManager()
    cinfo = cm.get_character(char_id)
    if not cinfo or not cinfo.get("exists"):
        raise ValueError(f"Unknown character portfolio: {char_id}")

    cfile = Path(cinfo["path"])
    char_dir = cfile.parent if cfile.is_file() else cfile
    media_dir = char_dir / "media"
    media_dir.mkdir(parents=True, exist_ok=True)

    if pkg_path is not None and not pkg_path.is_file():
        raise FileNotFoundError(f"Song package not found: {pkg_path}")
    pkg = parse_song_package(pkg_path) if pkg_path is not None else None
    if preset != "none" and not force_preset:
        is_m4a = audio_path.suffix.lower() == ".m4a"
        is_flowmusic = pkg is not None and (pkg.engine or "").strip().lower() == "flowmusic"
        if is_m4a or is_flowmusic:
            reason = "input is .m4a" if is_m4a else "song package engine is flowmusic"
            raise ValueError(
                f"Refusing to apply DSP preset '{preset}' because {reason}. "
                "DSP presets (diaphragm_warm, cyberpunk) are for dry SynthV .wav renders only; "
                "FlowMusic tracks must omit --preset (preset='none') for lossless -c:a copy. "
                "Pass --force-preset (force_preset=True) to override intentionally."
            )
    final_title = title or (pkg.title if pkg else audio_path.stem.replace("_", " ").title())
    final_slug = slug or _slugify(final_title)
    artist = resolve_artist_name(cinfo, char_id)
    genre = pkg.profile if pkg else ""
    lyrics = pkg.lyrics if pkg else ""

    out_m4a = media_dir / f"{final_slug}.m4a"
    cmd: List[str] = ["ffmpeg", "-y", "-v", "error", "-i", str(audio_path), "-vn"]
    af = MASTERING_PRESETS.get(preset)
    if af:
        cmd.extend(["-af", af, "-ar", "48000", "-c:a", "aac", "-b:a", "192k"])
    elif audio_path.suffix.lower() == ".m4a":
        cmd.extend(["-c:a", "copy"])
    else:
        cmd.extend(["-c:a", "aac", "-b:a", "192k"])
    cmd.extend(["-movflags", "+faststart", str(out_m4a)])
    subprocess.run(cmd, check=True)

    scrub_and_tag_m4a(
        out_m4a,
        title=final_title,
        artist=artist,
        album=album or f"{artist} Singles",
        date="2081",
        genre=genre,
        lyrics=lyrics,
        cover_path=cover_path,
    )

    result: Dict[str, Any] = {
        "output_m4a": str(out_m4a),
        "title": final_title,
        "artist": artist,
        "preset": preset,
        "stems_dir": None,
        "published_asset": None,
        "embed_html": f'<audio controls preload="metadata" src="../media/{out_m4a.name}"></audio>',
    }

    if stems:
        if shutil.which("demucs") is None:
            raise RuntimeError("demucs is not installed. Run: uv sync --extra media")
        stems_dir = media_dir / "stems" / final_slug
        stems_dir.mkdir(parents=True, exist_ok=True)
        with GPUResourceLock():
            subprocess.run(
                ["demucs", "-n", "htdemucs_ft", "-o", str(stems_dir), str(out_m4a)],
                check=True,
            )
        result["stems_dir"] = str(stems_dir)

    if publish:
        asset_name = f"{char_id.lower()}_{final_slug}.m4a"
        tmp_path = Path("scratch") / asset_name
        tmp_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(out_m4a, tmp_path)
        try:
            subprocess.run(
                ["gh", "release", "upload", "character-media-v1", str(tmp_path), "--clobber"],
                check=True,
            )
        finally:
            if tmp_path.exists():
                tmp_path.unlink()
        result["published_asset"] = asset_name

    return result
