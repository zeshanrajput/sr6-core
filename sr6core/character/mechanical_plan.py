"""
Live Mechanical Plan Progress & Performance Delta Engine for SR6 Core.

Evaluates a character's target advancement plan (`reference/mechanical_plan.yaml` or
fallback `reference/mechanical_plan.md`) dynamically against their compiled
`*_master.yaml` dossier and any virtual companion build (`core/*_character_build.qmd`).

Computes:
- Three-Queue completion telemetry (Major Actions, Karma Queue, Nuyen/Hardware Queue)
- Core Operational Milestone vs. Full Career Capstone Karma & Nuyen remaining and % completion
- MUG / Coven Loyalty decay projections across Mainline SRM cadences
- Dynamic Chassis / Drone Slot Budget gauges (Electronics, Chassis, Powertrain, Hardpoints)
- Current vs. Core Milestone vs. Full Capstone performance level deltas
- Immediate "Buy Next" affordability recommendations
"""

from __future__ import annotations

import html
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import yaml

from sr6core.character.manager import CharacterManager
from sr6core.publishing.virtual_character import discover_virtual_builds


def _extract_highest_mod_rating(mods: List[Any], match_sub: str, default: int = 0) -> Tuple[bool, int]:
    """Return `(found, highest_rating)` for a modification substring across drone mods."""
    found = False
    best = default
    sub_low = match_sub.lower()
    for m in mods or []:
        s = str(m)
        if sub_low in s.lower():
            found = True
            m_rat = re.search(r"\((?:rating|r)\s*(\d+)\)|\bR(\d+)\b|\brating\s+(\d+)\b", s, re.IGNORECASE)
            if m_rat:
                val = int(next(g for g in m_rat.groups() if g is not None))
                best = max(best, val)
    return found, best


def _collect_character_lookup_sets(char_data: Dict[str, Any], repo_dir: str) -> Dict[str, Any]:
    """Extract normalized lookup collections from compiled character data and virtual builds."""
    echoes = [
        str(e.get("name", e) if isinstance(e, dict) else e).lower()
        for e in (char_data.get("echoes") or char_data.get("meta_echoes") or [])
    ]
    metamagics = [
        str(m.get("name", m) if isinstance(m, dict) else m).lower()
        for m in (char_data.get("metamagic") or char_data.get("metamagics") or [])
    ]
    cfs = [
        str(cf.get("name", cf) if isinstance(cf, dict) else cf).lower()
        for cf in (char_data.get("complex_forms") or [])
    ]
    spells = [
        str(sp.get("name", sp) if isinstance(sp, dict) else sp).lower()
        for sp in (char_data.get("spells") or [])
    ]
    quals_block = char_data.get("qualities") or {}
    pos_quals: List[str] = []
    if isinstance(quals_block, dict):
        pos_quals = [str(q.get("name", q) if isinstance(q, dict) else q).lower() for q in (quals_block.get("positive") or [])]
    elif isinstance(quals_block, list):
        pos_quals = [str(q.get("name", q) if isinstance(q, dict) else q).lower() for q in quals_block]

    skills_map: Dict[str, Dict[str, Any]] = {}
    for sk in char_data.get("skills") or []:
        if not isinstance(sk, dict):
            continue
        sid = str(sk.get("id") or sk.get("name") or "").lower().strip().replace(" ", "_")
        specs_raw = list(sk.get("specializations") or [])
        if sk.get("specialization"):
            specs_raw.append(sk["specialization"])
        spec_names = [
            str(sp.get("name", sp) if isinstance(sp, dict) else sp).lower()
            for sp in specs_raw
        ]
        skills_map[sid] = {
            "rating": int(sk.get("rating") or 0),
            "specs": spec_names,
        }

    drone_mods: List[str] = []
    drone_names: List[str] = []
    for d in list(char_data.get("drones") or []) + list(char_data.get("vehicles") or []):
        if isinstance(d, dict):
            drone_names.append(str(d.get("name") or "").lower())
            for mod in (d.get("modifications") or d.get("accessories") or []):
                drone_mods.append(str(mod))

    gear_names: List[str] = list(drone_names)
    for g in list(char_data.get("gear") or []) + list(char_data.get("autosofts") or []) + list(char_data.get("programs") or []):
        gear_names.append(str(g.get("name", g) if isinstance(g, dict) else g).lower())
    for f in ((char_data.get("synergies") or {}).get("foci") or []):
        gear_names.append(str(f.get("name", f) if isinstance(f, dict) else f).lower())

    virtual_cfgs = discover_virtual_builds(repo_dir)
    sprite_cfg = (virtual_cfgs[0].get("sprite") or {}) if virtual_cfgs else {}
    sprite_level = int(sprite_cfg.get("level") or 0)
    sprite_powers = [str(p).lower() for p in (sprite_cfg.get("stubbed_powers") or [])]
    sprite_extra_skills: List[str] = []
    for esk in sprite_cfg.get("extra_skills") or []:
        if isinstance(esk, dict):
            sprite_extra_skills.append(str(esk.get("id") or esk.get("name") or "").lower())
        else:
            sprite_extra_skills.append(str(esk).lower())
    sprite_type = str(sprite_cfg.get("type") or "").lower()
    sprite_native_skills = list(sprite_extra_skills)
    if sprite_type == "music":
        sprite_native_skills.extend(["electronics", "con"])
    elif sprite_type == "modular":
        sprite_native_skills.extend(["electronics", "cracking", "engineering"])

    return {
        "attributes": {str(k).lower(): int(v or 0) for k, v in (char_data.get("attributes") or {}).items() if isinstance(v, (int, float))},
        "echoes": echoes,
        "metamagics": metamagics,
        "complex_forms": cfs,
        "spells": spells,
        "qualities": pos_quals,
        "skills": skills_map,
        "drone_mods": drone_mods,
        "gear_names": gear_names,
        "sprite": {
            "has_virtual": bool(virtual_cfgs),
            "level": sprite_level,
            "powers": sprite_powers,
            "native_skills": sprite_native_skills,
            "extra_skills": sprite_extra_skills,
        },
    }


