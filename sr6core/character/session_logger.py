"""
Deterministic post-session logger (`uv run sr6 session log`).

Validates mission codes against the canonical registry, blocks duplicate runs
(unless `--allow-replay`), auto-detects the 2-SRM bi-monthly lifestyle rent cycle,
appends the canonical `{python} mission(...)` entry to `core/character_log.qmd`,
and runs a deep character audit.
"""

from __future__ import annotations

import datetime as _dt
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sr6core.character.audit import deep_audit_character
from sr6core.character.manager import CharacterManager
from sr6core.character.mission_match import audit_character_missions
from sr6core.character.mission_registry import get_mission_record, normalize_mission_code


def _format_dotted_code(raw_code: str) -> str:
    """Convert e.g. 'SRM 2081-09' or 'CMP_2083_01' -> 'SRM.2081.09'."""
    norm = normalize_mission_code(raw_code) or raw_code.strip()
    m = re.match(r"^(SRM|CMP|PM|SMH)[_\-\s.]?(\d{4})[_\-\s.]?(\d{1,2}[A-Z]?)$", norm, re.IGNORECASE)
    if m:
        prefix = m.group(1).upper()
        year = m.group(2)
        num = m.group(3).zfill(2) if m.group(3).isdigit() else m.group(3).upper()
        return f"{prefix}.{year}.{num}"
    return norm.replace(" ", ".").replace("-", ".").replace("_", ".")


def _parse_favors(raw_favors: Optional[str]) -> List[Tuple[str, int]]:
    """Parse comma-separated 'Name:+2,Other:+1' into `(name, fp)` pairs."""
    if not raw_favors:
        return []
    out: List[Tuple[str, int]] = []
    for chunk in raw_favors.split(","):
        item = chunk.strip()
        if not item:
            continue
        if ":" in item:
            name, val = item.rsplit(":", 1)
            out.append((name.strip(), int(val.strip().lstrip("+"))))
        else:
            out.append((item, 1))
    return out


def log_session_entry(
    char_id: str,
    mission_code: str,
    karma: int,
    nuyen: int,
    date_str: Optional[str] = None,
    gm: Optional[str] = None,
    difficulty: str = "Veteran",
    rep: Optional[int] = None,
    gm_credit: bool = False,
    favors: Optional[str] = None,
    notes: Optional[str] = None,
    lifestyle_name: str = "Low",
    lifestyle_cost: int = 2000,
    allow_replay: bool = False,
    dry_run: bool = False,
    log_path_override: Optional[Path] = None,
) -> Dict[str, Any]:
    """Build and optionally append a canonical `{python} mission(...)` entry to `character_log.qmd`."""
    dotted_code = _format_dotted_code(mission_code)
    rec = get_mission_record(mission_code)
    is_srm = dotted_code.upper().startswith("SRM.")
    run_date = date_str or _dt.date.today().isoformat()

    if log_path_override is not None:
        log_path = log_path_override
        prior_srm_count = len(re.findall(r'mission\(\s*["\']SRM\.', log_path.read_text(encoding="utf-8"))) if log_path.is_file() else 0
        duplicate = False
        if log_path.is_file():
            existing = log_path.read_text(encoding="utf-8")
            duplicate = bool(re.search(rf'mission\(\s*["\']{re.escape(dotted_code)}["\']', existing, re.IGNORECASE))
    else:
        cm = CharacterManager()
        cinfo = cm.get_character(char_id)
        if not cinfo or not cinfo.get("exists"):
            raise ValueError(f"Unknown character portfolio: {char_id}")
        cfile = Path(cinfo["path"])
        char_dir = cfile.parent if cfile.is_file() else cfile
        log_path = char_dir / "core" / "character_log.qmd"
        m_audit = audit_character_missions(char_id)
        prior_srm_count = int(m_audit.get("srm_count", 0))
        duplicate = False
        if log_path.is_file():
            existing = log_path.read_text(encoding="utf-8")
            duplicate = bool(re.search(rf'mission\(\s*["\']{re.escape(dotted_code)}["\']', existing, re.IGNORECASE))

    if duplicate and not allow_replay:
        raise ValueError(f"Mission '{dotted_code}' is already logged in {log_path}. Pass --allow-replay to override.")

    new_srm_num = prior_srm_count + (1 if is_srm else 0)
    rent_due = is_srm and (new_srm_num % 2 == 0)

    args_parts = [f'"{dotted_code}"', f'date="{run_date}"', f"karma={karma}", f"nuyen={nuyen}"]
    if rep is not None:
        args_parts.append(f"rep={rep}")
    if gm:
        args_parts.append(f'gm="{gm}"')
    if difficulty:
        args_parts.append(f'difficulty="{difficulty}"')

    lines: List[str] = ["", "---", "", f'`{{python}} mission({", ".join(args_parts)})`', ""]
    if gm_credit:
        lines.append("* **Note:** GM Credit")
    if notes:
        lines.append(f"* **Summary:** {notes}")

    parsed_favors = _parse_favors(favors)
    if parsed_favors:
        lines.append("* **Contacts:**")
        for cname, fp in parsed_favors:
            lines.append(f'  * `{{python}} contact("{cname}", fp={fp})`')

    if rent_due:
        month_num = new_srm_num // 2
        lines.append(f"* **Monthly Expenses & Downtime (SRM #{new_srm_num} / Month {month_num} Ends):**")
        lines.append(f'  * *Monthly Expenses:* `{{python}} lifestyle("{lifestyle_name}", cost={lifestyle_cost})`')
    else:
        downtime_txt = "1 Major, 1 Minor" if is_srm else "2 Minor Actions"
        lines.append(f"* **Downtime Actions ({downtime_txt}):**")
        lines.append("  * *(Log downtime expenditures in `character_purchases.qmd` or via `sr6 char promote`.)*")

    block = "\n".join(lines) + "\n"

    audit_summary: Optional[Dict[str, Any]] = None
    if not dry_run:
        if not log_path.is_file():
            raise FileNotFoundError(f"Character log not found: {log_path}")
        with log_path.open("a", encoding="utf-8") as f:
            f.write(block)
        if log_path_override is None:
            try:
                audit_summary = deep_audit_character(char_id)
            except Exception as exc:
                audit_summary = {"valid": False, "warnings": [str(exc)]}

    return {
        "char_id": char_id,
        "mission_code": dotted_code,
        "mission_title": rec.get("title") if rec else None,
        "log_path": str(log_path),
        "rent_due": rent_due,
        "srm_number": new_srm_num if is_srm else prior_srm_count,
        "dry_run": dry_run,
        "block": block,
        "audit": audit_summary,
    }
