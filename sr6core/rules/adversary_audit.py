"""
Three-Tier Verification & Audit Engine for Adversaries, Bestiary Entries, Contacts,
and Cast of Shadows NPCs.

Tier 1 (Deterministic): Pydantic schema validation, SR6 derived-stat math checks
    (Condition Monitor, Initiative, Defense Rating, Essence/Augs, Magic/Spells),
    Roll20 skill mapping, routing metadata, and Roll20 Genesis JSON round-trip checks.
Tier 2 (Batch): Duplicate/collision detection and expected-count coverage checks.
Tier 3 (LLM Spot Auditor): Optional Gemini structured-output cross-check comparing
    extracted `NPCStatBlock` JSON against raw source PDF/DOCX text snippets.
"""

from __future__ import annotations

import math
import os
import random
import re
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

from pydantic import BaseModel, Field

from sr6core.character.model import NPCStatBlock
from sr6core.publishing.roll20_json import ROLL20_ACTIVE_SKILLS, build_npc_roll20_payload


Severity = Literal["error", "warning", "info"]


class AuditIssue(BaseModel):
    field: str
    severity: Severity
    message: str
    expected: Optional[str] = None
    actual: Optional[str] = None


class EntityAuditResult(BaseModel):
    entity_id: Optional[str] = None
    name: str
    passed: bool
    issues: List[AuditIssue] = Field(default_factory=list)


class SpotAuditDiscrepancy(BaseModel):
    field: str
    severity: Severity = "warning"
    expected_from_source: str
    extracted_value: str
    explanation: str


class SpotAuditReport(BaseModel):
    name: str
    passed: bool
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)
    discrepancies: List[SpotAuditDiscrepancy] = Field(default_factory=list)


def _parse_base_initiative(init_str: str) -> Optional[int]:
    """Extract base initiative number from '10 + 3D6', '10/3', or '6 + 1D6'."""
    if not init_str:
        return None
    m = re.match(r"^\s*(\d+)\s*(?:\+|/)", init_str)
    return int(m.group(1)) if m else None


