"""
Automated Roll20 Chat Log Roll & Spam Auditor for SR6 Core.

Parses `sessions/<mission>/roll20_chat_log.md`, extracts every roll executed by a
character's Roll20 sheet(s) (including split primary + virtual sheets like Étaín + Aisling),
verifies rolled dice pools against compiled Roll20 weapon/skill/macro baselines,
flags chat-spam lines (> 220 chars after the Hits block), and emits a ready-to-paste
Markdown audit table for `coaching_report.md`.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sr6core.character.manager import CharacterManager


def _load_expected_pools(repo_dir: Path) -> Tuple[List[str], Dict[str, int]]:
    """
    Load character sheet names and a normalized `{action_key: base_pool}` dictionary
    from `output/roll20/*_roll20.json` and `output/roll20/*_roll20_sync.json`.
    """
    roll20_dir = repo_dir / "output" / "roll20"
    sheet_names: List[str] = []
    expected: Dict[str, int] = {}

    if not roll20_dir.is_dir():
        return sheet_names, expected

    for jf in sorted(roll20_dir.glob("*_roll20.json")):
        try:
            payload = json.loads(jf.read_text(encoding="utf-8"))
        except Exception:
            continue
        sname = str(payload.get("streetName") or payload.get("name") or "").strip()
        if sname and sname not in sheet_names:
            sheet_names.append(sname)
        prefix = sname.lower()

        attr_map = {str(a["id"]).lower(): int(a.get("modifiedValue") or 0) for a in (payload.get("attributes") or [])}
        if "body" in attr_map:
            expected[f"{prefix}:body"] = attr_map["body"]
            expected[f"{prefix}:soak damage"] = attr_map["body"]
        if "edge" in attr_map:
            expected[f"{prefix}:edge"] = attr_map["edge"]

        for w in list(payload.get("longRangeWeapons") or []) + list(payload.get("closeCombatWeapons") or []):
            wname = str(w.get("name") or "").strip().lower()
            if wname:
                expected[f"{prefix}:{wname}"] = int(w.get("pool") or 0)

        for d in list(payload.get("drones") or []) + list(payload.get("vehicles") or []):
            p_val = int(d.get("pilot") or 0)
            s_val = int(d.get("sensor") or 0)
            d_bod = int(d.get("body") or 0)
            if d_bod > 0 and "ai" in str(payload.get("metaType") or "").lower() or "sprite" in str(payload.get("metaType") or "").lower():
                expected[f"{prefix}:body"] = d_bod
                expected[f"{prefix}:soak damage"] = d_bod
            for ak, attr_v in (
                ("clearsight", s_val),
                ("targeting", s_val),
                ("evasion", p_val),
                ("maneuvering", p_val),
                ("stealth", p_val),
            ):
                ar = int(d.get(ak) or 0)
                if ar > 0:
                    expected[f"{prefix}:{ak}"] = ar + attr_v

    for sf in sorted(roll20_dir.glob("*_roll20_sync.json")):
        try:
            sync = json.loads(sf.read_text(encoding="utf-8"))
        except Exception:
            continue
        sname = str(sync.get("character_name") or "").strip()
        if sname and sname not in sheet_names:
            sheet_names.append(sname)
        prefix = sname.lower()

        # Adjust drone autosoft pools by vehicle_pilot_mod / vehicle_sensor_mod
        v_list = sync.get("vehicles") or []
        if v_list:
            v0 = v_list[0]
            p_tot = int(v0.get("pilot_base") or 0) + int(v0.get("pilot_modifier") or 0)
            s_tot = int(v0.get("sensor_base") or 0) + int(v0.get("sensor_modifier") or 0)
            for ak, aval in (v0.get("autosofts") or {}).items():
                ak_low = str(ak).lower()
                base_a = s_tot if ak_low in ("clearsight", "targeting") else p_tot
                expected[f"{prefix}:{ak_low}"] = int(aval) + base_a

        for ab in sync.get("abilities") or []:
            act = str(ab.get("action") or "")
            m_base = re.search(r"\{\{base=([^}?]+)", act)
            m_pool = re.search(r"\{\{dicepool=\[\[\((\d+)\+", act)
            if m_base and m_pool:
                b_lbl = m_base.group(1).strip().strip(":").lower()
                expected[f"{prefix}:{b_lbl}"] = int(m_pool.group(1))
            # Also extract `?{...|Option (17d6),17|...}` choices without letting buffed variants overwrite passive keys
            for opt_lbl, opt_num in re.findall(r"([^|?{}]+?)\s*\(\d+d6[^)]*\),(\d+)", act):
                full_opt = opt_lbl.strip().lower()
                if full_opt:
                    expected[f"{prefix}:{full_opt}"] = int(opt_num)
                if "enlightened" not in full_opt and "full defense" not in full_opt:
                    clean_opt = opt_lbl.split("—")[0].strip().lower()
                    if clean_opt:
                        expected.setdefault(f"{prefix}:{clean_opt}", int(opt_num))

    return sheet_names, expected


def _match_expected_pool(sheet_actor: str, action_label: str, expected_map: Dict[str, int]) -> Optional[int]:
    """Fuzzy-match a Roll20 chat action label to an expected base pool."""
    prefix = sheet_actor.split("/")[0].strip().lower()
    act_low = action_label.strip().lower()

    # Exact prefix match
    if f"{prefix}:{act_low}" in expected_map:
        return expected_map[f"{prefix}:{act_low}"]

    # Strip `: SubAction` or `= Formula`
    head_colon = act_low.split(":")[0].strip()
    if f"{prefix}:{head_colon}" in expected_map:
        return expected_map[f"{prefix}:{head_colon}"]

    head_eq = act_low.split("=")[0].strip()
    if f"{prefix}:{head_eq}" in expected_map:
        return expected_map[f"{prefix}:{head_eq}"]

    head_plus = act_low.split("+")[0].strip()
    if f"{prefix}:{head_plus}" in expected_map:
        return expected_map[f"{prefix}:{head_plus}"]

    # Substring fallback for weapons (e.g. "Parashield DART Pistol")
    for k, val in expected_map.items():
        if not k.startswith(f"{prefix}:"):
            continue
        sub_k = k.split(":", 1)[1]
        if len(sub_k) >= 5 and (sub_k in act_low or act_low in sub_k):
            return val
    return None


def audit_roll20_chat_log(char_id: str, chat_log_path: str) -> Dict[str, Any]:
    """
    Parse a Roll20 chat log and verify every roll belonging to `char_id` against exported sheet pools.
    """
    cm = CharacterManager()
    all_chars = cm.discover_characters()
    resolved_key = next((k for k in all_chars if k.lower() == char_id.lower()), None)
    if not resolved_key:
        raise ValueError(f"Character '{char_id}' not found in portfolio.")

    cinfo = all_chars[resolved_key]
    repo_dir = Path(cinfo.get("repo_dir") or Path(cinfo["path"]).parent)
    log_file = Path(chat_log_path)
    if not log_file.exists():
        raise FileNotFoundError(f"Chat log not found: {chat_log_path}")

    sheet_names, expected_map = _load_expected_pools(repo_dir)
    if not sheet_names:
        ident = (cinfo.get("data") or {}).get("identity") or {}
        sheet_names = [str(ident.get("handle") or ident.get("name") or resolved_key)]

    actor_lows = {s.lower() for s in sheet_names}
    lines = log_file.read_text(encoding="utf-8").splitlines()

    roll_entries: List[Dict[str, Any]] = []
    spam_warnings: List[Dict[str, Any]] = []
    mismatches: List[Dict[str, Any]] = []

    line_re = re.compile(
        r"^\[(?P<ts>[^\]]+)\]\s*(?P<speaker>[^:]+):\s*\[ROLL\]\s*(?P<rest>.+)$"
    )

    for line_no, line in enumerate(lines, 1):
        m = line_re.match(line.strip())
        if not m:
            continue
        ts = m.group("ts").strip()
        speaker = m.group("speaker").strip()
        rest = m.group("rest").strip()

        # Skip raw `/roll` or initiative lines without `Dicepool:`
        if "Dicepool:" not in rest:
            continue

        parts = [p.strip() for p in rest.split("|") if p.strip()]
        if len(parts) < 2:
            continue

        actor_raw = parts[0]
        actor_base = actor_raw.split("/")[0].strip()
        if actor_base.lower() not in actor_lows and speaker.lower() not in actor_lows:
            continue

        action_lbl = parts[1]
        if "rerolling" in action_lbl.lower():
            continue

        m_dp = re.search(r"Dicepool:\s*\|?\s*(\d+)", rest)
        if not m_dp:
            continue
        rolled_pool = int(m_dp.group(1))

        m_hits = re.search(r"Hits:\s*(\d+)", rest)
        hits = int(m_hits.group(1)) if m_hits else 0

        m_mod = re.search(r"Modifier\s*(?:\|\s*)?\(\s*([+\-]?\d+)\s*\)", rest)
        mod_val = int(m_mod.group(1)) if m_mod else 0

        m_wnd = re.search(r"Wounds\s*(?:\|\s*)?\(\s*([+\-]?\d+)\s*\)", rest)
        wnd_val = int(m_wnd.group(1)) if m_wnd else 0

        m_edg = re.search(r"Edge\s*(?:\|\s*)?\(\s*([+\-]?\d+)\s*\)", rest)
        edg_val = int(m_edg.group(1)) if m_edg else 0

        trailing = rest.split("Hits:")[-1] if "Hits:" in rest else ""
        notes_len = len(trailing)
        is_spammy = notes_len > 220

        exp_base = _match_expected_pool(actor_base, action_lbl, expected_map)
        implied_base = rolled_pool - mod_val - wnd_val - edg_val

        if exp_base is not None:
            exp_total = exp_base + mod_val + wnd_val + edg_val
            delta = rolled_pool - exp_total
            status = "Exact Match" if delta == 0 else f"Delta {delta:+d} (Expected {exp_total}d6)"
        else:
            exp_total = None
            delta = 0
            status = "Unmapped / Ad-Hoc"

        rec = {
            "line": line_no,
            "timestamp": ts,
            "speaker": speaker,
            "sheet_actor": actor_base,
            "action": action_lbl,
            "rolled_pool": rolled_pool,
            "implied_base": implied_base,
            "modifier": mod_val,
            "wounds": wnd_val,
            "hits": hits,
            "expected_base": exp_base,
            "expected_total": exp_total,
            "delta": delta,
            "status": status,
            "trailing_chars": notes_len,
            "is_spammy": is_spammy,
        }
        roll_entries.append(rec)
        if is_spammy:
            spam_warnings.append(rec)
        if exp_base is not None and delta != 0:
            mismatches.append(rec)

    return {
        "char_id": resolved_key,
        "chat_log": str(log_file),
        "sheets_detected": sheet_names,
        "total_rolls": len(roll_entries),
        "exact_matches": sum(1 for r in roll_entries if r["status"] == "Exact Match"),
        "mismatch_count": len(mismatches),
        "spam_line_count": len(spam_warnings),
        "rolls": roll_entries,
        "mismatches": mismatches,
        "spam_warnings": spam_warnings,
    }


def format_roll_audit_markdown(audit: Dict[str, Any]) -> str:
    """Format `audit_roll20_chat_log` results as a Markdown Coaching Report Section 1 table."""
    lines = [
        f"## Roll20 VTT Roll & Chat Hygiene Audit (`{Path(audit['chat_log']).parent.name}`)",
        "",
        f"* **Total Character Rolls Audited:** `{audit['total_rolls']}` (`{audit['exact_matches']}` exact baseline matches, `{audit['mismatch_count']}` pool deltas, `{audit['spam_line_count']}` verbose lines `>220` chars)",
        "",
        "| Timestamp | Sheet | Action | Rolled Pool | Expected Pool | Hits | Status / Chat Hygiene |",
        "| :--- | :---: | :--- | :---: | :---: | :---: | :--- |",
    ]
    for r in audit["rolls"]:
        ts_short = r["timestamp"].split(" ")[-1]
        mod_s = f" (Mod {r['modifier']:+d})" if r["modifier"] else ""
        exp_s = f"`{r['expected_total']}d6` (`{r['expected_base']}` base{mod_s})" if r["expected_total"] is not None else "—"
        spam_s = f" ⚠️ `{r['trailing_chars']}c notes`" if r["is_spammy"] else ""
        lines.append(
            f"| `{ts_short}` | **{r['sheet_actor']}** | {r['action']} | `{r['rolled_pool']}d6` | {exp_s} | `{r['hits']}` | {r['status']}{spam_s} |"
        )
    return "\n".join(lines)
