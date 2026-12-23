"""
Deterministic mechanical-plan promoter (`uv run sr6 char promote`).

Promotes a queued upgrade from `reference/mechanical_plan.md` into
`core/character_purchases.qmd`, removes the promoted row/bullet from
`mechanical_plan.md` (Evergreen Reference Protocol), flags physical hardware
changes for `visual_anchors.md`, and optionally rebuilds the character YAML.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sr6core.character.manager import CharacterManager

HARDWARE_KEYWORDS = (
    "cyber", "bioware", "arm", "leg", "skull", "torso", "weapon", "pistol", "rifle",
    "shotgun", "blade", "sword", "armor", "jacket", "drone", "vehicle", "bike", "van",
    "sensor", "laser", "thruster", "tire", "gun", "optics", "eye", "tail", "wings",
)


def _extract_cost(text: str) -> Tuple[Optional[int], str]:
    """Return `(cost_int, resource_name)` from a plan line, or `(None, 'Nuyen')`."""
    m_k = re.search(r"(\d+(?:\.\d+)?)\s*(?:Karma|K)\b", text, re.IGNORECASE)
    m_n = re.search(r"[¥]\s*([\d,]+)|([\d,]+)\s*(?:nuyen|¥)", text, re.IGNORECASE)
    if m_n:
        raw = (m_n.group(1) or m_n.group(2) or "").replace(",", "")
        if raw.isdigit():
            return int(raw), "Nuyen"
    if m_k:
        return int(float(m_k.group(1))), "Karma"
    return None, "Nuyen"


def _clean_item_name(line: str) -> str:
    """Extract a concise display name from a markdown table row or bullet line."""
    s = line.strip()
    if s.startswith("|"):
        cols = [c.strip() for c in s.strip("|").split("|")]
        if len(cols) >= 2:
            raw = cols[1]
        else:
            raw = cols[0]
    else:
        raw = re.sub(r"^[-*+]\s+", "", s)
        raw = raw.split(":", 1)[0]
    return re.sub(r"[`*_]", "", raw).strip()


def promote_plan_item(
    char_id: str,
    step_query: str,
    price: Optional[int] = None,
    resource: Optional[str] = None,
    notes: Optional[str] = None,
    dry_run: bool = False,
    rebuild_yaml: bool = True,
    plan_path_override: Optional[Path] = None,
    purchases_path_override: Optional[Path] = None,
) -> Dict[str, Any]:
    """Atomically promote a pending upgrade from `mechanical_plan.md` to `character_purchases.qmd`."""
    if plan_path_override and purchases_path_override:
        plan_path = plan_path_override
        purchases_path = purchases_path_override
    else:
        cm = CharacterManager()
        cinfo = cm.get_character(char_id)
        if not cinfo or not cinfo.get("exists"):
            raise ValueError(f"Unknown character portfolio: {char_id}")
        cfile = Path(cinfo["path"])
        char_dir = cfile.parent if cfile.is_file() else cfile
        plan_path = char_dir / "reference" / "mechanical_plan.md"
        purchases_path = char_dir / "core" / "character_purchases.qmd"

    if not plan_path.is_file():
        raise FileNotFoundError(f"Mechanical plan not found: {plan_path}")
    if not purchases_path.is_file():
        raise FileNotFoundError(f"Purchases ledger not found: {purchases_path}")

    plan_lines = plan_path.read_text(encoding="utf-8").splitlines()
    q_low = step_query.strip().lower()
    matches: List[Tuple[int, str]] = [
        (i, ln)
        for i, ln in enumerate(plan_lines)
        if q_low in ln.lower() and (ln.strip().startswith("|") or re.match(r"^\s*[-*+]\s+", ln))
    ]
    if not matches:
        raise ValueError(f"No pending table row or bullet matching '{step_query}' in {plan_path}.")

    line_idx, matched_line = matches[0]
    item_name = _clean_item_name(matched_line)
    inferred_cost, inferred_res = _extract_cost(matched_line)
    final_cost = price if price is not None else inferred_cost
    final_res = resource or inferred_res

    if final_cost is not None:
        snippet = f"* **{item_name}:** `{{python}} inc('{final_res}', -{final_cost})`"
    else:
        snippet = f"* **{item_name}:** *(promoted from mechanical_plan.md — add cost)*"
    if notes:
        snippet += f" *({notes})*"

    visual_check_needed = any(kw in f"{item_name} {matched_line}".lower() for kw in HARDWARE_KEYWORDS)

    rebuilt_yaml_path: Optional[str] = None
    if not dry_run:
        # Remove promoted line from mechanical_plan.md
        new_plan_lines = plan_lines[:line_idx] + plan_lines[line_idx + 1 :]
        plan_path.write_text("\n".join(new_plan_lines) + "\n", encoding="utf-8")

        # Append purchase entry to character_purchases.qmd
        existing_p = purchases_path.read_text(encoding="utf-8").rstrip("\n")
        purchases_path.write_text(f"{existing_p}\n{snippet}\n", encoding="utf-8")

        if rebuild_yaml and not (plan_path_override and purchases_path_override):
            try:
                from sr6core.character.compiler import rebuild_character_yaml
                rebuilt_yaml_path = str(rebuild_character_yaml(char_id))
            except Exception:
                rebuilt_yaml_path = None

    return {
        "char_id": char_id,
        "item_name": item_name,
        "matched_line": matched_line,
        "cost": final_cost,
        "resource": final_res,
        "purchase_snippet": snippet,
        "visual_anchor_check": visual_check_needed,
        "rebuilt_yaml": rebuilt_yaml_path,
        "dry_run": dry_run,
    }