def audit_npc_statblock(npc: NPCStatBlock, check_roll20_roundtrip: bool = True) -> EntityAuditResult:
    """
    Run Tier 1 deterministic SR6 rules, completeness, and Roll20 export checks on an `NPCStatBlock`.
    """
    issues: List[AuditIssue] = []

    attrs = npc.attributes
    aug = npc.augmented_attributes or {}
    eff_body = aug.get("body", attrs.body)
    eff_rea = aug.get("reaction", attrs.reaction)
    eff_int = aug.get("intuition", attrs.intuition)
    eff_wil = aug.get("willpower", attrs.willpower)

    is_non_metahuman = npc.entity_kind in ("spirit", "vehicle_drone")

    # 1. Name & routing metadata
    if not npc.name.strip():
        issues.append(AuditIssue(field="name", severity="error", message="NPC name is empty."))

    if npc.source_type in ("bestiary", "cast_of_shadows", "contact"):
        if not npc.season:
            issues.append(
                AuditIssue(
                    field="season",
                    severity="warning",
                    message=f"source_type='{npc.source_type}' is missing season tag (e.g. '2081' or '2083').",
                )
            )
        if not npc.folder_path and not (npc.category or npc.location or npc.mission_code):
            issues.append(
                AuditIssue(
                    field="folder_path",
                    severity="warning",
                    message="Missing folder_path and category/location/mission_code for Roll20 routing.",
                )
            )

    # 2. SR6 Derived Stat Checks (skip for vehicles/drones & spirits which use alternate formulas)
    if not is_non_metahuman:
        min_phys_cm = 8 + math.ceil(eff_body / 2)
        phys_cm = (npc.condition_monitor or {}).get("physical")
        if phys_cm is not None and phys_cm < min_phys_cm:
            issues.append(
                AuditIssue(
                    field="condition_monitor.physical",
                    severity="warning",
                    message="Physical Condition Monitor is lower than SR6 base formula (8 + ceil(Body/2)).",
                    expected=f">={min_phys_cm}",
                    actual=str(phys_cm),
                )
            )

        min_stun_cm = 8 + math.ceil(eff_wil / 2)
        stun_cm = (npc.condition_monitor or {}).get("stun")
        if stun_cm is not None and stun_cm > 0 and stun_cm < min_stun_cm:
            issues.append(
                AuditIssue(
                    field="condition_monitor.stun",
                    severity="warning",
                    message="Stun Condition Monitor is lower than SR6 base formula (8 + ceil(Willpower/2)).",
                    expected=f">={min_stun_cm}",
                    actual=str(stun_cm),
                )
            )

        if npc.defense_rating < eff_body:
            issues.append(
                AuditIssue(
                    field="defense_rating",
                    severity="warning",
                    message="Defense Rating is lower than effective Body.",
                    expected=f">={eff_body}",
                    actual=str(npc.defense_rating),
                )
            )
        if npc.defense_rating > 40:
            issues.append(
                AuditIssue(
                    field="defense_rating",
                    severity="error",
                    message="Defense Rating exceeds plausible SR6 maximum (40) — check for string concatenation bug (e.g. '10'+'7'='107').",
                    expected="<=40",
                    actual=str(npc.defense_rating),
                )
            )

        base_init = _parse_base_initiative(npc.initiative)
        expected_init = eff_rea + eff_int
        if base_init is not None and abs(base_init - expected_init) > 0:
            issues.append(
                AuditIssue(
                    field="initiative",
                    severity="warning",
                    message="Base Initiative does not match effective Reaction + Intuition.",
                    expected=str(expected_init),
                    actual=str(base_init),
                )
            )

        # Essence vs Augmentations check
        if npc.augmentations and npc.essence is not None and npc.essence >= 6.0:
            issues.append(
                AuditIssue(
                    field="essence",
                    severity="warning",
                    message="NPC has augmentations listed but Essence is still 6.0 (possible parse drop).",
                    expected="<6.0",
                    actual=str(npc.essence),
                )
            )

    # 3. Awakened / Emerged consistency
    eff_magic = npc.magic if npc.magic is not None else (attrs.magic or 0)
    if (npc.spells or npc.adept_powers) and eff_magic <= 0:
        issues.append(
            AuditIssue(
                field="magic",
                severity="error",
                message="NPC has spells or adept powers but Magic rating is 0/missing.",
                expected=">0",
                actual=str(eff_magic),
            )
        )

    eff_res = npc.resonance if npc.resonance is not None else (attrs.resonance or 0)
    if npc.complex_forms and eff_res <= 0:
        issues.append(
            AuditIssue(
                field="resonance",
                severity="error",
                message="NPC has complex forms but Resonance rating is 0/missing.",
                expected=">0",
                actual=str(eff_res),
            )
        )

    # 4. Skill name mapping check (catches OCR typos like 'Fireams')
    for sk_name in (npc.skills or {}).keys():
        base_label = re.sub(r"\s*\([^)]*\)", "", str(sk_name)).strip().lower()
        if base_label not in ROLL20_ACTIVE_SKILLS and not base_label.startswith("exotic"):
            issues.append(
                AuditIssue(
                    field=f"skills.{sk_name}",
                    severity="warning",
                    message=f"Skill '{sk_name}' is not a canonical SR6 active skill (check for OCR typo).",
                )
            )

    # 5. Roll20 Genesis JSON export invariant check
    if check_roll20_roundtrip:
        try:
            payload = build_npc_roll20_payload(npc)
            attr_ids = {a["id"] for a in payload.get("attributes", [])}
            required_attrs = {"BODY", "AGILITY", "REACTION", "STRENGTH", "WILLPOWER", "LOGIC", "INTUITION", "CHARISMA", "EDGE"}
            missing_attrs = required_attrs - attr_ids
            if missing_attrs:
                issues.append(
                    AuditIssue(
                        field="roll20.attributes",
                        severity="error",
                        message=f"Roll20 payload missing core attributes: {sorted(missing_attrs)}",
                    )
                )
            exported_weapons = len(payload.get("longRangeWeapons", [])) + len(payload.get("closeCombatWeapons", []))
            if exported_weapons != len(npc.weapons):
                issues.append(
                    AuditIssue(
                        field="roll20.weapons",
                        severity="error",
                        message="Roll20 exported weapon count does not match NPCStatBlock.weapons count.",
                        expected=str(len(npc.weapons)),
                        actual=str(exported_weapons),
                    )
                )
        except Exception as e:
            issues.append(
                AuditIssue(
                    field="roll20",
                    severity="error",
                    message=f"Roll20 payload export failed: {e}",
                )
            )

    has_errors = any(i.severity == "error" for i in issues)
    return EntityAuditResult(
        entity_id=npc.id,
        name=npc.name,
        passed=not has_errors,
        issues=issues,
    )


