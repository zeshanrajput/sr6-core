"""
Single-command Stage 7 chapter finalizer (`uv run sr6 story finalize`).

Chains:
1. `analyze_prose` hard gate (buzzwords, ellipses <= 0.60, zero unicode artifacts)
2. `scan_audio_prep` heteronym / pronunciation check
3. `generate_narration` under `GPUResourceLock` (Kokoro TTS)
4. `gh release upload narrative-audio-v1 <mp3> --clobber` (zero-git-bloat)
5. `sync_narrative_context` (`_quarto.yml`, `index.qmd`, `story_continuity.md`)
6. `build_ecosystem(char_ids=[char_id])`
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any, Dict, Optional

from sr6core.media.gpu_lock import GPUResourceLock


def _infer_char_id(chapter_path: Path) -> Optional[str]:
    parts = chapter_path.resolve().parts
    for i, part in enumerate(parts):
        if part == "characters" and i + 1 < len(parts):
            nxt = parts[i + 1]
            if nxt == "lab" and i + 2 < len(parts):
                return parts[i + 2]
            return nxt
    return None


def finalize_chapter(
    chapter_path: Path,
    char_id: Optional[str] = None,
    voice: str = "af_heart",
    pacing: str = "balanced",
    skip_upload: bool = False,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Run the end-to-end Stage 7 finalization pipeline for one chapter."""
    if not chapter_path.is_file():
        raise FileNotFoundError(f"Chapter file not found: {chapter_path}")

    resolved_char = char_id or _infer_char_id(chapter_path)

    # 1. Lint hard gate
    from sr6core.narrative.linter import analyze_prose

    report, lint_err = analyze_prose(str(chapter_path), char_id=resolved_char, skip_markdownlint=True)
    if lint_err:
        raise RuntimeError(f"Prose lint failed: {lint_err}")
    gates_ok = bool(report.get("gates_passed", True))
    if not gates_ok and not dry_run:
        raise RuntimeError(
            f"Chapter failed lint readiness gates (ellipses/buzzwords/artifacts). "
            f"Run `uv run sr6 lint \"{chapter_path}\"` to inspect."
        )

    # 2. Pronunciation / heteronym scan
    from sr6core.narrative.prep_audio import scan_audio_prep

    prep_rep, prep_err = scan_audio_prep(str(chapter_path))
    if prep_err:
        raise RuntimeError(f"Audio prep failed: {prep_err}")

    result: Dict[str, Any] = {
        "chapter": str(chapter_path),
        "char_id": resolved_char,
        "gates_passed": gates_ok,
        "word_count": report.get("word_count", 0),
        "audio_prep": prep_rep,
        "audio_file": None,
        "uploaded": False,
        "synced": False,
        "dry_run": dry_run,
    }

    if dry_run:
        return result

    # 3. Kokoro TTS generation under GPU mutex
    from sr6core.narrative.narration import generate_narration

    with GPUResourceLock():
        audio_out, nar_err = generate_narration(
            str(chapter_path), pacing=pacing, voice=voice, char_id=resolved_char
        )
    if nar_err:
        raise RuntimeError(f"Narration failed: {nar_err}")
    result["audio_file"] = str(audio_out) if audio_out else None

    # 4. Upload MP3 to GitHub Release (zero-git-bloat policy)
    if audio_out and Path(audio_out).is_file() and not skip_upload:
        subprocess.run(
            ["gh", "release", "upload", "narrative-audio-v1", str(audio_out), "--clobber"],
            check=True,
        )
        result["uploaded"] = True

    # 5. Sync narrative context
    if resolved_char:
        from sr6core.narrative.sync import sync_narrative_context

        _, sync_err = sync_narrative_context(resolved_char)
        if sync_err:
            raise RuntimeError(f"Story sync failed: {sync_err}")
        result["synced"] = True

        # 6. Rebuild target portfolio & Astro data
        from sr6core.publishing.builder import build_ecosystem

        build_ecosystem(char_ids=[resolved_char], rebuild_yaml=True, include_site=True)

    return result
