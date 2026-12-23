"""
Unified single-source SR6 ecosystem build pipeline (`sr6 build` / `sr6 sync-all`).

Compiles master YAMLs from the Markdown Trio, syncs purchases, runs deep + catalog
audits, optimizes gallery images to WebP, exports Fillable PDF / CommLink 6 XML /
Roll20 JSON, expands chapter shortcodes/audio players, updates the lab scorecard,
and compiles Astro static data bundles.
"""

from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional

from sr6core.character.manager import CharacterManager


def _build_single_character(char_id: str, rebuild_yaml: bool = True) -> Dict[str, Any]:
    """Worker task for compiling, auditing, and exporting one character portfolio."""
    result: Dict[str, Any] = {
        "char_id": char_id,
        "status": "ok",
        "messages": [],
        "warnings": [],
    }
    cm = CharacterManager()
    cinfo = cm.get_character(char_id)
    if not cinfo or not cinfo.get("exists"):
        result["status"] = "skipped"
        result["messages"].append("Portfolio not found")
        return result

    cfile_path = cinfo.get("path") or ""
    repo_dir = os.path.dirname(cfile_path) if os.path.isfile(cfile_path) else cfile_path

    # 1. Recompile master YAML from Markdown Trio & sync purchases
    if rebuild_yaml:
        try:
            from sr6core.character.compiler import rebuild_character_yaml
            ypath = rebuild_character_yaml(char_id)
            result["messages"].append(f"Rebuilt YAML: {ypath}")
        except Exception as e:
            result["warnings"].append(f"YAML rebuild warning: {e}")

    try:
        from sr6core.ledger.purchases_sync import PurchasesSyncEngine
        PurchasesSyncEngine.sync_character_purchases(char_id)
    except Exception as e:
        result["warnings"].append(f"Purchases sync warning: {e}")

    # 2. Deep audit
    try:
        from sr6core.character.audit import deep_audit_character
        audit = deep_audit_character(char_id)
        for w in audit.get("warnings", []):
            result["warnings"].append(w)
        result["audit_valid"] = audit.get("valid", False)
    except Exception as e:
        result["warnings"].append(f"Audit warning: {e}")

    # 3. Clean output & optimize images -> WebP
    if repo_dir and os.path.isdir(repo_dir):
        cm.clean_output_directory(repo_dir)
        try:
            from sr6core.narrative.sync import optimize_character_images
            img_opt = optimize_character_images(Path(repo_dir))
            converted = img_opt.get("converted_images") or []
            if converted:
                saved_kb = img_opt.get("bytes_saved", 0) / 1024.0
                result["messages"].append(f"Converted {len(converted)} image(s) to WebP ({saved_kb:.1f} KB saved)")
        except Exception as e:
            result["warnings"].append(f"Image hygiene warning: {e}")

    # 4. Exports: PDF, CommLink 6 XML, Roll20 JSON
    for fmt in ("pdf", "commlink", "roll20"):
        try:
            out_path = None
            if fmt == "commlink" and repo_dir:
                out_path = os.path.join(repo_dir, "output", f"{char_id}_sheet.xml")
            cm.export_character(char_id, fmt=fmt, output_path=out_path)
            result["messages"].append(f"Exported {fmt}")
        except Exception as e:
            result["warnings"].append(f"Export {fmt} warning: {e}")

    # 5. Chapter shortcode expansion & narration audio player injection
    if repo_dir:
        chap_dir = os.path.join(repo_dir, "chapters")
        try:
            from sr6core.publishing.enricher import expand_quarto_shortcodes, inject_chapter_audio_players
            inject_chapter_audio_players(repo_dir)
            if os.path.isdir(chap_dir):
                for fname in os.listdir(chap_dir):
                    if fname.endswith((".qmd", ".md")):
                        fpath = os.path.join(chap_dir, fname)
                        try:
                            txt = Path(fpath).read_text(encoding="utf-8")
                            expanded = expand_quarto_shortcodes(txt)
                            if expanded != txt:
                                Path(fpath).write_text(expanded, encoding="utf-8")
                        except Exception:
                            pass
        except Exception as e:
            result["warnings"].append(f"Enricher warning: {e}")

    return result


def build_ecosystem(
    char_ids: Optional[List[str]] = None,
    rebuild_yaml: bool = True,
    include_site: bool = True,
    max_workers: Optional[int] = None,
) -> Dict[str, Any]:
    """Run the single unified build pipeline across selected or all portfolios."""
    cm = CharacterManager()
    if char_ids:
        targets = list(char_ids)
    else:
        targets = [c["id"] for c in cm.list_characters() if c.get("exists")]

    results: List[Dict[str, Any]] = []
    use_parallel = len(targets) > 1 and (max_workers is None or max_workers > 1)

    if use_parallel:
        workers = max_workers or min(len(targets), os.cpu_count() or 2)
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futs = {
                pool.submit(_build_single_character, cid, rebuild_yaml): cid
                for cid in targets
            }
            for fut in as_completed(futs):
                cid = futs[fut]
                try:
                    results.append(fut.result())
                except Exception as exc:
                    results.append({"char_id": cid, "status": "error", "messages": [], "warnings": [str(exc)]})
        results.sort(key=lambda r: targets.index(r["char_id"]))
    else:
        for cid in targets:
            results.append(_build_single_character(cid, rebuild_yaml=rebuild_yaml))

    scorecard_ok = False
    try:
        from sr6core.creation.efficiency import generate_lab_scorecard_markdown
        generate_lab_scorecard_markdown()
        scorecard_ok = True
    except Exception:
        pass

    site_res: Optional[Dict[str, Any]] = None
    if include_site:
        from sr6core.publishing.site_compiler import compile_astro_site_data
        site_res = compile_astro_site_data()

    return {
        "characters": results,
        "scorecard_updated": scorecard_ok,
        "site": site_res,
    }