def audit_roll20_overrides(name: str, overrides: Dict[str, Any]) -> List[AuditIssue]:
    """
    CI guard for Roll20 Grunt/Vehicle/Spirit override dicts: catches string-concatenation
    glitches (e.g. DR='107'), doubled weapon pools, mismatched initiative_dice_mod,
    missing vehicle speed_max, and ')' characters that Roll20 mangles into '*'.
    """
    issues: List[AuditIssue] = []

    if ")" in name:
        issues.append(
            AuditIssue(
                field="name",
                severity="error",
                message="Name contains ')' which Roll20 sanitizes into '*'; use square brackets '[...]' instead.",
                actual=name,
            )
        )

    sheet_type = str(overrides.get("sheet_type") or "grunt")
    if sheet_type not in ("grunt", "vehicle", "spirit", "host", "sprite", "gm_helper"):
        issues.append(
            AuditIssue(
                field="sheet_type",
                severity="error",
                message="Invalid non-PC Roll20 sheet_type.",
                expected="grunt|vehicle|spirit|host|sprite|gm_helper",
                actual=sheet_type,
            )
        )

    if sheet_type == "host":
        try:
            hr = int(overrides.get("host_rating", 0))
            if not (1 <= hr <= 12):
                issues.append(AuditIssue(field="host_rating", severity="error", message="Host rating out of bounds (1..12).", expected="1..12", actual=str(hr)))
        except (TypeError, ValueError):
            issues.append(AuditIssue(field="host_rating", severity="error", message="Non-numeric host_rating."))
    elif sheet_type == "sprite":
        try:
            lvl = int(overrides.get("level", 0))
            if not (1 <= lvl <= 12):
                issues.append(AuditIssue(field="level", severity="error", message="Sprite level out of bounds (1..12).", expected="1..12", actual=str(lvl)))
        except (TypeError, ValueError):
            issues.append(AuditIssue(field="level", severity="error", message="Non-numeric sprite level."))
    elif sheet_type != "gm_helper":
        try:
            dr = int(overrides.get("defense_rating", 0))
            max_dr = 100 if sheet_type == "vehicle" else 40
            if not (1 <= dr <= max_dr):
                issues.append(
                    AuditIssue(
                        field="defense_rating",
                        severity="error",
                        message=f"Roll20 defense_rating out of plausible SR6 bounds (1..{max_dr}).",
                        expected=f"1..{max_dr}",
                        actual=str(dr),
                    )
                )
        except (TypeError, ValueError):
            issues.append(AuditIssue(field="defense_rating", severity="error", message="Non-numeric defense_rating.", actual=str(overrides.get("defense_rating"))))

        try:
            init_dice = int(overrides.get("initiative_dice", 1))
            init_mod = int(overrides.get("initiative_dice_mod", 0))
            if not (1 <= init_dice <= 5):
                issues.append(AuditIssue(field="initiative_dice", severity="error", message="initiative_dice out of bounds (1..5).", expected="1..5", actual=str(init_dice)))
            expected_mod = (init_dice - 4) if sheet_type == "vehicle" else max(0, init_dice - 1)
            if init_mod != expected_mod:
                issues.append(
                    AuditIssue(
                        field="initiative_dice_mod",
                        severity="error",
                        message="initiative_dice_mod must match upstream Shadowrun6thEdition.html base (vehicle: dice - 4; grunt/spirit: dice - 1).",
                        expected=str(expected_mod),
                        actual=str(init_mod),
                    )
                )
        except (TypeError, ValueError):
            issues.append(AuditIssue(field="initiative_dice", severity="error", message="Non-numeric initiative_dice/mod."))

    for wname, pool_raw in (overrides.get("weapon_pools") or {}).items():
        try:
            p = int(pool_raw)
            if not (1 <= p <= 35):
                issues.append(
                    AuditIssue(
                        field=f"weapon_pools.{wname}",
                        severity="error",
                        message="Weapon dicepool out of plausible SR6 bounds (1..35) — check for doubling.",
                        expected="1..35",
                        actual=str(p),
                    )
                )
        except (TypeError, ValueError):
            issues.append(AuditIssue(field=f"weapon_pools.{wname}", severity="error", message="Non-numeric weapon pool.", actual=str(pool_raw)))

    if overrides.get("sheet_type") == "vehicle":
        try:
            spd = int(overrides.get("speed_max") or overrides.get("speed") or 0)
            if not (10 <= spd <= 600):
                issues.append(AuditIssue(field="speed_max", severity="error", message="Vehicle speed_max out of plausible bounds (10..600).", expected="10..600", actual=str(spd)))
        except (TypeError, ValueError):
            issues.append(AuditIssue(field="speed_max", severity="error", message="Non-numeric vehicle speed_max."))
        if str(overrides.get("major_actions", "")) != "1" or str(overrides.get("minor_actions", "")) != "5":
            issues.append(
                AuditIssue(
                    field="vehicle.actions",
                    severity="error",
                    message="Vehicle/Drone autopilot actions must be A1 I5 (major_actions='1', minor_actions='5').",
                    expected="A1 I5",
                    actual=f"A{overrides.get('major_actions')} I{overrides.get('minor_actions')}",
                )
            )

        if str(overrides.get("seating", "0")) not in ("0", "", "-") and overrides.get("flag_drone") == "drone":
            issues.append(
                AuditIssue(
                    field="vehicle.flag_drone",
                    severity="error",
                    message="Vehicle with non-zero seating cannot be classified as a drone (flag_drone='drone').",
                    expected="flag_drone=''",
                    actual=f"seating={overrides.get('seating')}, flag_drone=drone",
                )
            )

    if str(overrides.get("stats_toggle", "")) != "0":
        issues.append(
            AuditIssue(
                field="stats_toggle",
                severity="error",
                message="stats_toggle must be '0' so Roll20 sheets open with the settings panel closed.",
                expected="0",
                actual=str(overrides.get("stats_toggle")),
            )
        )

    if overrides.get("sheet_type") == "grunt" and "pr" in overrides:
        try:
            pr_val = int(overrides.get("pr", 0))
            if not (0 <= pr_val <= 10):
                issues.append(AuditIssue(field="pr", severity="error", message="Grunt pr out of bounds (0..10).", expected="0..10", actual=str(pr_val)))
        except (TypeError, ValueError):
            issues.append(AuditIssue(field="pr", severity="error", message="Non-numeric grunt pr.", actual=str(overrides.get("pr"))))

    if overrides.get("flag_matrix") == "matrix":
        for mk in ("attack", "sleaze", "data_processing", "firewall", "matrix_attack_rating", "matrix_defense_rating", "hot_sim_initiative_base", "hot_sim_initiative_dice"):
            raw_m = overrides.get(mk)
            if raw_m is None or str(raw_m).strip() == "":
                issues.append(AuditIssue(field=f"matrix.{mk}", severity="error", message=f"Matrix-enabled sheet missing {mk}."))
            else:
                try:
                    mv = int(raw_m)
                    if mv < 0 or mv > 30:
                        issues.append(AuditIssue(field=f"matrix.{mk}", severity="error", message=f"Matrix field {mk} out of bounds (0..30).", expected="0..30", actual=str(mv)))
                except (TypeError, ValueError):
                    issues.append(AuditIssue(field=f"matrix.{mk}", severity="error", message=f"Non-numeric Matrix field {mk}.", actual=str(raw_m)))

        gear_low = str(overrides.get("gear") or "").lower()
        if "rcc" in gear_low or "cyberjack" in gear_low:
            try:
                if int(overrides.get("data_processing", 0)) < 4 or int(overrides.get("firewall", 0)) < 4:
                    issues.append(
                        AuditIssue(
                            field="matrix.df_fallback",
                            severity="error",
                            message="Character with RCC/Cyberjack has D/F < 4 (likely failed to parse augmented D/F like '6(7)/5').",
                            expected="DP>=4, FW>=4",
                            actual=f"{overrides.get('data_processing')}/{overrides.get('firewall')}",
                        )
                    )
            except (TypeError, ValueError):
                pass
        try:
            hd = int(overrides.get("hot_sim_initiative_dice", 0))
            if not (1 <= hd <= 5):
                issues.append(AuditIssue(field="matrix.hot_sim_initiative_dice", severity="error", message="hot_sim_initiative_dice out of bounds (1..5).", expected="1..5", actual=str(hd)))
        except (TypeError, ValueError):
            pass
    if overrides.get("flag_special") == "magic":
        if not overrides.get("astral_initiative_dice") or int(overrides.get("astral_initiative_dice", 0)) < 2:
            issues.append(AuditIssue(field="astral_initiative_dice", severity="error", message="Awakened character missing astral_initiative_dice.", expected=">=2", actual=str(overrides.get("astral_initiative_dice"))))
        if overrides.get("spells_list") and not overrides.get("spell_drain_attribute_2"):
            issues.append(AuditIssue(field="spell_drain_attribute_2", severity="error", message="Spellcaster missing spell_drain_attribute_2."))
        for sp in (overrides.get("spells_list") or []):
            if "to cast[" in str(sp).lower() or "drain[" in str(sp).lower():
                issues.append(AuditIssue(field="spells_list", severity="error", message="Spell name contains unstripped 'To Cast[...]' / 'Drain[...]' PDF header.", actual=str(sp)))

    return issues


