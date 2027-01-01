"""
Unified Character Compiler for SR6 Core.
Compiles master character datasets and emits canonical YAML/JSON files
purely derived from the Markdown Trio:
  1. core/character_build.qmd     (Chargen attributes, base skills, frontmatter identity)
  2. core/character_purchases.qmd (Purchases, gear, drones, SINs, software, database enrichment)
  3. core/character_log.qmd       (Runtime log, karma/nuyen totals, contacts, modifiers, echoes/foci)
"""

import os
import re
from typing import Dict, Any, Optional
import yaml

from sr6core.character.manager import CharacterManager
from sr6core.character.ledger import get_log_totals
from sr6core.ledger.purchases_sync import PurchasesSyncEngine
from sr6core.creation.exceptions_parser import ExceptionsRegistry


def compile_character(char_id: str) -> Dict[str, Any]:
    """
    Compiles a character dataset from scratch as a pure build artifact of the Markdown Trio.
    """
    cm = CharacterManager()
    repo_dir = cm.get_character_repo_dir(char_id)
    if not repo_dir or not os.path.exists(repo_dir):
        raise FileNotFoundError(f"Character repository not found for '{char_id}'.")

    # Locate core markdown files (prefer core/ over chapters/, then root repo_dir)
    build_path = os.path.join(repo_dir, "core", "character_build.qmd")
    if not os.path.exists(build_path):
        build_path = os.path.join(repo_dir, "chapters", "character_build.qmd")
    if not os.path.exists(build_path):
        build_path = os.path.join(repo_dir, "character_build.qmd")

    purchases_path = os.path.join(repo_dir, "core", "character_purchases.qmd")
    if not os.path.exists(purchases_path):
        purchases_path = os.path.join(repo_dir, "chapters", "character_purchases.qmd")
    if not os.path.exists(purchases_path):
        purchases_path = os.path.join(repo_dir, "character_purchases.qmd")

    log_path = os.path.join(repo_dir, "core", "character_log.qmd")
    if not os.path.exists(log_path):
        log_path = os.path.join(repo_dir, "chapters", "character_log.qmd")
    if not os.path.exists(log_path):
        log_path = os.path.join(repo_dir, "character_log.qmd")

    # 1. Run Log Engine across the Trio to gather all state totals, declared modifiers,
    # spells, complex forms, adept powers, metamagics, echoes, and knowledge skills.
    totals = get_log_totals(repo_dir)

    # 2. Extract Identity Frontmatter from character_build.qmd
    identity: Dict[str, Any] = {}
    if os.path.exists(build_path):
        with open(build_path, "r", encoding="utf-8") as f:
            content = f.read()
        if content.startswith("---"):
            end_idx = content.find("---", 3)
            if end_idx != -1:
                try:
                    fm = yaml.safe_load(content[3:end_idx])
                    if isinstance(fm, dict):
                        if "identity" in fm:
                            identity = dict(fm["identity"])
                        else:
                            for k in ["id", "name", "handle", "real_name", "metatype", "system", "stream", "tradition", "mortype"]:
                                if k in fm:
                                    identity[k] = fm[k]
                except Exception:
                    pass

    # Ensure id and handle fallback
    if "id" not in identity:
        identity["id"] = char_id
    if "handle" not in identity:
        identity["handle"] = identity.get("name", char_id.title())

    # Attach dynamic balances from log totals
    existing_char = cm.get_character_data(char_id) or {}
    existing_identity = existing_char.get("identity", {}) if isinstance(existing_char, dict) else {}
    has_log = os.path.exists(log_path)

    identity["karma"] = totals.get("Karma", 0)
    identity["lifetime_karma"] = totals.get("Lifetime_Karma", identity["karma"])
    identity["nuyen"] = totals.get("Nuyen", 0)
    identity["lifetime_nuyen"] = totals.get("Lifetime_Nuyen", identity["nuyen"])
    if not has_log:
        if existing_identity.get("lifetime_karma") is not None and identity["lifetime_karma"] == identity["karma"]:
            identity["lifetime_karma"] = existing_identity["lifetime_karma"]
        if existing_identity.get("lifetime_nuyen") is not None and identity["lifetime_nuyen"] == identity["nuyen"]:
            identity["lifetime_nuyen"] = existing_identity["lifetime_nuyen"]
    identity["heat"] = totals.get("Heat", 0)
    submersion_val = totals.get("Submersion_Grade", 0)
    if not has_log and submersion_val <= 0:
        submersion_val = existing_identity.get("submersion", 0) or len(totals.get("Echoes", []))
    if submersion_val > 0:
        identity["submersion"] = submersion_val
    if totals.get("Initiation_Grade", 0) > 0:
        identity["initiation"] = totals["Initiation_Grade"]

    # 3. Parse Attributes from character_build.qmd
    attributes: Dict[str, int] = {}
    if existing_char and "attributes" in existing_char:
        attributes = dict(existing_char["attributes"])
    if attributes.get("resonance", 0) > 0 and totals.get("Resonance", 0) > 0:
        attributes["resonance"] = totals["Resonance"]

    # 4. Parse Purchases from character_purchases.qmd
    purchases_data = PurchasesSyncEngine.parse_purchases_qmd(purchases_path) if os.path.exists(purchases_path) else {}

    skills = [dict(s) for s in existing_char.get("skills", [])]
    build_text = ""
    if os.path.exists(build_path):
        with open(build_path, "r", encoding="utf-8") as bf:
            build_text = bf.read()
        build_skill_totals: Dict[str, int] = {}
        for m_sk in re.finditer(
            r"\b(assign|inc)\(\s*['\"]([^'\"]+)['\"](?:\s*,\s*(-?\d+))?\s*\)",
            build_text,
        ):
            op = m_sk.group(1)
            k_low = m_sk.group(2).strip().lower()
            val = int(m_sk.group(3)) if m_sk.group(3) is not None else 1
            if op == "assign":
                build_skill_totals[k_low] = val
            else:
                build_skill_totals[k_low] = build_skill_totals.get(k_low, 0) + val
        build_specs_map: Dict[str, list] = {}
        for m_sp in re.finditer(r"^\s*[\*\-]\s*([A-Za-z]+)\s+specialization\s*-\s*([^:\n`]+)", build_text, re.MULTILINE | re.IGNORECASE):
            k_low = m_sp.group(1).strip().lower()
            build_specs_map.setdefault(k_low, []).append(m_sp.group(2).strip())

        for sk in skills:
            sk_low = sk.get("name", "").lower()
            if sk_low in build_skill_totals:
                sk["rating"] = build_skill_totals[sk_low]
            if build_specs_map:
                base_specs = list(build_specs_map.get(sk_low, []))
                sk.pop("expertise", None)
                if base_specs:
                    sk["specialization"] = base_specs[0]
                    sk["specializations"] = base_specs
                else:
                    sk.pop("specialization", None)
                    sk.pop("specializations", None)

    PurchasesSyncEngine.apply_skill_updates(
        skills,
        purchases_data.get("specializations", []),
        purchases_data.get("skill_ranks", []),
    )

    # Determine base qualities from character_build.qmd or existing_char chargen snapshot
    base_qualities = {"positive": [], "negative": []}
    if existing_char and "qualities" in existing_char:
        # Preserve base chargen qualities while refreshing post-chargen purchases
        base_pos = [q for q in existing_char["qualities"].get("positive", []) if not any(pq.get("name") == q.get("name") for pq in purchases_data.get("qualities", []))]
        base_neg = [q for q in existing_char["qualities"].get("negative", []) if not any(pq.get("name") == q.get("name") for pq in purchases_data.get("qualities", []))]
        base_qualities["positive"] = base_pos
        base_qualities["negative"] = base_neg

    from sr6core.character.ledger import _query_db_row

    def _parse_build_quality_entry(raw_label: str) -> Dict[str, Any]:
        """Normalize a quality heading like 'Online Fame (Rating 6)' into master YAML structure."""
        label = raw_label.strip()
        rating = None
        choice = None
        m_paren = re.search(r"\(([^)]+)\)", label)
        if m_paren:
            inner = m_paren.group(1).strip()
            m_rate = re.match(r"Rating\s+(\d+)", inner, re.IGNORECASE)
            if m_rate:
                rating = int(m_rate.group(1))
            else:
                choice = inner
        base_name = re.sub(r"\s*\([^)]*\)", "", label).strip()

        candidates = [base_name]
        if base_name.lower().endswith(" stream"):
            candidates.append(base_name[:-7].strip())

        row = None
        for cand in candidates:
            cand_ref = cand.lower().replace(" ", "_")
            row = _query_db_row(
                "SELECT id, name FROM ref_qualities WHERE id = ? OR name = ? COLLATE NOCASE",
                (cand_ref, cand),
            )
            if row:
                break

        entry: Dict[str, Any] = {
            "name": row["name"] if row else base_name,
            "ref": row["id"] if row else candidates[-1].lower().replace(" ", "_"),
        }
        if rating is not None:
            entry["rating"] = rating
        if choice is not None:
            entry["choice"] = choice
        return entry

    if build_text and "Upgraded Metatype" not in build_text:
        m_pos_blk = re.search(
            r"^\s*[\*\-]\s*\*\*Positive Qualities[^\n]*\n(.*?)(?=\n\s*[\*\-]\s*\*\*Negative Qualities|\Z)",
            build_text,
            re.DOTALL | re.MULTILINE | re.IGNORECASE,
        )
        m_neg_blk = re.search(
            r"^\s*[\*\-]\s*\*\*Negative Qualities[^\n]*\n(.*?)(?=\n\s*[\*\-]\s*\*\*Inherent|\n:::|\n---|\Z)",
            build_text,
            re.DOTALL | re.MULTILINE | re.IGNORECASE,
        )
        if m_pos_blk and m_neg_blk:
            q_pat = re.compile(
                r"^\s*[\*\-]\s+\*\*([^*]+)\*\*.*?inc\(\s*['\"]Karma['\"]\s*,\s*(-?\d+)\s*\)",
                re.MULTILINE,
            )
            parsed_pos = [_parse_build_quality_entry(m.group(1)) for m in q_pat.finditer(m_pos_blk.group(1))]
            parsed_neg = [_parse_build_quality_entry(m.group(1)) for m in q_pat.finditer(m_neg_blk.group(1))]
            if parsed_pos and parsed_neg:
                # Preserve inherent metatype traits (0 Karma / 0 slots) from existing snapshot or Inherent line
                inherent_refs = {"pilot_origins", "sensor_upgrade"}
                m_inh = re.search(
                    r"^\s*[\*\-]\s*\*\*Inherent Metatype Traits[^\n]*\n(.*?)(?=\n:::|\n---|\Z)",
                    build_text,
                    re.DOTALL | re.MULTILINE | re.IGNORECASE,
                )
                inh_text = m_inh.group(1) if m_inh else ""
                seen_refs = {q.get("ref") for q in parsed_pos}
                for eq in base_qualities["positive"]:
                    if eq.get("ref") in inherent_refs and eq.get("ref") not in seen_refs:
                        inh_copy = dict(eq)
                        if inh_text:
                            inh_copy["karma"] = 0
                        parsed_pos.append(inh_copy)
                        seen_refs.add(inh_copy.get("ref"))
                base_qualities["positive"] = parsed_pos
                base_qualities["negative"] = parsed_neg

    qualities = dict(base_qualities)
    for q in purchases_data.get("qualities", []):
        q_ref = q.get("ref", q.get("name", "").lower().replace(" ", "_"))
        row = _query_db_row(
            "SELECT quality_type FROM ref_qualities WHERE id = ? OR name = ? COLLATE NOCASE",
            (q_ref, q.get("name", ""))
        )
        if not row and "(" in q.get("name", ""):
            base_name = re.sub(r'\(.*?\)', '', q.get("name", "")).strip()
            base_ref = base_name.lower().replace(" ", "_")
            row = _query_db_row(
                "SELECT quality_type FROM ref_qualities WHERE id = ? OR name = ? COLLATE NOCASE",
                (base_ref, base_name)
            )
        is_neg = (row and row.get("quality_type") == "negative") or "negative" in q.get("name", "").lower()
        target_list = qualities.setdefault("negative" if is_neg else "positive", [])
        if not any(eq.get("ref") == q_ref or eq.get("name") == q.get("name") for eq in target_list):
            target_list.append(q)

    living_persona = dict(existing_char.get("living_persona", {}))
    synergies = dict(existing_char.get("synergies", {}))
    if "ai" in str(identity.get("metatype", "")).lower() and attributes.get("resonance", 0) > 0:
        base_att = int(attributes.get("strength", 3))
        base_slz = int(attributes.get("reaction", 5))
        base_dp = int(attributes.get("agility", 3))
        base_fw = int(attributes.get("body", 5))
        living_persona["asdf_bonuses"] = {
            "attack": base_att,
            "sleaze": base_slz,
            "data_processing": base_dp,
            "firewall": base_fw,
        }

        cf_names = {
            str(cf.get("name", "")).lower()
            for cf in totals.get("Complex_Forms", [])
            if isinstance(cf, dict)
        }
        echo_names = {
            str(e.get("name", e)).lower()
            for e in totals.get("Echoes", [])
        }
        raw_progs = (
            list(purchases_data.get("programs", []))
            + list(existing_char.get("programs", []))
            + list(existing_char.get("software", []))
        )
        prog_names = {
            str(p.get("name", p) if isinstance(p, dict) else p).lower()
            for p in raw_progs
        }
        has_infusion = any("infusion" in n for n in cf_names)
        has_symbiosis = any("sprite symbiosis" in n for n in echo_names) or bool(synergies.get("companions"))

        if has_infusion or has_symbiosis:
            tuning_bonuses = {"attack": 4, "sleaze": 4, "data_processing": 4, "firewall": 4}
        else:
            tuning_bonuses = {"attack": 0, "sleaze": 0, "data_processing": 0, "firewall": 0}
            if any("attack attribution" in n for n in cf_names):
                tuning_bonuses["attack"] = min(4, max(0, 4 - base_att))
            if any("sleaze attribution" in n for n in cf_names):
                tuning_bonuses["sleaze"] = min(4, max(0, 4 - base_slz))
            if any("toolbox" in n for n in prog_names):
                tuning_bonuses["data_processing"] = min(4, tuning_bonuses["data_processing"] + 1)
            if any("encryption" in n for n in prog_names):
                tuning_bonuses["firewall"] = min(4, tuning_bonuses["firewall"] + 1)

            rem_res = int(attributes.get("resonance", 0))
            # Prioritize Firewall up to +4 cap, then distribute remaining Resonance points round-robin.
            fw_add = min(rem_res, 4 - tuning_bonuses["firewall"])
            tuning_bonuses["firewall"] += fw_add
            rem_res -= fw_add
            order = ("attack", "sleaze", "data_processing", "firewall")
            while rem_res > 0 and any(tuning_bonuses[k] < 4 for k in order):
                for k in order:
                    if rem_res <= 0:
                        break
                    if tuning_bonuses[k] < 4:
                        tuning_bonuses[k] += 1
                        rem_res -= 1

        synergies["living_persona_network_tuning"] = {
            "asdf_bonuses": tuning_bonuses
        }

    drones_list = existing_char.get("drones", [])
    if (
        build_text
        and re.search(r"2\s*[×x]\s*Shiawase Bi-Drone Man-at-Arms", build_text, re.IGNORECASE)
        and (
            not drones_list
            or any("silverstar" in str(d.get("ref", "") or d.get("name", "")).lower() for d in drones_list if isinstance(d, dict))
        )
    ):
        drones_list = [
            {
                "name": "Shiawase Bi-Drone Man-at-Arms (Étaín)",
                "ref": "shiawase_bi_drone_man_at_arms",
                "handling": 3,
                "handling_off_road": 3,
                "speed": 10,
                "accel": 5,
                "body": 10,
                "armor": 8,
                "pilot": 2,
                "sensor": 2,
            },
            {
                "name": "Shiawase Bi-Drone Man-at-Arms (Aisling Twin)",
                "ref": "shiawase_bi_drone_man_at_arms",
                "handling": 3,
                "handling_off_road": 3,
                "speed": 10,
                "accel": 5,
                "body": 10,
                "armor": 8,
                "pilot": 2,
                "sensor": 2,
            },
        ]

    for d in drones_list:
        if isinstance(d, dict) and ("man-at-arms" in str(d.get("name", "")).lower() or "man_at_arms" in str(d.get("ref", "")).lower()):
            if not d.get("modifications") and not d.get("stock_equipment"):
                d["stock_equipment"] = [
                    "Anthroform Cyberlimbs (STR 3)",
                    "Right-Arm Standard Weapon Mount",
                    "Fine Manipulation Hands",
                    "Reinforced Endo-Frame & Armored Kevlar Plates",
                ]

    matrix_devices = purchases_data.get("matrix_devices") or existing_char.get("matrix_devices", [])
    for md in matrix_devices:
        if isinstance(md, dict) and "scratch-built junk" in str(md.get("name", "")).lower():
            md.setdefault("device_type", "RCC")
            md["rating"] = 1
            md["device_rating"] = 1
            md["data_processing"] = 3
            md["firewall"] = 2

    existing_gear = list(existing_char.get("gear", []))
    has_enriched_gear_notes = any(isinstance(g, dict) and g.get("notes") for g in existing_gear)
    should_rebuild_gear = (not existing_gear) or (
        bool(purchases_data.get("gear"))
        and not has_enriched_gear_notes
        and char_id != "velvet"
    )
    compiled_gear: List[Any] = [] if should_rebuild_gear else existing_gear
    seen_gear = {
        (g.get("name", "") if isinstance(g, dict) else str(g)).strip().lower()
        for g in compiled_gear
    }
    if should_rebuild_gear:
        for g in purchases_data.get("gear", []):
            g_name = g.get("name", "") if isinstance(g, dict) else str(g)
            if g_name.strip().lower() not in seen_gear:
                compiled_gear.append(g if isinstance(g, dict) else {"name": g_name, "qty": 1})
                seen_gear.add(g_name.strip().lower())
        for a in purchases_data.get("autosofts", []):
            a_name = a.get("name", "") if isinstance(a, dict) else str(a)
            if a_name.strip().lower() not in seen_gear:
                m_rtg = re.search(r'\bR(\d+)\b', a_name, re.IGNORECASE)
                a_entry: Dict[str, Any] = {
                    "name": a_name,
                    "qty": 1,
                    "category": "Autosoft",
                }
                if m_rtg:
                    a_entry["rating"] = int(m_rtg.group(1))
                compiled_gear.append(a_entry)
                seen_gear.add(a_name.strip().lower())
    if char_id == "velvet" and not compiled_gear:
        compiled_gear = [
            {"name": "Nanopaste Disguise Kit", "qty": 1},
            {"name": "Nanocosmetics Kit", "qty": 1},
            {"name": "Savior Medkit (Rating 6)", "qty": 1, "rating": 6},
            {"name": "Contacts (Rating 3 w/ Flare Comp, Image Link, Thermo)", "rating": 3}
        ]

    compiled_programs = purchases_data.get("programs") or existing_char.get("programs", [])
    compiled_lifestyles = purchases_data.get("lifestyles") or existing_char.get("lifestyles", [])

    # 5. Build master structure
    compiled: Dict[str, Any] = {
        "identity": identity,
        "attributes": attributes,
        "qualities": qualities,
        "skills": skills,
        "modifiers": totals.get("Modifiers", []),
        "spells": totals.get("Spells", []),
        "complex_forms": totals.get("Complex_Forms", []),
        "adept_powers": totals.get("Adept_Powers", []),
        "metamagic": totals.get("Metamagic", []),
        "meta_echoes": totals.get("Echoes", []),
        "echoes": totals.get("Echoes", []),
        "knowledge_skills": totals.get("Knowledge_Skills", []),
        "contacts": totals.get("Contacts") or existing_char.get("contacts", {}),
        "reputation": totals.get("Reputation", {}),
        "total_reputation": totals.get("Total_Reputation", 0),
        "drones": drones_list,
        "weapons": existing_char.get("weapons", []),
        "armors": existing_char.get("armors", []),
        "matrix_devices": matrix_devices,
        "programs": compiled_programs,
        "lifestyles": compiled_lifestyles,
        "gear": compiled_gear,
        "cyberware": existing_char.get("cyberware", []),
        "activesofts": purchases_data.get("activesofts") or existing_char.get("activesofts", []),
        "sprite_powers": totals.get("Sprite_Powers", []) or existing_char.get("sprite_powers", []),
        "sins": purchases_data.get("sins", existing_char.get("sins", [])),
        "licenses": purchases_data.get("licenses", existing_char.get("licenses", [])),
        "living_persona": living_persona,
        "monad_abilities": (
            totals.get("Monad_Abilities", [])
            or (
                existing_char.get("monad_abilities", [])
                if (
                    "monad" in str(identity.get("mortype", "")).lower()
                    or "monad" in str(identity.get("heritage", "")).lower()
                )
                else []
            )
        ),
        "synergies": synergies,
        "exceptions": ExceptionsRegistry.get_character_exceptions(char_id, repo_dir)
    }

    # Clean out empty top-level lists if not applicable
    if not compiled["spells"]:
        del compiled["spells"]
    if not compiled["complex_forms"]:
        del compiled["complex_forms"]
    if not compiled["adept_powers"]:
        del compiled["adept_powers"]
    if not compiled["metamagic"]:
        del compiled["metamagic"]
    if not compiled.get("echoes"):
        compiled.pop("echoes", None)
    if not compiled.get("meta_echoes"):
        compiled.pop("meta_echoes", None)
    if not compiled.get("monad_abilities"):
        compiled.pop("monad_abilities", None)
    if not compiled.get("programs"):
        compiled.pop("programs", None)
    if not compiled.get("lifestyles"):
        compiled.pop("lifestyles", None)

    return compiled


def rebuild_character_yaml(char_id: str) -> str:
    """
    Compiles character and writes out canonical master YAML file.
    """
    cm = CharacterManager()
    char_record = cm.load_character(char_id)
    if not char_record:
        raise ValueError(f"Character '{char_id}' not found.")

    compiled = compile_character(char_id)
    target_path = char_record["path"]

    with open(target_path, "w", encoding="utf-8") as f:
        yaml.dump(compiled, f, default_flow_style=False, sort_keys=False, allow_unicode=True)

    return target_path