def _evaluate_plan_item(
    item: Dict[str, Any],
    lookups: Dict[str, Any],
    *,
    mug_loyalty: int,
    mug_floor: int,
    credits_by_item: Dict[str, int],
) -> Dict[str, Any]:
    """Evaluate a single declarative plan item against live character state."""
    chk = item.get("check") or {}
    ctype = str(chk.get("type") or "").lower()
    item_id = str(item.get("id") or item.get("priority") or "")

    # Dynamic MUG / Coven decay override for Major Action Submersions / Initiations
    base_karma = int(item.get("karma_cost") or 0)
    if item.get("grade") and item.get("action_gate") == "srm_major":
        slot = int(item.get("srm_cadence_slot") or 1)
        # Loyalty decays by 1 per 2 SRMs
        proj_loyalty = max(mug_floor, mug_loyalty - ((slot - 1) // 2))
        base_karma = max(4, 10 + int(item["grade"]) - proj_loyalty)

    base_nuyen = int(item.get("nuyen_cost") or 0)

    karma_total = base_karma
    karma_done = 0
    nuyen_total = base_nuyen
    nuyen_done = 0
    status = "pending"
    sub_items: List[Dict[str, Any]] = []
    progress_note = ""

    if ctype == "echo":
        m_str = str(chk.get("match") or "").lower()
        done = any(m_str in e for e in lookups["echoes"]) or any(m_str in mm for mm in lookups["metamagics"])
        if done:
            status = "completed"
            karma_done = karma_total
            nuyen_done = nuyen_total
    elif ctype == "quality":
        m_str = str(chk.get("match") or "").lower()
        done = any(m_str in q for q in lookups["qualities"])
        if done:
            status = "completed"
            karma_done = karma_total
    elif ctype == "attribute":
        attr_k = str(chk.get("attr") or "resonance").lower()
        target_v = int(chk.get("target") or 7)
        cur_v = int(lookups["attributes"].get(attr_k, 0))
        if cur_v >= target_v:
            status = "completed"
            karma_done = karma_total
        else:
            progress_note = f"Current: {cur_v} -> Target: {target_v}"
    elif ctype == "attribute_steps":
        attr_k = str(chk.get("attr") or "resonance").lower()
        cur_v = int(lookups["attributes"].get(attr_k, 0))
        karma_total = 0
        for st in chk.get("steps") or []:
            st_t = int(st.get("target") or 8)
            st_k = int(st.get("karma") or 0)
            st_done = cur_v >= st_t
            karma_total += st_k
            if st_done:
                karma_done += st_k
            sub_items.append({"label": st.get("label", f"{attr_k.title()} {st_t}"), "karma": st_k, "done": st_done})
        status = "completed" if karma_done >= karma_total and karma_total > 0 else ("in_progress" if karma_done > 0 else "pending")
    elif ctype == "sprite_level":
        min_lvl = int(chk.get("min_level") or 6)
        cur_lvl = int(lookups["sprite"]["level"] or 0)
        if cur_lvl >= min_lvl:
            status = "completed"
            karma_done = karma_total
        elif cur_lvl > 0:
            status = "in_progress"
            progress_note = f"Level {cur_lvl} / {min_lvl}"
    elif ctype == "sprite_components":
        karma_total = 0
        for comp in chk.get("components") or []:
            ckind = str(comp.get("kind") or "power").lower()
            cmatch = str(comp.get("match") or "").lower()
            ckarma = int(comp.get("karma") or 2)
            karma_total += ckarma
            if ckind == "power":
                cdone = any(cmatch in p for p in lookups["sprite"]["powers"])
            elif ckind == "native_skill":
                cdone = any(cmatch in s for s in lookups["sprite"]["extra_skills"])
            else:
                cdone = any(cmatch in s for s in lookups["sprite"]["native_skills"])
            if cdone:
                karma_done += ckarma
            sub_items.append({"label": comp.get("label", cmatch.title()), "karma": ckarma, "done": cdone})
        status = "completed" if karma_done >= karma_total and karma_total > 0 else ("in_progress" if karma_done > 0 else "pending")
    elif ctype == "complex_form_list":
        karma_total = 0
        for cf in chk.get("forms") or []:
            cmatch = str(cf.get("match") or "").lower()
            ckarma = int(cf.get("karma") or 5)
            karma_total += ckarma
            cdone = any(cmatch in known for known in lookups["complex_forms"]) or any(cmatch in sp for sp in lookups["spells"])
            if cdone:
                karma_done += ckarma
            sub_items.append({"label": cf.get("name", cmatch), "karma": ckarma, "done": cdone})
        status = "completed" if karma_done >= karma_total and karma_total > 0 else ("in_progress" if karma_done > 0 else "pending")
    elif ctype == "skill_specs":
        karma_total = 0
        for sp in chk.get("specs") or []:
            sk_id = str(sp.get("skill") or "").lower()
            sp_m = str(sp.get("spec") or "").lower()
            skarma = int(sp.get("karma") or 5)
            karma_total += skarma
            known_specs = (lookups["skills"].get(sk_id) or {}).get("specs") or []
            sdone = any(sp_m in ks for ks in known_specs)
            if sdone:
                karma_done += skarma
            sub_items.append({"label": sp.get("label", f"{sk_id} ({sp_m})"), "karma": skarma, "done": sdone})
        status = "completed" if karma_done >= karma_total and karma_total > 0 else ("in_progress" if karma_done > 0 else "pending")
    elif ctype == "drone_mod":
        m_str = str(chk.get("match") or "").lower()
        found, _ = _extract_highest_mod_rating(lookups["drone_mods"], m_str)
        if found:
            status = "completed"
            nuyen_done = nuyen_total
            karma_done = karma_total
    elif ctype == "drone_mod_rating":
        m_str = str(chk.get("match") or "").lower()
        base_r = int(chk.get("base_rating") or 0)
        target_r = int(chk.get("target_rating") or 1)
        cost_per_r = int(chk.get("cost_per_rating_total") or 5000)
        found, cur_r = _extract_highest_mod_rating(lookups["drone_mods"], m_str, default=0)
        eff_cur = max(base_r, cur_r if found else 0)
        total_steps = max(1, target_r - base_r)
        done_steps = max(0, min(total_steps, eff_cur - base_r))
        nuyen_total = total_steps * cost_per_r
        nuyen_done = done_steps * cost_per_r
        progress_note = f"Rating {eff_cur} / {target_r} ({total_steps - done_steps} remaining)"
        if done_steps >= total_steps:
            status = "completed"
        elif done_steps > 0:
            status = "in_progress"
    elif ctype == "drone_or_gear":
        m_str = str(chk.get("match") or "").lower()
        done = any(m_str in g for g in lookups["gear_names"])
        if done:
            status = "completed"
            nuyen_done = nuyen_total
            karma_done = karma_total

    karma_rem = max(0, karma_total - karma_done)
    gross_nuyen_rem = max(0, nuyen_total - nuyen_done)
    credit_applied = min(gross_nuyen_rem, credits_by_item.get(item_id, 0))
    net_nuyen_rem = max(0, gross_nuyen_rem - credit_applied)

    total_weight = karma_total + (nuyen_total / 2000.0)
    done_weight = karma_done + (nuyen_done / 2000.0)
    pct = 100.0 if status == "completed" else (round((done_weight / total_weight) * 100, 1) if total_weight > 0 else 0.0)

    return {
        "id": item_id,
        "priority": str(item.get("priority") or item_id),
        "name": str(item.get("name") or item_id),
        "tier": str(item.get("tier") or "core"),
        "action_gate": str(item.get("action_gate") or "between_runs"),
        "prereq": str(item.get("prereq") or ""),
        "tactical_role": str(item.get("tactical_role") or ""),
        "status": status,
        "pct": pct,
        "karma_total": karma_total,
        "karma_done": karma_done,
        "karma_remaining": karma_rem,
        "nuyen_total": nuyen_total,
        "nuyen_done": nuyen_done,
        "nuyen_remaining_gross": gross_nuyen_rem,
        "credit_applied": credit_applied,
        "nuyen_remaining_net": net_nuyen_rem,
        "progress_note": progress_note,
        "sub_items": sub_items,
    }


def _evaluate_slot_budgets(slot_cfg: Dict[str, Any], lookups: Dict[str, Any]) -> Dict[str, Any]:
    """Compute live installed vs. planned drone/chassis modification slot gauges."""
    if not slot_cfg:
        return {}
    cats_out: List[Dict[str, Any]] = []
    mods = lookups["drone_mods"]

    for cat in slot_cfg.get("categories") or []:
        cap = int(cat.get("capacity") or 10)
        used = 0
        installed_breakdown: List[Dict[str, Any]] = []
        by_match_slots: Dict[str, int] = {}

        for inst in cat.get("installed") or []:
            m_str = str(inst.get("match_mod") or "").lower()
            slots = 0
            active_lbl = str(inst.get("name") or "")
            if inst.get("always"):
                slots = int(inst.get("fixed_slots") or 0)
            elif m_str:
                found, rat = _extract_highest_mod_rating(mods, m_str, default=0)
                if found:
                    if "fixed_slots" in inst:
                        slots = int(inst["fixed_slots"])
                    else:
                        offset = int(inst.get("base_rating_offset") or 0)
                        per_r = int(inst.get("slots_per_rating") or 1)
                        slots = max(0, (rat - offset) * per_r) if rat > 0 else int(inst.get("fallback_slots") or 0)
                    if rat > 0:
                        active_lbl = f"{active_lbl} (R{rat})"
            if slots > 0 or (m_str and _extract_highest_mod_rating(mods, m_str)[0]):
                used += slots
                if m_str:
                    by_match_slots[m_str] = slots
                installed_breakdown.append({"name": active_lbl, "slots": slots})

        capstone_slots = used
        sim_by_match = dict(by_match_slots)
        planned_breakdown: List[Dict[str, Any]] = []
        for pl in cat.get("planned") or []:
            rep = str(pl.get("replaces_match") or "").lower()
            prev = sim_by_match.get(rep, 0) if rep else 0
            if "target_total_slots" in pl:
                new_s = int(pl["target_total_slots"])
                delta = new_s - prev
                if rep:
                    sim_by_match[rep] = new_s
            else:
                delta = int(pl.get("add_slots") or 0)
                if rep:
                    sim_by_match[rep] = prev + delta
            capstone_slots += delta
            planned_breakdown.append({"name": str(pl.get("name") or ""), "delta_slots": delta})

        cats_out.append(
            {
                "id": str(cat.get("id") or ""),
                "name": str(cat.get("name") or ""),
                "capacity": cap,
                "used": used,
                "open_now": max(0, cap - used),
                "capstone_used": min(cap, capstone_slots),
                "used_pct": round((used / cap) * 100, 1) if cap else 0,
                "capstone_pct": round((min(cap, capstone_slots) / cap) * 100, 1) if cap else 0,
                "installed": installed_breakdown,
                "planned": planned_breakdown,
            }
        )

    return {
        "chassis_label": str(slot_cfg.get("chassis_label") or "Chassis Modification Slots"),
        "categories": cats_out,
    }


def _compute_performance_deltas(char_data: Dict[str, Any], lookups: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Compute live Current vs. Core Milestone vs. Full Capstone performance benchmarks."""
    attrs = lookups["attributes"]
    res = attrs.get("resonance", 0)
    mag = attrs.get("magic", 0)

    if res > 0:
        skills = lookups["skills"]
        elec = (skills.get("electronics") or {}).get("rating", 6)
        crack = (skills.get("cracking") or {}).get("rating", 5)
        focus_r = 4 if any("resonance" in g for g in lookups["gear_names"]) else 0
        eff_res = res + focus_r
        sub_g = int((char_data.get("identity") or {}).get("submersion") or len(lookups["echoes"]) or 2)
        has_su = any("sensor upgrade" in q for q in lookups["qualities"])
        _, hw_sen = _extract_highest_mod_rating(lookups["drone_mods"], "enhanced sensors", default=2)
        if hw_sen < 2:
            hw_sen = 2
        _, isi_r = _extract_highest_mod_rating(lookups["drone_mods"], "structural integrity", default=0)
        eff_sen = hw_sen + (1 if has_su else 0)
        enl_sen = min((hw_sen * 2) + (1 if has_su else 0), hw_sen + 4)
        cur_body = 10 + isi_r
        cur_cm = 8 + (cur_body + 1) // 2
        sp_lvl = lookups["sprite"]["level"] or 3
        sp_pwrs = len(lookups["sprite"]["powers"])
        sp_sks = len(set(lookups["sprite"]["native_skills"]))

        dart_cur = 9 + eff_sen + 1
        dart_enl_cur = 9 + enl_sen + 1
        _stream_low = str((char_data.get("identity") or {}).get("stream") or "").lower()
        _cf_lows = {
            str(cf.get("name", cf) if isinstance(cf, dict) else cf).lower()
            for cf in (char_data.get("complex_forms") or [])
        }
        always_on_enl = ("sourceror" in _stream_low) and any("enlighten automaton" in c for c in _cf_lows)
        # Milestone: Sensors R9 (eff 10, enl 13), RES 7 (eff 11), Hacking/CF/Software Specs (+2), ISI R2 (Body 12), Grade 6 Transcendent Network, Full L6 Sprite
        # Capstone: RES 10 (eff 14), Elec 7 + Exp (+3), Oracle R4 (+4 Search), Syntax Error (+9 MDef), ISI R5 (Body 15), Vector Thrust, L10 Sprite
        return [
            (
                {
                    "metric": "Override DART Targeting (Always-On Enlightened)",
                    "category": "Combat",
                    "current": f"{dart_enl_cur}d6 (Sen {enl_sen})",
                    "milestone": "22d6 (Sensors R8 -> Sen 12)",
                    "capstone": "24d6 (+Enhance Autosofts)",
                    "delta_note": f"+{22 - dart_enl_cur}d6 milestone / +{24 - dart_enl_cur}d6 peak",
                }
                if always_on_enl
                else {
                    "metric": "Override DART Targeting (Passive / Enlightened)",
                    "category": "Combat",
                    "current": f"{dart_cur}d6 / {dart_enl_cur}d6 (Sen {eff_sen}/{enl_sen})",
                    "milestone": "20d6 / 23d6 (Sensors R9)",
                    "capstone": "22d6 / 25d6 (+Enhance Autosofts)",
                    "delta_note": f"+{20 - dart_cur}d6 milestone / +{25 - dart_enl_cur}d6 peak",
                }
            ),
            {
                "metric": "Override Piloting / Evasion / Stealth",
                "category": "Rigging",
                "current": f"{9 + eff_res}d6 (Pilot {eff_res})",
                "milestone": f"{9 + 7 + focus_r}d6 (RES 7 -> Pilot {7 + focus_r})",
                "capstone": f"{9 + 10 + focus_r}d6 (RES 10 -> Pilot {10 + focus_r})",
                "delta_note": f"+{(9 + 10 + focus_r) - (9 + eff_res)}d6 from RES scaling",
            },
            {
                "metric": "Cracking (Hacking) & Host Penetration",
                "category": "Matrix",
                "current": f"{crack + eff_res}d6",
                "milestone": f"{crack + 2 + 7 + focus_r}d6 (+Spec & Diffusion [FW])",
                "capstone": f"{crack + 2 + 10 + focus_r}d6 (RES 10 + Spec)",
                "delta_note": f"+{(crack + 2 + 7 + focus_r) - (crack + eff_res)}d6 + FW shred",
            },
            {
                "metric": "Complex Form Threading / Matrix Search",
                "category": "Resonance",
                "current": f"{elec + eff_res}d6 / {elec + eff_res + 3}d6",
                "milestone": f"{elec + 2 + 7 + focus_r}d6 / {elec + 7 + focus_r + 3}d6",
                "capstone": f"{7 + 2 + 10 + focus_r}d6 / {7 + 10 + focus_r + 3 + 4}d6 (Oracle R4)",
                "delta_note": f"+{(7 + 2 + 10 + focus_r) - (elec + eff_res)}d6 Threading",
            },
            {
                "metric": "Matrix Defense (Living Net PAN / Full Def)",
                "category": "Defense",
                "current": f"{9 + eff_res}d6 ({9 + eff_res + 3}d6 PA) / {9 + eff_res + 3 + 9}d6",
                "milestone": f"{9 + 7 + focus_r}d6 ({9 + 7 + focus_r + 3}d6 PA) / {9 + 7 + focus_r + 12}d6",
                "capstone": f"{9 + 10 + focus_r + 9}d6 (Syntax Error +9) / {9 + 10 + focus_r + 9 + 12}d6",
                "delta_note": "+13d6 Anytime Umbrella w/ Syntax Error",
            },
            {
                "metric": "Twin Hull Survivability (Body / DR / CM / Stun Imm.)",
                "category": "Chassis",
                "current": f"BOD {cur_body} / DR {cur_body + 8} / {cur_cm} CM / Stun <={cur_body}",
                "milestone": "BOD 12 / DR 20 / 14 CM / Stun <=12 (ISI R2)",
                "capstone": "BOD 15 / DR 23 / 16 CM / Stun <=15 (ISI R5)",
                "delta_note": f"+{15 - cur_body} Soak & Stun Immunity ceiling",
            },
            {
                "metric": "Sustained CF Slots & Party Network Edge",
                "category": "Architecture",
                "current": f"{sub_g // 2} Free Slots / 0 Shared Edge (Grade {sub_g})",
                "milestone": "3 Free Slots / 6 Shared Edge + Bonus Minor Comms (G6)",
                "capstone": "5 Free Slots / 10 Shared Edge + Emulator + Sprite Link",
                "delta_note": "+3 free sustained CFs & M-TOC Edge battery",
            },
            {
                "metric": "Aisling Bonded Ally Sprite Profile",
                "category": "Twin PC",
                "current": f"L{sp_lvl} ({sp_pwrs} Powers, {sp_sks} Native Skills)",
                "milestone": "Full L6 (6 Powers: +Phantom/Diag/Fractal, 5 Skills)",
                "capstone": "Full L10 (ASDF 10/10/14/10, RES 11, 20-21d6 Pools)",
                "delta_note": "Unlocks +6d6 Diagnostics & L10 parity",
            },
        ]

    if mag > 0:
        cha = attrs.get("charisma", 8)
        bod = attrs.get("body", 2)
        sorc = ((lookups["skills"].get("sorcery") or {}).get("rating", 5))
        init_g = int((char_data.get("identity") or {}).get("initiation") or len(lookups["metamagics"]) or 0)
        return [
            {
                "metric": "Spellcasting Pool",
                "category": "Magic",
                "current": f"{sorc + mag + 3}d6 (MAG {mag} + Focus 3)",
                "milestone": f"{sorc + 2 + mag + 3}d6 (+Spellcasting Spec)",
                "capstone": f"{sorc + 2 + 8 + 4}d6 (MAG 8 + Focus 4)",
                "delta_note": "+5d6 Spellcasting ceiling",
            },
            {
                "metric": "Physical Defense Rating (DR)",
                "category": "Defense",
                "current": f"DR {bod + 5} (BOD {bod} + Armor 5)",
                "milestone": f"DR {cha + 5} (+Charismatic Defense)",
                "capstone": f"DR {cha + 4 + 5} (Buffed CHA {cha + 4} + Armor)",
                "delta_note": f"+{cha - bod} to +{cha + 4 - bod} DR swing",
            },
            {
                "metric": "Initiation & Astral Stealth",
                "category": "Metamagic",
                "current": f"Grade {init_g} (Masking + Centering +{init_g})",
                "milestone": "Grade 7 (Extended Masking — hides sustained spells)",
                "capstone": "Grade 8 (Flexible Signature — instant astral scrub)",
                "delta_note": "Full mundane-aura stealth",
            },
        ]

    return []


def _parse_markdown_fallback_plan(plan_md_path: Path, char_data: Dict[str, Any]) -> Dict[str, Any]:
    """Parse markdown tables in `reference/mechanical_plan.md` when no YAML spec exists."""
    content = plan_md_path.read_text(encoding="utf-8")
    items: List[Dict[str, Any]] = []
    # Match markdown table rows containing `<number> Karma` or `<number>K` or `¥<number>` / `<number>¥`
    for line in content.splitlines():
        s = line.strip()
        if not s.startswith("|") or "---" in s:
            continue
        cols = [c.strip() for c in s.strip("|").split("|")]
        if len(cols) < 4:
            continue
        pri = re.sub(r"[\*`]", "", cols[0]).strip()
        if not pri or pri.lower() in ("priority", "grade", "step", "—", "-"):
            continue
        if "completed" in s.lower() and not re.search(r"\b\d+\s*(?:Karma|K\b)", cols[2] + " " + cols[3]):
            continue
        raw_name = re.sub(r"[\*`]", "", cols[1].split("<br>")[0]).strip()
        cost_blob = " | ".join(cols[2:5])
        m_k = re.search(r"(\d+)\s*(?:Karma|K\b)", cost_blob, re.IGNORECASE)
        m_n = re.search(r"(?:¥\s*([\d,]+)|([\d,]+)\s*¥)", cost_blob)
        k_val = int(m_k.group(1)) if m_k else 0
        n_val = int((m_n.group(1) or m_n.group(2)).replace(",", "")) if m_n else 0
        if k_val == 0 and n_val == 0:
            continue
        q_key = "major" if re.match(r"^(?:G?\d+)$", pri) else ("nuyen" if pri.upper().startswith("N") or (n_val > 0 and k_val == 0) else "karma")
        items.append(
            {
                "id": pri,
                "priority": pri,
                "name": raw_name,
                "queue": q_key,
                "tier": "core" if len(items) < 8 else "capstone",
                "status": "pending",
                "pct": 0.0,
                "karma_total": k_val,
                "karma_done": 0,
                "karma_remaining": k_val,
                "nuyen_total": n_val,
                "nuyen_done": 0,
                "nuyen_remaining_gross": n_val,
                "credit_applied": 0,
                "nuyen_remaining_net": n_val,
                "action_gate": "srm_major" if q_key == "major" else "between_runs",
                "prereq": "",
                "tactical_role": re.sub(r"[\*`]", "", cols[-1]).strip()[:180],
                "progress_note": "",
                "sub_items": [],
            }
        )
    return {"fallback_items": items}


def evaluate_mechanical_plan(char_id: str) -> Dict[str, Any]:
    """
    Evaluate a character's complete mechanical plan against their active compiled dossier.
    Returns a rich dictionary suitable for CLI output, Campaign Roadmap integration, and Astro JSON export.
    """
    cm = CharacterManager()
    all_chars = cm.discover_characters()
    resolved_key = next((k for k in all_chars if k.lower() == char_id.lower()), None)
    if not resolved_key:
        raise ValueError(f"Character '{char_id}' not found in portfolio.")

    cinfo = all_chars[resolved_key]
    char_data = cinfo.get("data") or cm.get_character_data(resolved_key) or {}
    repo_dir = str(cinfo.get("repo_dir") or Path(cinfo["path"]).parent)
    ident = char_data.get("identity") or {}

    liquid_karma = int(ident.get("karma") or 0)
    lifetime_karma = int(ident.get("lifetime_karma") or liquid_karma)
    spent_karma = max(0, lifetime_karma - liquid_karma)
    liquid_nuyen = int(float(ident.get("nuyen") or 0))
    lifetime_nuyen = int(float(ident.get("lifetime_nuyen") or liquid_nuyen))
    spent_nuyen = max(0, lifetime_nuyen - liquid_nuyen)

    lookups = _collect_character_lookup_sets(char_data, repo_dir)

    yaml_path = Path(repo_dir) / "reference" / "mechanical_plan.yaml"
    md_path = Path(repo_dir) / "reference" / "mechanical_plan.md"

    if not yaml_path.exists() and not md_path.exists():
        return {
            "char_id": resolved_key,
            "has_plan": False,
            "liquid_karma": liquid_karma,
            "liquid_nuyen": liquid_nuyen,
            "queues": {},
            "summary": {"core": {}, "full": {}},
            "performance_deltas": [],
            "slot_budgets": {},
            "buy_next": [],
        }

    # Resolve MUG / Coven current loyalty
    mug_loyalty = 4
    mug_name = ""
    contacts_raw = char_data.get("contacts") or {}
    c_iter = contacts_raw.values() if isinstance(contacts_raw, dict) else contacts_raw

    queues_out: Dict[str, Dict[str, Any]] = {}
    all_eval_items: List[Dict[str, Any]] = []
    credits_out: List[Dict[str, Any]] = []
    watchlist_out: List[Dict[str, Any]] = []
    slot_budgets_out: Dict[str, Any] = {}

    if yaml_path.exists():
        spec = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
        mug_name = str(spec.get("mug_contact") or "")
        mug_floor = int(spec.get("mug_loyalty_floor") or 4)
        if mug_name:
            for c in c_iter:
                if isinstance(c, dict) and mug_name.lower() in str(c.get("name") or "").lower():
                    mug_loyalty = int(c.get("loyalty") or 4)
                    break

        credits_by_item: Dict[str, int] = {}
        for cr in spec.get("credits") or []:
            if cr.get("active", True):
                amt = int(cr.get("nuyen") or 0)
                credits_out.append({"id": cr.get("id", ""), "name": cr.get("name", "Credit"), "nuyen": amt})
                for tid in cr.get("applies_to") or []:
                    credits_by_item[str(tid)] = credits_by_item.get(str(tid), 0) + amt

        for q_key, q_spec in (spec.get("queues") or {}).items():
            q_items: List[Dict[str, Any]] = []
            for raw_item in q_spec.get("items") or []:
                ev = _evaluate_plan_item(
                    raw_item,
                    lookups,
                    mug_loyalty=mug_loyalty,
                    mug_floor=mug_floor,
                    credits_by_item=credits_by_item,
                )
                ev["queue"] = q_key
                q_items.append(ev)
                all_eval_items.append(ev)
            queues_out[q_key] = {
                "id": q_key,
                "label": str(q_spec.get("label") or q_key.title()),
                "gate_summary": str(q_spec.get("gate_summary") or ""),
                "items": q_items,
            }

        slot_budgets_out = _evaluate_slot_budgets(spec.get("slot_budgets") or {}, lookups)
        watchlist_out = list(spec.get("watchlist") or [])
    else:
        parsed = _parse_markdown_fallback_plan(md_path, char_data)
        for q_key, q_lbl in (
            ("major", "Tracker 1: Major Downtime Action Queue"),
            ("karma", "Tracker 2: Karma Queue"),
            ("nuyen", "Tracker 3: Nuyen & Gear Queue"),
        ):
            q_items = [it for it in parsed["fallback_items"] if it["queue"] == q_key]
            if q_items:
                queues_out[q_key] = {"id": q_key, "label": q_lbl, "gate_summary": "", "items": q_items}
                all_eval_items.extend(q_items)

    def _summarize_tier(items_subset: List[Dict[str, Any]], include_chargen_spent: bool = False) -> Dict[str, Any]:
        k_tot = sum(i["karma_total"] for i in items_subset)
        k_done = sum(i["karma_done"] for i in items_subset)
        k_rem = sum(i["karma_remaining"] for i in items_subset)
        n_tot = sum(i["nuyen_total"] for i in items_subset)
        n_done = sum(i["nuyen_done"] for i in items_subset)
        n_rem_gross = sum(i["nuyen_remaining_gross"] for i in items_subset)
        n_cred = sum(i["credit_applied"] for i in items_subset)
        n_rem_net = sum(i["nuyen_remaining_net"] for i in items_subset)
        srm_majors_rem = sum(1 for i in items_subset if i["action_gate"] == "srm_major" and i["status"] != "completed")

        # If fallback markdown only lists pending items, anchor against lifetime spent so % completion is meaningful
        if k_done == 0 and spent_karma > 0 and not yaml_path.exists():
            k_done = spent_karma
            k_tot = spent_karma + k_rem
        if n_done == 0 and spent_nuyen > 0 and not yaml_path.exists():
            n_done = spent_nuyen
            n_tot = spent_nuyen + n_rem_gross

        k_pct = round((k_done / k_tot) * 100, 1) if k_tot > 0 else 100.0
        n_pct = round(((n_done + n_cred) / n_tot) * 100, 1) if n_tot > 0 else 100.0
        # Combined weighted completion (1 Karma ~ 2,000¥ SRM exchange equivalence)
        w_tot = k_tot + (n_tot / 2000.0)
        w_done = k_done + ((n_done + n_cred) / 2000.0)
        overall_pct = round(min(100.0, (w_done / w_tot) * 100), 1) if w_tot > 0 else 100.0

        est_runs_karma = round(max(0, k_rem - liquid_karma) / 9.0, 1)  # ~8-8.5K run + 1K WftP
        est_runs_nuyen = round(max(0, n_rem_net - liquid_nuyen) / 9000.0, 1)  # ~12k¥ - 2k¥ WftP - 1k¥ rent drag
        est_runs = max(est_runs_karma, est_runs_nuyen, float(srm_majors_rem))

        return {
            "karma_total": k_tot,
            "karma_completed": k_done,
            "karma_remaining": k_rem,
            "karma_net_after_bank": max(0, k_rem - liquid_karma),
            "karma_pct": k_pct,
            "nuyen_total": n_tot,
            "nuyen_completed": n_done,
            "nuyen_remaining_gross": n_rem_gross,
            "credits_applied": n_cred,
            "nuyen_remaining_net": n_rem_net,
            "nuyen_net_after_bank": max(0, n_rem_net - liquid_nuyen),
            "nuyen_pct": min(100.0, n_pct),
            "overall_pct": overall_pct,
            "srm_majors_remaining": srm_majors_rem,
            "estimated_runs_to_complete": est_runs,
        }

    core_items = [i for i in all_eval_items if i["tier"] == "core"]
    core_summary = _summarize_tier(core_items if core_items else all_eval_items)
    full_summary = _summarize_tier(all_eval_items)

    # "Buy Next" immediate / next-run affordability
    buy_next: List[Dict[str, Any]] = []
    for q_key in ("major", "karma", "nuyen"):
        q_block = queues_out.get(q_key)
        if not q_block:
            continue
        first_open = next((it for it in q_block["items"] if it["status"] != "completed"), None)
        if not first_open:
            continue
        # Check granular sub-item or incremental step affordability
        next_step_k = first_open["karma_remaining"]
        next_step_n = first_open["nuyen_remaining_net"]
        step_label = first_open["name"]
        if first_open["sub_items"]:
            open_sub = next((s for s in first_open["sub_items"] if not s["done"]), None)
            if open_sub:
                next_step_k = int(open_sub["karma"])
                step_label = f"{first_open['name']} -> {open_sub['label']}"
        elif q_key == "nuyen" and first_open["nuyen_total"] > first_open["nuyen_remaining_gross"] > 0:
            step_label = f"{first_open['name']} ({first_open['progress_note']})"

        affordable_now = (next_step_k <= liquid_karma) and (next_step_n <= liquid_nuyen)
        affordable_next_run = (next_step_k <= liquid_karma + 9) and (next_step_n <= liquid_nuyen + 10000)
        buy_next.append(
            {
                "queue": q_key,
                "priority": first_open["priority"],
                "label": step_label,
                "karma_needed": next_step_k,
                "nuyen_needed": next_step_n,
                "credit_applied": first_open["credit_applied"],
                "action_gate": first_open["action_gate"],
                "affordable_now": affordable_now,
                "affordable_after_1_run": affordable_next_run,
            }
        )

    deltas = _compute_performance_deltas(char_data, lookups)

    return {
        "char_id": resolved_key,
        "name": cinfo.get("name", resolved_key),
        "has_plan": True,
        "source": str(yaml_path if yaml_path.exists() else md_path),
        "liquid_karma": liquid_karma,
        "lifetime_karma": lifetime_karma,
        "liquid_nuyen": liquid_nuyen,
        "lifetime_nuyen": lifetime_nuyen,
        "mug_contact": mug_name,
        "mug_loyalty": mug_loyalty,
        "credits": credits_out,
        "summary": {
            "core": core_summary,
            "full": full_summary,
        },
        "slot_budgets": slot_budgets_out,
        "performance_deltas": deltas,
        "buy_next": buy_next,
        "queues": queues_out,
        "watchlist": watchlist_out,
    }


def format_mechanical_plan_cli(plan_data: Dict[str, Any]) -> str:
    """Format `evaluate_mechanical_plan` output as a concise terminal dashboard."""
    if not plan_data.get("has_plan"):
        return f"No mechanical_plan found for {plan_data.get('char_id')}."

    core = plan_data["summary"]["core"]
    full = plan_data["summary"]["full"]
    lines = [
        f"=== MECHANICAL PLAN PROGRESS // {plan_data['name'].upper()} ===",
        f"Banked Resources: {plan_data['liquid_karma']} Karma (Lifetime: {plan_data['lifetime_karma']}K) | "
        f"¥{plan_data['liquid_nuyen']:,} (Lifetime: ¥{plan_data['lifetime_nuyen']:,})",
    ]
    if plan_data.get("mug_contact"):
        lines.append(f"MUG / Coven Discount: {plan_data['mug_contact']} (Current Loyalty {plan_data['mug_loyalty']})")
    for cr in plan_data.get("credits") or []:
        lines.append(f"Active Parts Credit: {cr['name']} (¥{cr['nuyen']:,})")

    lines.extend(
        [
            "",
            f"[1] CORE OPERATIONAL MILESTONE: {core['overall_pct']}% Complete (~{core['estimated_runs_to_complete']} runs left)",
            f"    • Karma: {core['karma_completed']} / {core['karma_total']}K ({core['karma_pct']}%) -> {core['karma_remaining']}K remaining ({core['karma_net_after_bank']}K after bank)",
            f"    • Nuyen: ¥{core['nuyen_completed']:,} / ¥{core['nuyen_total']:,} ({core['nuyen_pct']}%) -> ¥{core['nuyen_remaining_net']:,} net remaining (after ¥{core['credits_applied']:,} credit)",
            f"    • Mainline SRM Major Actions Needed: {core['srm_majors_remaining']}",
            "",
            f"[2] FULL CAREER CAPSTONE: {full['overall_pct']}% Complete (~{full['estimated_runs_to_complete']} runs left)",
            f"    • Karma: {full['karma_completed']} / {full['karma_total']}K ({full['karma_pct']}%) -> {full['karma_remaining']}K remaining",
            f"    • Nuyen: ¥{full['nuyen_completed']:,} / ¥{full['nuyen_total']:,} ({full['nuyen_pct']}%) -> ¥{full['nuyen_remaining_net']:,} net remaining",
            f"    • Mainline SRM Major Actions Needed: {full['srm_majors_remaining']}",
        ]
    )

    if plan_data.get("buy_next"):
        lines.append("\n[3] NEXT UPGRADE TARGETS:")
        for bn in plan_data["buy_next"]:
            tag = "READY NOW" if bn["affordable_now"] else ("1 RUN AWAY" if bn["affordable_after_1_run"] else "QUEUED")
            cost_parts = []
            if bn["karma_needed"]:
                cost_parts.append(f"{bn['karma_needed']}K")
            if bn["nuyen_needed"] or bn["credit_applied"]:
                cred_s = f" [after ¥{bn['credit_applied']:,} credit]" if bn["credit_applied"] else ""
                cost_parts.append(f"¥{bn['nuyen_needed']:,} net{cred_s}")
            lines.append(f"    • [{bn['priority']}] {bn['label']} — {', '.join(cost_parts) or '0'} ({tag})")

    if plan_data.get("slot_budgets", {}).get("categories"):
        sb = plan_data["slot_budgets"]
        lines.append(f"\n[4] {sb['chassis_label'].upper()}:")
        for c in sb["categories"]:
            lines.append(f"    • {c['name']}: {c['used']}/{c['capacity']} active ({c['open_now']} open) -> {c['capstone_used']}/{c['capacity']} planned")

    if plan_data.get("performance_deltas"):
        lines.append("\n[5] CURRENT vs. MILESTONE vs. CAPSTONE PERFORMANCE DELTAS:")
        for d in plan_data["performance_deltas"]:
            lines.append(f"    • {d['metric']}: {d['current']}  ==>  {d['milestone']}  ==>  {d['capstone']}")

    return "\n".join(lines)