def audit_roll20_bundle_entry(entry: Dict[str, Any]) -> List[AuditIssue]:
    """
    Full Layer-1 CI audit for a compiled Roll20 bundle entry:
    - All `audit_roll20_overrides` checks
    - Skill integrity (non-empty names, ratings 1..15)
    - Weapon parity (every payload weapon has a valid pool)
    - HTML GM Notes structural integrity (uniform table column counts, Force-scaling formulas)
    - Token Action macro presence
    """
    name = str(entry.get("name") or "Unnamed")
    ov = entry.get("roll20_grunt_overrides") or {}
    payload = entry.get("roll20_payload") or {}
    gmnotes = str(entry.get("roll20_gmnotes_html") or "")
    abilities = entry.get("roll20_abilities") or []

    issues = audit_roll20_overrides(name, ov)

    # Skills integrity
    for sk in payload.get("skills") or []:
        sname = str(sk.get("name") or "").strip()
        if not sname:
            issues.append(AuditIssue(field="payload.skills", severity="error", message="Skill entry missing name."))
        elif re.search(r"[\d:]", sname) or "engeneer" in sname.lower() or "metamagic" in sname.lower() or "initiate" in sname.lower():
            issues.append(AuditIssue(field=f"payload.skills.{sname}", severity="error", message="Skill name contains unparsed digits/colons or PDF typo.", actual=sname))
        try:
            r = int(sk.get("rating", 0))
            if not (1 <= r <= 15):
                issues.append(AuditIssue(field=f"payload.skills.{sname}", severity="error", message="Skill rating out of bounds (1..15).", expected="1..15", actual=str(r)))
        except (TypeError, ValueError):
            issues.append(AuditIssue(field=f"payload.skills.{sname}", severity="error", message="Non-numeric skill rating.", actual=str(sk.get("rating"))))

    # Weapons parity
    weapons = [*(payload.get("longRangeWeapons") or []), *(payload.get("closeCombatWeapons") or [])]
    wpools_lower = {str(k).strip().lower(): v for k, v in (ov.get("weapon_pools") or {}).items()}
    if ov.get("sheet_type") != "vehicle":
        for w in weapons:
            wname = str(w.get("name") or "").strip()
            if not wname:
                issues.append(AuditIssue(field="payload.weapons", severity="error", message="Weapon entry missing name."))
            elif wname.startswith("[") or "(F/" in wname:
                issues.append(AuditIssue(field=f"payload.weapons.{wname}", severity="error", message="Weapon name contains unparsed bracketed/Force formula.", actual=wname))
            elif wname.lower() not in wpools_lower:
                issues.append(AuditIssue(field=f"weapon_pools.{wname}", severity="error", message="Weapon in payload missing from roll20_grunt_overrides.weapon_pools."))
            w_ar = str(w.get("attackRating") or "")
            if any(c.isalpha() for c in w_ar):
                issues.append(AuditIssue(field=f"payload.weapons.{wname}.attackRating", severity="error", message="Weapon attackRating contains alphabetic characters (swallowed trailing note).", actual=w_ar))
            wdesc = str(w.get("description") or "")
            if re.search(r"(?:\d+|[-—])\s*/\s*(?:\d+|[-—])\s*/\s*(?:\d+|[-—])", wdesc):
                issues.append(AuditIssue(field=f"payload.weapons.{wname}.description", severity="error", message="Attack Rating leaked into weapon description/notes.", actual=wdesc[:80]))

    # Spellcasting pool & enriched spell details parity
    if ov.get("spells_list"):
        try:
            sp_pool = int(ov.get("spell_pool", 0))
            if not (1 <= sp_pool <= 30):
                issues.append(AuditIssue(field="spell_pool", severity="error", message="Spellcaster missing valid spell_pool (1..30).", expected="1..30", actual=str(ov.get("spell_pool"))))
        except (TypeError, ValueError):
            issues.append(AuditIssue(field="spell_pool", severity="error", message="Non-numeric spell_pool.", actual=str(ov.get("spell_pool"))))
        sp_details = ov.get("spells_details") or []
        if len(sp_details) < len(ov.get("spells_list") or []):
            issues.append(AuditIssue(field="spells_details", severity="error", message="spells_details count does not match spells_list.", expected=str(len(ov.get("spells_list") or [])), actual=str(len(sp_details))))
        for sd in sp_details:
            if not sd.get("drain") or not str(sd.get("drain")).isdigit():
                issues.append(AuditIssue(field=f"spells_details.{sd.get('name')}.drain", severity="error", message="Spell missing numeric Drain value.", actual=str(sd.get("drain"))))
            notes_s = str(sd.get("notes") or "").strip()
            if not notes_s or len(notes_s) < 20:
                issues.append(AuditIssue(field=f"spells_details.{sd.get('name')}.notes", severity="error", message="Spell missing valid description/notes.", actual=notes_s))
            elif notes_s[0].islower() or any(bad in notes_s for bad in ("Welcome to", "Kumiho", "Terms and conditions", "For more information", "Illusion spells might be")):
                issues.append(AuditIssue(field=f"spells_details.{sd.get('name')}.notes", severity="error", message="Spell description contains PDF-bleed retrieval artifact.", actual=notes_s[:80]))

    # HTML GM Notes table column parity & Force scaling formulas
    if gmnotes:
        tables = re.findall(r"<table\b[^>]*>(.*?)</table>", gmnotes, flags=re.IGNORECASE | re.DOTALL)
        for idx, tbl in enumerate(tables):
            rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", tbl, flags=re.IGNORECASE | re.DOTALL)
            col_counts = [len(re.findall(r"<(?:th|td)\b", r, flags=re.IGNORECASE)) for r in rows]
            if col_counts and len(set(col_counts)) > 1:
                issues.append(
                    AuditIssue(
                        field=f"gmnotes_html.table_{idx}",
                        severity="error",
                        message="HTML table in gmnotes_html has inconsistent column counts across rows.",
                        expected=f"uniform ({col_counts[0]} cols)",
                        actual=str(col_counts),
                    )
                )
            # Check for split/unbalanced header parentheses (e.g. 'Security Guard (PR' | '3)')
            headers = [re.sub(r"<[^>]+>", "", h).strip() for h in re.findall(r"<th\b[^>]*>(.*?)</th>", tbl, flags=re.IGNORECASE | re.DOTALL)]
            for h in headers:
                if h.count("(") != h.count(")"):
                    issues.append(
                        AuditIssue(
                            field=f"gmnotes_html.table_{idx}.header",
                            severity="error",
                            message="HTML table header has unbalanced parentheses (likely split PDF column header).",
                            actual=h,
                        )
                    )
        if "Control-Mode Rigging Table" in gmnotes:
            rig_part = gmnotes.split("Control-Mode Rigging Table", 1)[1].split("</table>", 1)[0]
            for req_lbl in ("DR P/M", "I/ID", "Actions", "Piloting", "Perception", "Defense", "Stealth", "Gunnery"):
                if f"<strong>{req_lbl}</strong>" not in rig_part:
                    issues.append(
                        AuditIssue(
                            field=f"gmnotes_html.rigging_row.{req_lbl}",
                            severity="error",
                            message=f"Control-Mode Rigging Table missing row label '<strong>{req_lbl}</strong>' (likely column shift).",
                            expected=req_lbl,
                        )
                    )
        notes_str = str(ov.get("notes") or "")
        if "Force Scaling" in notes_str:
            for token in ("(F/2)", "(F/4)"):
                if token not in gmnotes:
                    issues.append(
                        AuditIssue(
                            field="gmnotes_html.force_scaling",
                            severity="error",
                            message=f"Force-scaled entity missing '{token}' formula in gmnotes_html.",
                            expected=token,
                        )
                    )
        if "[f]" in name.lower() and "F (" not in gmnotes:
            issues.append(
                AuditIssue(
                    field="gmnotes_html.force_attrs",
                    severity="error",
                    message="Force-scaled [F] entity must annotate Force ('F (...)') in its gmnotes_html attribute table.",
                    expected="F (...)",
                )
            )
        if name.lower().startswith("civilian"):
            for subtype in ("Wage Slave Details:", "Tradesperson:", "Street Doc Details:"):
                if subtype not in notes_str:
                    issues.append(
                        AuditIssue(
                            field="notes.civilian_subtypes",
                            severity="error",
                            message=f"Civilian notes missing sub-archetype label '{subtype}'.",
                            expected=subtype,
                        )
                    )
        for m_label in (ov.get("alternate_modes_table") or {}).keys():
            if f"<strong>{m_label}</strong>" not in gmnotes:
                issues.append(
                    AuditIssue(
                        field=f"gmnotes_html.alt_mode.{m_label}",
                        severity="error",
                        message=f"Bio & Info GM Notes 2nd table missing alternate mode row '<strong>{m_label}</strong>'.",
                        expected=m_label,
                    )
                )

    if not abilities:
        issues.append(AuditIssue(field="roll20_abilities", severity="error", message="Compiled entry has no Token Action macros."))
    elif ov.get("sheet_type") not in ("vehicle", "host", "sprite", "gm_helper"):
        # Verify weapon Token Action macros match weapon_pools exactly
        ab_by_name = {str(a.get("name") or "").strip().lower(): str(a.get("action") or "") for a in abilities}
        for w in weapons:
            wname = str(w.get("name") or "").strip()
            wpool = str(wpools_lower.get(wname.lower(), ""))
            if not wname or not wpool:
                continue
            for ab_k, ab_act in ab_by_name.items():
                if f"{{{{base={wname}}}}}" in ab_act and "d6>5" in ab_act:
                    if f"[[({wpool}+" not in ab_act and f"[[{wpool}d6>5]]" not in ab_act:
                        issues.append(
                            AuditIssue(
                                field=f"roll20_abilities.{wname}",
                                severity="error",
                                message="Weapon Token Action macro dice pool does not match weapon_pools.",
                                expected=f"[[({wpool}+...",
                                actual=ab_act[:120],
                            )
                        )
                    break

    # Token specification parity (if present on bundle entry)
    tok = entry.get("roll20_token_spec")
    if isinstance(tok, dict):
        fp = tok.get("footprint_meters")
        if not (isinstance(fp, list) and len(fp) == 2 and all(isinstance(x, (int, float)) and 0.3 <= x <= 30.0 for x in fp)):
            issues.append(AuditIssue(field="roll20_token_spec.footprint_meters", severity="error", message="Invalid metric token footprint.", actual=str(fp)))
        if tok.get("vision_mode") not in ("normal", "lowlight", "thermo", "astral"):
            issues.append(AuditIssue(field="roll20_token_spec.vision_mode", severity="error", message="Invalid token UDL vision_mode.", actual=str(tok.get("vision_mode"))))
        if bool(tok.get("link_bars")) != bool(tok.get("is_unique")) and ov.get("sheet_type") != "host":
            issues.append(
                AuditIssue(
                    field="roll20_token_spec.link_bars",
                    severity="error",
                    message="Mook tokens must have unlinked HP bars (link_bars=False); unique named NPCs must link bars (link_bars=True).",
                    expected=str(bool(tok.get("is_unique"))),
                    actual=str(bool(tok.get("link_bars"))),
                )
            )

    return issues


def audit_batch(
    npcs: Sequence[NPCStatBlock],
    expected_min_count: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Run Tier 1 + Tier 2 batch verification across a collection of extracted `NPCStatBlock` entries.
    Checks individual statblocks, duplicate names within (season, source_type), and coverage count.
    """
    results = [audit_npc_statblock(n) for n in npcs]
    batch_issues: List[AuditIssue] = []

    if expected_min_count is not None and len(npcs) < expected_min_count:
        batch_issues.append(
            AuditIssue(
                field="batch.count",
                severity="error",
                message="Extracted entry count is below expected minimum (possible skipped pages/columns).",
                expected=f">={expected_min_count}",
                actual=str(len(npcs)),
            )
        )

    seen: Dict[Tuple[Optional[str], str, str], int] = {}
    for n in npcs:
        key = (n.season, n.source_type, n.name.strip().lower())
        seen[key] = seen.get(key, 0) + 1
    for (season, stype, lname), count in seen.items():
        if count > 1:
            batch_issues.append(
                AuditIssue(
                    field="batch.duplicates",
                    severity="warning",
                    message=f"Duplicate entry '{lname}' appears {count} times in ({season}, {stype}).",
                )
            )

    error_count = sum(len([i for i in r.issues if i.severity == "error"]) for r in results) + len(
        [i for i in batch_issues if i.severity == "error"]
    )
    warning_count = sum(len([i for i in r.issues if i.severity == "warning"]) for r in results) + len(
        [i for i in batch_issues if i.severity == "warning"]
    )

    return {
        "total": len(npcs),
        "passed": error_count == 0,
        "error_count": error_count,
        "warning_count": warning_count,
        "batch_issues": batch_issues,
        "results": results,
    }


def spot_audit_with_llm(
    npc: NPCStatBlock,
    raw_source_text: str,
    model: str = "gemini-2.5-flash",
    client: Optional[Any] = None,
) -> SpotAuditReport:
    """
    Tier 3 LLM Spot-Auditor: compare an extracted `NPCStatBlock` against its raw PDF/DOCX
    source snippet using Gemini structured output (`SpotAuditReport`).
    """
    if client is None:
        from google import genai

        api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        client = genai.Client(api_key=api_key) if api_key else genai.Client()

    prompt = (
        "You are a strict Shadowrun 6th Edition data-extraction auditor.\n"
        "Compare the RAW SOURCE STAT BLOCK against the EXTRACTED JSON.\n"
        "Report any missing, misparsed, swapped, or hallucinated attributes, augmented values, "
        "skills, specializations, weapons (DV/modes/AR), armor, gear, augmentations, spells, "
        "or derived stats (DR, Initiative, CM).\n"
        "Set passed=true only if there are zero material discrepancies.\n\n"
        f"=== RAW SOURCE TEXT ===\n{raw_source_text}\n\n"
        f"=== EXTRACTED JSON ===\n{npc.model_dump_json(indent=2)}\n"
    )

    from google.genai import types

    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=SpotAuditReport,
            temperature=0.0,
        ),
    )
    return SpotAuditReport.model_validate_json(response.text)


def select_spot_audit_sample(
    npcs: Sequence[NPCStatBlock],
    sample_rate: float = 0.15,
    min_sample: int = 3,
    seed: Optional[int] = 42,
) -> List[NPCStatBlock]:
    """
    Select a smart sample for Tier 3 LLM spot-auditing:
    always includes any NPC that triggered a Tier 1 warning/error, plus a random sample
    of the remaining clean entries up to max(min_sample, ceil(len * sample_rate)).
    """
    flagged_errors: List[NPCStatBlock] = []
    flagged_warnings: List[NPCStatBlock] = []
    clean: List[NPCStatBlock] = []
    for n in npcs:
        res = audit_npc_statblock(n, check_roll20_roundtrip=False)
        if not res.passed:
            flagged_errors.append(n)
        elif res.issues:
            flagged_warnings.append(n)
        else:
            clean.append(n)

    flagged = [*flagged_errors, *flagged_warnings]

    target_total = min(len(npcs), max(min_sample, math.ceil(len(npcs) * sample_rate)))
    remaining_needed = max(0, target_total - len(flagged))
    rng = random.Random(seed)
    sampled_clean = rng.sample(clean, min(len(clean), remaining_needed)) if remaining_needed else []
    return [*flagged, *sampled_clean]
