"""
Rules Computation & Resolution Engine for SR6.
Bridges SQLite RulesDB, frontmatter parsing, namespace scoping, and rules resolution.
Exposes high-level Markdown table renderers for Quarto rules chapters and dossiers.
"""

import os
import re
import json
import xml.etree.ElementTree as ET
from typing import Dict, Any, List, Optional, Set

from sr6core.rules.db import RulesDB, DEFAULT_DB_PATH
from sr6core.character.manager import CharacterManager
from sr6core.rules.modifiers import ModifierEngine
from sr6core.rules.vehicles import parse_vehicle_modifications, calculate_drone_action_pools, format_vehicle_mod_tables


def normalize_name(name: str) -> str:
    """Normalizes string for fuzzy rule lookup (lowercase, stripped punctuation)."""
    if not name:
        return ""
    return re.sub(r'[^a-z0-9]', '', str(name).lower())


class RulesEngine:
    def __init__(self, db_path: str = DEFAULT_DB_PATH):
        self.db = RulesDB(db_path=db_path)

    def search_rules(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        return self.db.search_rules(query, limit=limit)

    def get_rule(self, rule_id: str) -> Optional[Dict[str, Any]]:
        return self.db.query_rule(rule_id)


CANONICAL_SUPPLEMENT_WEAPONS: Dict[str, Dict[str, Any]] = {
    "red_fox": {
        "id": "red_fox",
        "name": "rEVOlution Arms Red Fox",
        "category": "Energy Weapons",
        "dv": "6P",
        "ar": [14, 16, 16, 9, None],
        "mode": "SA/BF",
        "ammo": "30(c)",
        "source": "Firing Squad p. 116"
    },
    "crimson_wasp": {
        "id": "crimson_wasp",
        "name": "rEVOlution Arms Crimson Wasp",
        "category": "Energy Weapons",
        "dv": "5P",
        "ar": [16, 14, 11, 6, None],
        "mode": "SA",
        "ammo": "15(c)",
        "source": "Firing Squad p. 116"
    },
    "tesla_coil": {
        "id": "tesla_coil",
        "name": "Lightning Breath",
        "category": "Cyberweapons",
        "dv": "5S(e)",
        "ar": [8, 10, None, None, None],
        "mode": "SS",
        "ammo": "5(c)",
        "source": "Body Shop p. 49 / SR6 Core p. 117",
        "notes": "Tesla Coil (single target / Straight). Straight spray attack. Max 20m. Direct stream (first valid target in line of fire)."
    },
    "tesla_coil_straight": {
        "id": "tesla_coil_straight",
        "name": "Lightning Breath",
        "category": "Cyberweapons",
        "dv": "5S(e)",
        "ar": [8, 10, None, None, None],
        "mode": "SS",
        "ammo": "5(c)",
        "source": "Body Shop p. 49 / SR6 Core p. 117",
        "notes": "Tesla Coil (single target / Straight). Straight spray attack. Max 20m. Direct stream (first valid target in line of fire)."
    },
    "tesla_coil_wobbly": {
        "id": "tesla_coil_wobbly",
        "name": "Mega Lightning Breath",
        "category": "Cyberweapons",
        "dv": "4S(e)",
        "ar": [10, 12, None, None, None],
        "mode": "SS",
        "ammo": "5(c)",
        "source": "Body Shop p. 49 / SR6 Core p. 117",
        "notes": "Tesla Coil (narrow cone / Wobbly). Wobbly spray attack (+2 AR, -1 DV). 8.58° apex cone (3m wide @ 20m). Optional Wild Die."
    },
    "tesla_coil_sweeping": {
        "id": "tesla_coil_sweeping",
        "name": "Giga Lightning Breath",
        "category": "Cyberweapons",
        "dv": "2S(e)",
        "ar": [12, 14, None, None, None],
        "mode": "SS",
        "ammo": "5(c)",
        "source": "Body Shop p. 49 / SR6 Core p. 117",
        "notes": "Tesla Coil (wide cone / Sweeping). Sweeping spray attack (+4 AR, -3 DV). 28.07° apex cone (10m wide @ 20m). Optional Wild Die."
    },
    "drone_martial_arts": {
        "id": "drone_martial_arts",
        "name": "Drone Martial Arts",
        "category": "Melee",
        "dv": "8P",
        "ar": [33, None, None, None, None],
        "mode": "Melee",
        "ammo": "—",
        "source": "Core Rulebook p. 201 / Double Clutch p. 144",
        "notes": "Vehicle Ramming w/ Ram Plate (Shiawase Man-at-Arms). Attack roll: Piloting test (Maneuvering 7 + Pilot/RES vs. Defense). AR = Piloting (7) + Sensor (11 passive / 17 Enlightened) + Ram Plate Body (15) = 33 (39 sustained). Base DV = BOD/2 = 8P (+1/Speed Interval). Ram Plate moves blowback damage to BOD/8 (vehicles) and BOD/16 (non-vehicles)."
    }
}


def get_weapon_stats(item_id: str, db_path: str = DEFAULT_DB_PATH) -> Optional[Dict[str, Any]]:
    """
    Queries rules_index.db for weapon combat stats.
    Returns dictionary with id, name, dv, ar (list of int/None), mode, ammo, source.
    """
    import xml.etree.ElementTree as ET
    search_term = item_id.lower().replace("_", " ")
    row = None
    try:
        db = RulesDB(db_path=db_path)
        cursor = db.conn.cursor()

        row = cursor.execute(
            """SELECT id, name, category, damage, ap, attack_rating, modes, ammo, cost, source, raw_xml 
               FROM ref_weapons 
               WHERE id = ? OR lower(id) = ? OR lower(name) = ? OR lower(name) LIKE ?""",
            (item_id, item_id.lower(), item_id.lower(), f"%{search_term}%")
        ).fetchone()

        if not row:
            row = cursor.execute(
                """SELECT id, name, category, source, raw_xml FROM ref_gear 
                   WHERE id = ? OR lower(id) = ? OR lower(name) = ? OR lower(name) LIKE ?""",
                (item_id, item_id.lower(), item_id.lower(), f"%{search_term}%")
            ).fetchone()
    except Exception:
        row = None

    if not row:
        for k, v in CANONICAL_SUPPLEMENT_WEAPONS.items():
            if item_id.lower() in [k, v["name"].lower()] or search_term in v["name"].lower():
                return dict(v)
        return None

    w_id = row["id"]
    name = row["name"]
    category = row["category"]
    source = row["source"]
    raw_xml = row["raw_xml"]

    dmg = row["damage"] if "damage" in row.keys() and row["damage"] and row["damage"] != "-" else "0P"
    mode = row["modes"] if "modes" in row.keys() and row["modes"] and row["modes"] != "-" else "SS"
    ammo = row["ammo"] if "ammo" in row.keys() and row["ammo"] and row["ammo"] != "-" else "—"

    attack_list = []
    if "attack_rating" in row.keys() and row["attack_rating"] and row["attack_rating"] != "-":
        for p in str(row["attack_rating"]).replace("–", "-").split("/"):
            attack_list.append(int(p.strip()) if p.strip().isdigit() else None)

    if raw_xml and (dmg in ["0P", "-", "—", ""] or not attack_list):
        try:
            root = ET.fromstring(raw_xml)
            weapon_node = root.find(".//weapon")
            if weapon_node is None:
                weapon_node = root.find(".//firearm")
            if weapon_node is not None:
                if dmg in ["0P", "-", "—", ""]:
                    dmg = weapon_node.get("dmg", weapon_node.get("damage", "0P"))
                attack_raw = weapon_node.get("attack", weapon_node.get("ar", ""))
                if attack_raw and not attack_list:
                    for p in attack_raw.rstrip(",").split(","):
                        attack_list.append(int(p) if p.isdigit() else None)
                if mode in ["SS", "-", ""]:
                    mode = weapon_node.get("mode", weapon_node.get("modes", "SS"))
                if ammo in ["—", "-", ""]:
                    ammo = weapon_node.get("ammo", "—")
        except Exception:
            pass

    return {
        "id": w_id,
        "name": name,
        "category": category,
        "source": source.replace("_", " ").title().replace(" P.", " p.") if source else "SR6 Core",
        "dv": dmg,
        "ar": attack_list,
        "mode": mode,
        "ammo": ammo
    }


def render_weapon_card(item_id: str, db_path: str = DEFAULT_DB_PATH) -> str:
    """
    Queries rules_index.db for weapon combat stats and renders an HTML callout box.
    Ignores purchase attributes (cost/avail) and displays combat stats & source.
    """
    w = get_weapon_stats(item_id, db_path=db_path)
    if not w:
        return f"*(Weapon '{item_id}' not found in database)*"

    ar_str = " / ".join([str(x) if x is not None else "—" for x in w["ar"]]) if w["ar"] else "—"

    callout = (
        f'::: {{.callout-note icon=false title="{w["name"]} [{w["category"].upper()}]"}}\n'
        f'**Combat Stats**: **ID**: `{w["id"]}` | **DV**: {w["dv"]} | **AR**: {ar_str} | **Mode**: {w["mode"]} | **Ammo**: {w["ammo"]}  \n'
        f'**Citation**: *{w["source"]}*\n'
        f':::\n'
    )
    return callout


def render_rule_card(rule_id: str, db_path: str = DEFAULT_DB_PATH) -> str:
    """
    Queries rules_index.db for a rules vault entry by ID or topic (e.g. 'KK-0044')
    and renders an HTML callout box with its content and citation.
    """
    db = RulesDB(db_path=db_path)
    rule = db.query_rule(rule_id)
    if not rule:
        matches = db.search_rules(rule_id, limit=1)
        if matches:
            rule = matches[0]

    if not rule:
        return f"*(Rule '{rule_id}' not found in Rules Vault)*"

    topic = rule.get("topic", rule_id)
    source = rule.get("source", "SR6 Core")
    page = rule.get("page", "N/A")
    raw_content = rule.get("content", "")

    # Strip YAML frontmatter if present
    content_body = raw_content
    if content_body.startswith("---"):
        end_idx = content_body.find("---", 3)
        if end_idx != -1:
            content_body = content_body[end_idx + 3:].strip()

    # Remove H2 header title if redundant
    content_body = re.sub(r"^##\s+.*\n+", "", content_body).strip()

    callout = (
        f'::: {{.callout-note icon=false title="{topic}"}}\n'
        f'{content_body}\n\n'
        f'**Citation**: *{source}* (p. {page})\n'
        f':::\n'
    )
    return callout


# ============================================================================
# High-Level Quarto Chapter Table Renderers & Character Bridges
# ============================================================================

def get_drone_statblock_table(char_id: str, drone_identifier: str) -> str:
    """Renders a Markdown stat block table for a vehicle/drone with all applied modification math."""
    cm = CharacterManager()
    char = cm.load_character(char_id)
    if not char:
        return f"*(Character '{char_id}' not found)*"

    data = char["data"]
    drones = data.get("drones", []) + data.get("vehicles", [])
    target_drone = None
    for d in drones:
        if isinstance(d, dict):
            name = d.get("name", "").lower()
            ref = d.get("ref", "").lower()
            if drone_identifier.lower() in name or drone_identifier.lower() in ref:
                target_drone = d
                break

    if not target_drone:
        return f"*(Drone '{drone_identifier}' not found in character dossier)*"

    profile = parse_vehicle_modifications(target_drone, char_data=data)
    
    rows = [
        "| SR6 Attribute | Rating / Value | Applied Modifiers Math & Notes |",
        "| :--- | :---: | :--- |",
        f"| **Handling (HND)** | **{profile['handling_str']}** | On/Off-Road Ground Handling / Rotor Assembly |",
        f"| **Acceleration (ACC)** | **{profile['accel_str']}** | On/Off-Road Acceleration / Rotor Assembly |",
        f"| **Top Speed (SPD) / Interval** | **{profile['speed_str']}** | Top Speed & Interval |",
        f"| **Body (BOD)** | **{profile['augmented_body']}** | Base {profile['base_body']} + Modifications |",
        f"| **Armor (ARM)** | **{profile['augmented_armor']}** | Base {profile['base_armor']} + Armor Increase / Ballistics Suite |",
        f"| **Pilot (PLT)** | **{profile['pilot_str']}** | Base {profile['base_pilot']} | Override when inhabited |",
        (
            f"| **Sensor (SEN)** | **{profile['sensor_str']}** | "
            + (
                f"Base {profile['base_sensor']} + Enhanced Sensors (Rating {profile['hardware_sensor']})"
                if profile["hardware_sensor"] > profile["base_sensor"]
                else f"Base {profile['base_sensor']}"
            )
            + (" + Home Device (+1)" if profile.get("is_home_device") else "")
            + " + Sensor Upgrade (+1) |"
        )
    ]
    if profile.get("mobility_str"):
        rows.append(f"| **Propulsion Modes** | **{profile['mobility_str']}** | Secondary & Special Propulsion Profiles |")
    attr_table = "\n".join(rows)

    drone_name = target_drone.get("name", "Drone")
    mod_tables = format_vehicle_mod_tables(profile.get("mod_slots", {}), drone_name=drone_name)
    if mod_tables:
        return attr_table + "\n\n" + mod_tables
    return attr_table


def get_drone_action_table(char_id: str, drone_identifier: str = "butler", mode: str = "inhabited_override") -> str:
    """Renders a Markdown table of the 5 standardized drone action pools for a given mode."""
    cm = CharacterManager()
    char = cm.load_character(char_id)
    if not char:
        return f"*(Character '{char_id}' not found)*"

    data = char["data"]
    drones = data.get("drones", []) + data.get("vehicles", [])
    target_drone = None
    for d in drones:
        if isinstance(d, dict):
            name = d.get("name", "").lower()
            ref = d.get("ref", "").lower()
            if drone_identifier.lower() in name or drone_identifier.lower() in ref:
                target_drone = d
                break

    if not target_drone and drones:
        target_drone = drones[0]

    pools = calculate_drone_action_pools(data, target_drone or {}, mode=mode)
    
    rows = [
        "| Drone Action / Test | Base Skill & Attributes | Applied Modifiers Math | Final Dice Pool |",
        "| :--- | :---: | :--- | :---: |",
        f"| **Drone Piloting / Maneuvering** | Maneuvering + Pilot | {pools['piloting']['breakdown']} | **{pools['piloting']['pool']}d6** |",
        f"| **Drone Weapon Attack (Gunnery)** | Targeting + Sensor/DP | {pools['gunnery']['breakdown']} | **{pools['gunnery']['pool']}d6** |",
        f"| **Drone Evasion (Defense Test)** | Evasion + Pilot/Sleaze | {pools['evasion']['breakdown']} | **{pools['evasion']['pool']}d6** |",
        f"| **Drone Perception Test** | Clearsight + Sensor | {pools['perception']['breakdown']} | **{pools['perception']['pool']}d6** |",
        f"| **Drone Stealth Test** | Stealth + Pilot/DP | {pools['stealth']['breakdown']} | **{pools['stealth']['pool']}d6** |"
    ]
    return "\n".join(rows)


def get_matrix_action_table(char_id: str) -> str:
    """
    Renders a Markdown table of standardized Matrix Action Pools with transparent
    SRMG component breakdowns, applied modifiers math, total dice pools, and bought hits.
    """
    cm = CharacterManager()
    char = cm.load_character(char_id)
    if not char:
        return f"*(Character '{char_id}' not found)*"

    data = char["data"]
    pools = ModifierEngine.get_matrix_action_pools(data)

    rows = [
        "| Action Category / Test | Base Stat + Skill | Applied Modifiers Math | Final Dice Pool | Bought Hits |",
        "| :--- | :---: | :--- | :---: | :---: |"
    ]

    for key, opt in pools.items():
        name_str = f"**{opt.name}**"
        if opt.notes:
            name_str += f"<br>*{opt.notes}*"

        wild_str = f" ({opt.wild_dice} wild)" if opt.wild_dice else ""
        pool_str = f"**{opt.total_pool}d6**{wild_str}"
        hits_str = f"**{opt.bought_hits} Hits**"

        rows.append(
            f"| {name_str} | {opt.get_base_stat_skill_string()} | {opt.get_modifiers_breakdown_string()} | {pool_str} | {hits_str} |"
        )

    return "\n".join(rows)


def get_magic_action_table(char_id: str) -> str:
    """
    Renders a Markdown table of standardized Magic Action Pools with transparent
    SRMG component breakdowns, applied modifiers math, total dice pools, and bought hits.
    """
    cm = CharacterManager()
    char = cm.load_character(char_id)
    if not char:
        return f"*(Character '{char_id}' not found)*"

    data = char["data"]
    pools = ModifierEngine.get_magic_action_pools(data)

    rows = [
        "| Magic Action / Protocol | Base Stat + Skill | Applied Modifiers Math | Final Dice Pool | Bought Hits |",
        "| :--- | :---: | :--- | :---: | :---: |"
    ]

    for key, opt in pools.items():
        name_str = f"**{opt.name}**"
        if opt.notes:
            name_str += f"<br>*{opt.notes}*"

        wild_str = f" ({opt.wild_dice} wild)" if opt.wild_dice else ""
        pool_str = f"**{opt.total_pool}d6**{wild_str}"
        hits_str = f"**{opt.bought_hits} Hits**"

        rows.append(
            f"| {name_str} | {opt.get_base_stat_skill_string()} | {opt.get_modifiers_breakdown_string()} | {pool_str} | {hits_str} |"
        )

    return "\n".join(rows)


def get_sprite_action_table(char_id: str, sprite_level: int = 6) -> str:
    """
    Renders a Markdown table of standardized Technomancer Sprite Actions (Compiling, Registering,
    Decompiling, Resonance Focus [Data Structure per SRM], and Fading Resistance).
    """
    cm = CharacterManager()
    char = cm.load_character(char_id)
    if not char:
        return f"*(Character '{char_id}' not found)*"

    data = char["data"]
    attrs = data.get("attributes", {})
    res = attrs.get("resonance", 6)
    wil = attrs.get("willpower", 5)
    log_val = attrs.get("logic", 5)
    foci = data.get("synergies", {}).get("foci", [])
    focus_bonus = sum(f.get("rating", 0) for f in foci if f.get("applies_to") in ["resonance", "tasking", "all"])

    skills_map = {s["name"].lower(): s for s in data.get("skills", [])}
    task_skill = skills_map.get("tasking", {})
    task_rating = task_skill.get("rating", 6)
    specs = [s.lower() for s in task_skill.get("specializations", [])]
    if task_skill.get("specialization"):
        specs.append(str(task_skill.get("specialization")).lower())
    comp_bonus = 2 if any("compil" in s for s in specs) else 0
    reg_bonus = 2 if any("regist" in s for s in specs) else 0

    compile_pool = res + task_rating + comp_bonus + focus_bonus
    register_pool = res + task_rating + reg_bonus + focus_bonus
    fading_pool = wil + log_val

    comp_spec_str = f" + Spec (+{comp_bonus})" if comp_bonus else ""
    reg_spec_str = f" + Spec (+{reg_bonus})" if reg_bonus else ""

    rows = [
        "| Sprite Protocol / Action | Test Parameters | Applied Modifiers Math | Final Dice Pool | Bought Hits |",
        "| :--- | :---: | :--- | :---: | :---: |",
        f"| **Compile Sprite (L{sprite_level})** | Tasking (Compiling) + Resonance | Base RES ({res}) + Tasking ({task_rating}){comp_spec_str} + Focus (+{focus_bonus}) | **{compile_pool}d6** | **{compile_pool // 4} Hits** |",
        f"| **Register Sprite (L{sprite_level})** | Tasking (Registering) + Resonance | Base RES ({res}) + Tasking ({task_rating}){reg_spec_str} + Focus (+{focus_bonus}) | **{register_pool}d6** | **{register_pool // 4} Hits** |",
        f"| **Resonance Focus (Data Structure)** | Passive (SRM: No Action) | Rating (+{focus_bonus} to Resonance Tests; 0 Fading) | **+{focus_bonus}d6** | **+{focus_bonus // 4} Hits** |",
        f"| **Fading Resistance Test** | WIL ({wil}) + LOG ({log_val}) | Natural Drain/Fading Soak | **{fading_pool}d6** | **{fading_pool // 4} Hits** |"
    ]
    return "\n".join(rows)


def get_social_action_table(char_id: str) -> str:
    """
    Renders a Markdown table of standardized Social / Face Action Pools with transparent
    SRMG component breakdowns, applied modifiers math, total dice pools, and bought hits.
    """
    cm = CharacterManager()
    char = cm.load_character(char_id)
    if not char:
        return f"*(Character '{char_id}' not found)*"

    data = char["data"]
    pools = ModifierEngine.get_social_action_pools(data)

    rows = [
        "| Social Action / Protocol | Base Stat + Skill | Applied Modifiers Math | Final Dice Pool | Bought Hits |",
        "| :--- | :---: | :--- | :---: | :---: |"
    ]

    for key, opt in pools.items():
        name_str = f"**{opt.name}**"
        if opt.notes:
            name_str += f"<br>*{opt.notes}*"

        wild_str = f" ({opt.wild_dice} wild)" if opt.wild_dice else ""
        pool_str = f"**{opt.total_pool}d6**{wild_str}"
        hits_str = f"**{opt.bought_hits} Hits**"

        rows.append(
            f"| {name_str} | {opt.get_base_stat_skill_string()} | {opt.get_modifiers_breakdown_string()} | {pool_str} | {hits_str} |"
        )

    return "\n".join(rows)


def get_tactical_action_table(char_id: str, scene_mode: str = "baseline") -> str:
    """
    Renders a Markdown table of standardized Physical & Tactical Combat Action Pools
    with transparent SRMG component breakdowns, applied modifiers math, total dice pools, and bought hits.
    """
    cm = CharacterManager()
    char = cm.load_character(char_id)
    if not char:
        return f"*(Character '{char_id}' not found)*"

    data = char["data"]
    pools = ModifierEngine.get_tactical_action_pools(data, scene_mode=scene_mode)

    rows = [
        "| Tactical Action / Combat Test | Base Stat + Skill | Applied Modifiers Math | Final Dice Pool | Bought Hits |",
        "| :--- | :---: | :--- | :---: | :---: |"
    ]

    for key, opt in pools.items():
        name_str = f"**{opt.name}**"
        if opt.notes:
            name_str += f"<br>*{opt.notes}*"

        wild_str = f" ({opt.wild_dice} wild)" if opt.wild_dice else ""
        pool_str = f"**{opt.total_pool}d6**{wild_str}"
        hits_str = f"**{opt.bought_hits} Hits**"

        rows.append(
            f"| {name_str} | {opt.get_base_stat_skill_string()} | {opt.get_modifiers_breakdown_string()} | {pool_str} | {hits_str} |"
        )

    return "\n".join(rows)


def get_monad_strategy_table(char_id: str = "venn") -> str:
    """
    Renders a unified strategy table comparing Meatspace Baseline, Close Combat / Parkour,
    Living Persona Matrix Mode, and Monad Boost / Cyberware Overdrive configurations.
    """
    rows = [
        "| Operational Mode | Active Augmentations & State | Effective Attributes | Primary Action Pools & Modifiers | Derived Defenses & Hits |",
        "| :--- | :--- | :--- | :--- | :--- |",
        "| **1. Meatspace Baseline (Chrome Active, Wireless ON)** | 4 Synthetic Cyberlimbs (AGI+3 enhancements)<br>Redliner (+2 AGI, +2 STR to limbs)<br>Used Skillwires R6 (Wireless ON: +1)<br>Used Skilljack R6<br>Dual Nanohives R3 (6 Active NV Bioamplifiers) | **AGI 7** *(Cyberarms/legs)*<br>**STR 4** *(Cyberarms/legs)*<br>BOD 5, REA 2, LOG 6, INT 5<br>**WIL 8** *(Bio-Response Override)*<br>**CHA 3** *(Neurochem Regulator)* | **Close Combat (Unarmed)**: **15d6** (3 Hits, **5P DV**) *(Activesoft 6 + AGI 7 + Wires 1 + Neural Pattern 1; Bone Density 4P + Neuromuscular Amp +1P)*<br>**Cracking (Matrix Attack)**: **14d6** (3 Hits) *(Activesoft 6 + LOG 6 + Wires 1 + Neocortical Amp 1)*<br>**Electronics (Computer)**: **13d6** (3 Hits, 15d6 Computer) *(Electronics 6 + LOG 6 + Neocortical Amp 1)*<br>**Athletics**: **9d6** (2 Hits) *(Athletics 1 + AGI 7 + Neural Pattern 1)* | **Physical Defense**: **7d6** (1 Hit) *(REA 2 + INT 5)*<br>**Damage Soak**: **9d6** (2 Hits) *(BOD 5 + Bone Density R4)*<br>**Defense Rating**: **6 DR** (SkinShield w/ Hood)<br>**Physical Initiative**: **7 + 1D6**<br>**Condition Monitors**: 11 Phys / 13 Stun (+1 Stun Box via Bio-Response Override) |",
        "| **2. Cyberlimb Overdrive & Leaping Assault** | Overdriving Cyberlimbs (+2 AGI / +2 STR with 1 wild die)<br>Retractable Inline Skates + Gecko Tips / Tape Gloves<br>Hydraulic Jacks R2 + Bulk Mod R4<br>Generates +1 Edge via *Maximum Overdrive* | **AGI 9** *(Overdriven)*<br>**STR 6** *(Overdriven)*<br>WIL 8 | **Close Combat (Flying Kick)**: **17d6** (4 Hits) *(Base 5P + 3 Flying Kick = **8P Base DV** with overdriven cyberlimbs)*<br>**Wall Running / Parkour**: **11d6** *(Athletics + Gecko Tips/Gloves)* | **High-Speed Glide**: 10m/rnd Sprint<br>**Jumping / Flying Kick Threshold**: 1 hit (Hydraulic Jacks R2 -2 threshold)<br>**Falling Absorption**: 4 boxes absorbed |",
        "| **3. Matrix Living Persona (Veronica Co-Processing)** | Monad Living Persona (Whisper Nets: **A:3 S:7 D:6 F:12**)<br>NV 6 Allocated: Firewall (+4) then Sleaze (+2)<br>Hot-Sim VR Matrix Inhabitation | LOG 6<br>INT 5<br>WIL 8<br>CHA 3 | **Offensive Cracking**: **14d6** (3 Hits) *(Activesoft 6 + LOG 6 + Wires 1 + Neocortical Amp 1)*<br>**Electronics (Computer)**: **13d6** (3 Hits, 15d6 Computer)<br>**Matrix Perception**: **11d6** (2 Hits)<br>**Matrix AR / DR**: **10 AR / 18 DR** | **Full Matrix Defense**: **20d6** (5 Hits) *(WIL 8 + FW 12)*<br>**Matrix Initiative**: **12 + 3D6 (Hot-Sim VR)**<br>**Matrix Soak**: **12d6** (Firewall 12) |",
        "| **4. Monad Physical Attribute Boost & Action Economy** | **Monad NV Boost**: Minor Action, NV test (6 dice). Each hit adds +1 to a Physical Attribute or +1 Minor Action.<br>Rolling $\\ge 3$ hits adds **+4 Minor Actions** for duration.<br>With 4-Edge boost rolls 13 exploding dice. | **AGI 7–9**<br>**STR 4–6**<br>NV 6 | **Action Economy Breakdown**:<br>* **Start of Turn**: **1 Major + 5 Minor Actions** (turn-start cap: excess above 5 lost).<br>* **In-Turn Trade**: Can trade 4 Minors for 1 Major *after* turn begins $\\rightarrow$ **2 Major + 1 Minor Actions**, or use Minors for movement, overdrive, defense, or cellular healing.<br>**Rapid Cellular Healing**: NV test reduces damage boxes | **Exhaustion Risk**: After boost ends, NV temporarily decreases by total boost for 1 minute (20 combat rounds).<br>**Adrenal Control**: WIL + NV (2) test (10d6) to remain conscious when monitors are full |"
    ]
    return "\n".join(rows)


def get_weapon_attack_table(char_id: str) -> str:
    """
    Renders a Markdown table of standardized weapon attack profiles,
    firing mode options, final effective Attack Ratings (AR), and weapon notes.
    """
    cm = CharacterManager()
    char = cm.load_character(char_id)
    if not char:
        return f"*(Character '{char_id}' not found)*"

    data = char["data"]
    weapons_sec = data.get("weapons", {})
    ranged_list = weapons_sec.get("ranged", []) if isinstance(weapons_sec, dict) else []
    melee_list = weapons_sec.get("close_combat", []) if isinstance(weapons_sec, dict) else []
    
    if isinstance(weapons_sec, list):
        flat_list = weapons_sec
    else:
        flat_list = ranged_list + melee_list

    def format_ar_array(base_ar: list, ar_bonus: int = 0, burst_pen: int = 0, grip_cn_bonus: int = 0) -> str:
        out = []
        for i in range(5):
            val = base_ar[i] if i < len(base_ar) and base_ar[i] is not None else None
            if val is not None and val > 0:
                cn_extra = grip_cn_bonus if i in [0, 1] else 0
                calc = max(0, val + ar_bonus + cn_extra - burst_pen)
                out.append(str(calc))
            else:
                out.append("—")
        return " / ".join(out)

    rows = [
        "| Weapon Name | Mode (Rounds) | Final DV | Final Effective AR (C / N / M / F / E) | Notes & Constraints |",
        "| :--- | :---: | :---: | :---: | :--- |"
    ]

    if char_id.lower() in ["reiko", "yuriko"]:
        # Reiko / Yuriko uses drone-mounted weapon systems
        def format_ar(base_ar: list, ar_bonus: int, burst_pen: int = 0, grip_cn_bonus: int = 0) -> str:
            out = []
            for i in range(5):
                val = base_ar[i] if i < len(base_ar) and base_ar[i] is not None else None
                if val is not None:
                    cn_extra = grip_cn_bonus if i in [0, 1] else 0
                    out.append(str(val + ar_bonus + cn_extra - burst_pen))
                else:
                    out.append("—")
            return " / ".join(out)

        weapons_raw = data.get("weapons", [])
        all_w_list = (
            (weapons_raw.get("ranged", []) + weapons_raw.get("melee", []))
            if isinstance(weapons_raw, dict)
            else (weapons_raw if isinstance(weapons_raw, list) else [])
        )
        has_wasp = any(
            k in str(w.get("name", "")).lower()
            for w in all_w_list if isinstance(w, dict)
            for k in ("crimson wasp", "dual eye lasers", "eye beam")
        )
        has_fox = any("red fox" in str(w.get("name", "")).lower() for w in all_w_list if isinstance(w, dict))

        # 1. Eye-Mounted Laser Array (Crimson Wasp preferred; Red Fox fallback)
        if has_wasp or not has_fox:
            wasp_stat = get_weapon_stats("crimson_wasp") or {"dv": "5P", "ar": [16, 14, 11, 6, None]}
            wasp_base_dv = int(re.sub(r"[^\d]", "", wasp_stat["dv"])) if re.search(r"\d", wasp_stat["dv"]) else 5
            # Link-fired: Base + 1 link-fired (DC p. 143) + 2 smartlink (CRB p. 261 / SRMG v2.4 p. 51) + 1 M-TOC II (FS p. 90) + 2 mount (FS p. 112) = +6 AR, +2 DV (5+ DV weapon)
            wasp_link_ss_ar = format_ar(wasp_stat["ar"], ar_bonus=6, burst_pen=0)
            wasp_link_sa_ar = format_ar(wasp_stat["ar"], ar_bonus=6, burst_pen=1)
            rows.append(f"| **Dual Eye Lasers** | **SS** (1/gun) | {wasp_base_dv + 2}P* | **{wasp_link_ss_ar}** | *FS p. 44 / DC p. 143.* Dual Crimson Wasps (Crimson Wasp Array, 2x Link-Fired in Small Eye Mounts; Costs Minor Action; +2 DV, +1 AR). **1 round/gun** (2 rds total). 1 Wild Die. *Decreases by 2P (to {wasp_base_dv}P) at Medium.* |")
            rows.append(f"| | **SA** (2/gun) | {wasp_base_dv + 3}P* | **{wasp_link_sa_ar}** | Dual Crimson Wasps link-fired array (Drone mount halves SA penalty). **2 rounds/gun** (4 rds total). *Decreases by 2P (to {wasp_base_dv + 1}P) at Medium.* |")

            # 1b. Single Crimson Wasp (Independent - Eye Mount)
            wasp_single_ss_ar = format_ar(wasp_stat["ar"], ar_bonus=5, burst_pen=0)
            wasp_single_sa_ar = format_ar(wasp_stat["ar"], ar_bonus=5, burst_pen=1)
            rows.append(f"| **Eye Beam** | **SS** (1) | {wasp_base_dv}P* | **{wasp_single_ss_ar}** | *FS p. 44.* Single Crimson Wasp (Independent Small Eye Mount; NO Minor Action required). **1 round**. 1 Wild Die. *Decreases by 2P (to 3P) at Medium.* |")
            rows.append(f"| | **SA** (2) | {wasp_base_dv + 1}P* | **{wasp_single_sa_ar}** | Single Crimson Wasp independent mount (Drone mount halves SA penalty). **2 rounds**. *Decreases by 2P (to 4P) at Medium.* |")
        else:
            fox_stat = get_weapon_stats("red_fox") or {"dv": "6P", "ar": [14, 16, 16, 9]}
            fox_base_dv = int(re.sub(r"[^\d]", "", fox_stat["dv"])) if re.search(r"\d", fox_stat["dv"]) else 6
            # Link-fired: Base + 1 link-fired (DC p. 143) + 2 smartlink (CRB p. 261 / SRMG v2.4 p. 51) + 1 M-TOC II (FS p. 90) + 2 mount (FS p. 112) = +6 AR, +2 DV
            fox_link_ss_ar = format_ar(fox_stat["ar"], ar_bonus=6, burst_pen=0)
            fox_link_sa_ar = format_ar(fox_stat["ar"], ar_bonus=6, burst_pen=1)
            fox_link_bf_ar = format_ar(fox_stat["ar"], ar_bonus=6, burst_pen=2)
            rows.append(f"| **Red Fox Array (2x Link-Fired)** | **SS** (1/gun) | {fox_base_dv + 2}P* | **{fox_link_ss_ar}** | Link-fired 2x Red Foxes in Eye Mounts (Costs Minor Action; +2 DV, +1 AR). **1 round/gun** (2 rds total). 1 Wild Die. *Decreases by 3P at Medium. |")
            rows.append(f"| | **SA** (2/gun) | {fox_base_dv + 3}P* | **{fox_link_sa_ar}** | Link-fired array (Drone mount halves SA penalty). **2 rounds/gun** (4 rds total). *Decreases by 3P at Medium. |")
            rows.append(f"| | **BF** (4/gun) | {fox_base_dv + 4}P* | **{fox_link_bf_ar}** | Link-fired array (Drone mount halves BF penalty). **4 rounds/gun** (8 rds total). *Decreases by 3P at Medium. |")

            # 1b. Single Red Fox (Independent - Eye Mount)
            fox_single_ss_ar = format_ar(fox_stat["ar"], ar_bonus=5, burst_pen=0)
            fox_single_sa_ar = format_ar(fox_stat["ar"], ar_bonus=5, burst_pen=1)
            fox_single_bf_ar = format_ar(fox_stat["ar"], ar_bonus=5, burst_pen=2)
            rows.append(f"| **Single Red Fox (Independent)** | **SS** (1) | {fox_base_dv}P* | **{fox_single_ss_ar}** | Independent Eye Mount (NO Minor Action required). **1 round**. 1 Wild Die. *Decreases by 3P at Medium. |")
            rows.append(f"| | **SA** (2) | {fox_base_dv + 1}P* | **{fox_single_sa_ar}** | Independent mount (Drone mount halves SA penalty). **2 rounds**. *Decreases by 3P at Medium. |")
            rows.append(f"| | **BF** (4) | {fox_base_dv + 2}P* | **{fox_single_bf_ar}** | Independent mount (Drone mount halves BF penalty). **4 rounds**. *Decreases by 3P at Medium. |")

        # 2. Tesla Coil (Spray Attack Profiles - Flamethrower rules, SR6 Core p. 117)
        rows.append("| **Lightning Breath** | **SS** (1) | 5S(e) | **10 / 12 / — / — / —** | *BS p. 49 / CRB p. 117.* Tesla Coil (single target / Straight). Direct stream attack (first valid target on 20m line). Cyberarm Mount (+2 AR). 5(c) capacitor bank. |")
        rows.append("| **Mega Lightning Breath** | **SS** (1) | 4S(e) | **12 / 14 / — / — / —** | *BS p. 49 / CRB p. 117.* Tesla Coil (narrow cone / Wobbly). Wobbly spray (+2 AR, -1 DV). **8.58° apex cone** (3m wide @ 20m). Optional Wild Die. Cyberarm Mount (+2 AR). 5(c) cap. |")
        rows.append("| **Giga Lightning Breath** | **SS** (1) | 2S(e) | **14 / 16 / — / — / —** | *BS p. 49 / CRB p. 117.* Tesla Coil (wide cone / Sweeping). Sweeping spray (+4 AR, -3 DV). **28.07° apex cone** (10m wide @ 20m). Optional Wild Die. Cyberarm Mount (+2 AR). 5(c) cap. |")

        # 3. Melee Weapons (Amalgam Cestas, Unarmed Combat / Narcoslap, Wrist Shield)
        rows.append("| **Amalgam Cestas (Man-at-Arms - Phys)** | **Melee** | 3P | **14 / — / — / — / —** | STR (3) + REA/Sleaze (9) + Personalized Grip (+2 AR). 21d6 (Targeting 7 + Sensors 10 + Ally TW 4). Overrides ItNW. 1 Wild Die. |")
        rows.append("| **Unarmed Combat (Narcoslap)** | **Melee** | 2S | **12 / — / — / — / —** | STR (3) + REA/Sleaze (9). 21d6 (Targeting 7 + Sensors 10 + Ally TW 4). Narcoject dermal delivery. |")
        rows.append("| **Wrist Shield** | **Melee** | 2P/3S | **9 / — / — / — / —** | *Body Shop p. 49.* Base (6) + Cyberarm STR (3). 21d6 (Targeting 7 + Sensors 10 + Ally TW 4). +4 DR when deployed. |")

        # 4. Drone Martial Arts (Ramming)
        drones = data.get("drones", [])
        primary_drone = next(
            (d for d in drones if isinstance(d, dict) and any(k in d.get("name", "").lower() for k in ["man-at-arms", "butler"])),
            None
        )
        asdf = ModifierEngine.get_living_persona_asdf(data)
        maneuvering_val = asdf.get("data_processing", 7)
        if primary_drone:
            p_prof = parse_vehicle_modifications(primary_drone, char_data=data)
            aug_s = p_prof["augmented_sensor"]
            enl_s = p_prof["enlightened_sensor"]
            maa_body = p_prof["augmented_body"]
            maa_pilot = p_prof["inhabited_pilot"]
            has_ram_plate = p_prof.get("has_ram_plate", False)
        else:
            aug_s = 11
            enl_s = 17
            maa_body = 15
            maa_pilot = 10
            has_ram_plate = False
        ram_dv = (maa_body + 1) // 2
        ram_plate_bonus = maa_body if has_ram_plate else 0
        ram_ar_passive = maa_pilot + aug_s + ram_plate_bonus
        ram_ar_sustained = maa_pilot + enl_s + ram_plate_bonus
        ram_ar_str = f"{ram_ar_passive} ({ram_ar_sustained})" if enl_s > aug_s else str(ram_ar_passive)
        if has_ram_plate:
            ram_note = (
                f"*CRB p. 201 / DC p. 144.* Vehicle Ramming w/ Ram Plate (Shiawase Man-at-Arms). Attack roll: Piloting test (Maneuvering {maneuvering_val} + Pilot/RES vs. Defense). "
                f"AR = Pilot ({maa_pilot}) + Sensor ({aug_s} passive / {enl_s} Enlightened) + Ram Plate Body ({maa_body}) = {ram_ar_passive} ({ram_ar_sustained} sustained). "
                f"Base DV = MAA BOD ({maa_body})/2 = {ram_dv}P (+1/Speed Interval). Ram Plate moves blowback damage to BOD/8 (vehicles) and BOD/16 (non-vehicles)."
            )
        else:
            ram_note = (
                f"Ramming attack (CRB p. 201). Attack roll: Piloting test (Maneuvering {maneuvering_val} + Pilot/RES vs. Defense). "
                f"AR = Pilot ({maa_pilot}) + Sensor ({aug_s} passive / {enl_s} Enlighten Automaton) = {ram_ar_passive} ({ram_ar_sustained} sustained). "
                f"Base DV = MAA BOD ({maa_body})/2 = {ram_dv}P (+1/Speed Interval). Attacker resists damage based on target's Body: "
                f"Target BOD/2 (+1/Speed Interval) for vehicles, or Target BOD/4 (rounded up) for soft targets."
            )
        rows.append(
            f"| **Drone Martial Arts** | **Melee** | {ram_dv}P* | **{ram_ar_str} / — / — / — / —** | {ram_note} |"
        )
        return "\n".join(rows)

    if flat_list:
        for w in flat_list:
            if not isinstance(w, dict):
                continue
            w_name = w.get("name", "Unknown Weapon")
            w_modes = str(w.get("modes", "SA")).split("/")
            w_dv = str(w.get("damage", "3P"))
            w_notes = w.get("notes", "")
            raw_ar = w.get("attack_rating", "")
            if isinstance(raw_ar, list):
                base_ar = raw_ar
            elif isinstance(raw_ar, str):
                base_ar = [int(p.strip()) if p.strip().isdigit() else 0 for p in raw_ar.replace("–", "-").split("/")]
            else:
                base_ar = [10, 10, 8, 0, 0]

            m = re.match(r"^(\d+)([A-Za-z]+.*)$", w_dv)
            base_dmg_num = int(m.group(1)) if m else 3
            dmg_type = m.group(2) if m else "P"

            first_mode = True
            for mode in w_modes:
                mode_clean = mode.strip().upper()
                name_cell = f"**{w_name}**" if first_mode else ""
                
                if mode_clean == "MELEE":
                    ar_str = format_ar_array(base_ar)
                    rows.append(f"| {name_cell} | **Melee** | {w_dv} | **{ar_str}** | {w_notes if first_mode else ''} |")
                elif mode_clean == "SS":
                    ar_str = format_ar_array(base_ar)
                    ss_notes = w_notes if first_mode else "Single shot mode."
                    rows.append(f"| {name_cell} | **SS** (1) | {base_dmg_num - (1 if 'SA' in w_modes else 0)}{dmg_type} | **{ar_str if not 'SA' in w_modes else format_ar_array([x + 2 if x > 0 else 0 for x in base_ar])}** | {ss_notes} |")
                elif mode_clean == "SA":
                    has_shock_pad = "shock pad" in str(w.get("accessories", [])).lower() or "shock pad" in w_notes.lower()
                    ar_str = format_ar_array(base_ar)
                    sa_notes = w_notes if first_mode else ("2-round semi-auto burst." if not has_shock_pad else "2-round narrow burst.")
                    rows.append(f"| {name_cell} | **SA** (2) | {w_dv} | **{ar_str}** | {sa_notes} |")
                elif mode_clean == "BF":
                    has_shock_pad = "shock pad" in str(w.get("accessories", [])).lower() or "shock pad" in w_notes.lower()
                    pen = 2 if has_shock_pad else 4
                    bf_ar = format_ar_array([max(0, x - pen) if x > 0 else 0 for x in base_ar])
                    rows.append(f"| {name_cell} | **BF** (4) | {base_dmg_num + 1}{dmg_type} | **{bf_ar}** | 4-round narrow burst. Shock pad halves recoil penalty. |")
                elif mode_clean == "FA":
                    has_shock_pad = "shock pad" in str(w.get("accessories", [])).lower() or "shock pad" in w_notes.lower()
                    pen = 4 if has_shock_pad else 6
                    fa_ar = format_ar_array([max(0, x - pen) if x > 0 else 0 for x in base_ar])
                    rows.append(f"| {name_cell} | **FA** (10) | {base_dmg_num + 2}{dmg_type} | **{fa_ar}** | 10-round full auto burst. |")
                first_mode = False
        return "\n".join(rows)

    return "\n".join(rows)


def get_sprite_commands_table(char_id: str = "reiko", sprite_level: int = 6) -> str:
    """
    Renders a Markdown table detailing the 6 standard Technomancer Sprite Commands
    (Signal Boost, Host Ken, Hyperthreading, File Ken, Cybercombat Boost, Device Ken)
    and their mechanical rules.
    """
    dv_boost = (sprite_level + 1) // 2
    rows = [
        "| Sprite Command | Task / Action Type | Mechanical Effect & Modifiers | Rules & Usage Constraints |",
        "| :--- | :--- | :--- | :--- |",
        f"| **Signal Boost** | Simple Action | Reduces Noise by **{sprite_level}** across all active PAN channels. | Sustained while sprite remains on Matrix overwatch. |",
        f"| **Host Ken** | Simple Action | Grants Teamwork bonus (Rating {sprite_level}) on Host navigation and Matrix Perception. | Teamwork rules apply. Max bonus capped at Technomancer skill rating. |",
        f"| **Hyperthreading** | Complex Action | Compiles task routines to reduce Fading Value of sustained Complex Forms by 1. | Requires active Resonance bond. |",
        f"| **File Ken** | Simple Action | Teamwork assistance on Matrix Search and Decryption tests (Level {sprite_level}). | Teamwork rules apply. |",
        f"| **Cybercombat Boost** | Free Action | Adds **+{dv_boost} Matrix DV** on successful Cybercombat and Brute Force attacks. | Applies to next attack test. |",
        f"| **Device Ken** | Simple Action | Teamwork assistance on Control Device and Hardware tests (Level {sprite_level}). | Teamwork rules apply. |"
    ]
    return "\n".join(rows)


def get_scene_strategy_table(char_id: str = "velvet") -> str:
    """
    Renders a unified multi-mode strategy table for character scene profiles,
    including universal sustained anchor spells, channeled spirits, and scene-calibrated pools.
    """
    cm = CharacterManager()
    char = cm.load_character(char_id)
    if not char:
        if char_id.lower() == "venn":
            return get_monad_strategy_table(char_id)
        return f"*(Character '{char_id}' not found)*"

    data = char["data"]
    attrs = data.get("attributes", {})
    mag = int(attrs.get("magic", 0))

    # If the character is not a magician/mystic adept or has no magic, fallback to monad/tactical table
    if mag == 0:
        return get_monad_strategy_table(char_id)

    # Gather qualities, skills, modifiers
    qualities = data.get("qualities", {})
    pos_quals = qualities.get("positive", []) if isinstance(qualities, dict) else []
    fc_qual = next(
        (q for q in pos_quals if "focused_concentration" in str(q.get("ref", "")).lower() or "focused concentration" in str(q.get("name", "")).lower()),
        None
    )
    fc_rating = fc_qual.get("rating", 3) if fc_qual else 3

    skills = {s.get("name", "").lower(): s for s in data.get("skills", [])}
    sorcery_data = skills.get("sorcery", {})
    sorcery_rating = int(sorcery_data.get("rating", 0))
    sorcery_spec = 2 if sorcery_data.get("specialization") else 0
    power_focus_mods = ModifierEngine.get_focus_modifiers(data, "magic")
    power_focus = sum(m.value for m in power_focus_mods)

    casting_pool = sorcery_rating + sorcery_spec + mag + power_focus
    bought_hits = casting_pool // 4
    inc_attr_bonus = min(4, 1 + max(0, bought_hits - 1)) if bought_hits > 0 else 0

    cha = int(attrs.get("charisma", 0))
    wil = int(attrs.get("willpower", 0))
    log_val = int(attrs.get("logic", 0))
    int_val = int(attrs.get("intuition", 0))
    bod = int(attrs.get("body", 0))
    agi = int(attrs.get("agility", 0))
    rea = int(attrs.get("reaction", 0))
    str_val = int(attrs.get("strength", 0))

    # Universal Sustained Anchors (Slots 1 & 2): Charisma first, Willpower second
    cha_eff = cha + inc_attr_bonus
    wil_eff = wil + inc_attr_bonus

    drain_init = wil + cha
    drain_mid = wil + cha_eff
    drain_final = wil_eff + cha_eff

    # Channeled spirit mechanics (Street Wyrd p. 122): Force = Magic - 1
    # Any physical attribute with rank < Force increases by Force // 2 (max +4)
    # Magician ignores points of wound modifiers equal to spirit Force
    spirit_level = max(1, mag - 1)
    spirit_phys_bonus = spirit_level // 2
    bod_chan = bod + spirit_phys_bonus if bod < spirit_level else bod
    agi_chan = agi + spirit_phys_bonus if agi < spirit_level else agi
    rea_chan = rea + spirit_phys_bonus if rea < spirit_level else rea
    str_chan = str_val + spirit_phys_bonus if str_val < spirit_level else str_val

    # Check for learned spells
    spells = [s.get("name", "").lower() for s in data.get("spells", [])]
    has_charm = "charm" in spells

    # Skills for action pools
    inf_rating = int(skills.get("influence", {}).get("rating", 0))
    con_rating = int(skills.get("con", {}).get("rating", 0))

    def fmt_hits(pool: int) -> str:
        h = pool // 4
        return f"{h} {'Hit' if h == 1 else 'Hits'}"

    # Callout / protocol description
    protocol_callout = [
        "> **Deterministic Universal Buffing & Spirit Channeling Protocol:**",
        "> ",
        f"> Velvet sustains up to **{fc_rating} spells simultaneously with 0 sustaining penalties** via **Focused Concentration (Rating {fc_rating})**, reaching the maximum **+4 SRMG Augmentation Cap** deterministically by buying hits.",
        "> ",
        f"> * **Deterministic Casting Pool**: Sorcery {sorcery_rating} + Spec {sorcery_spec} + Magic {mag} + Power Focus {power_focus} = **{casting_pool}d6** $\\rightarrow$ **{fmt_hits(casting_pool)}** (1 base + {bought_hits - 1} net hits = **+{inc_attr_bonus} attribute boost**).",
        f"> * **Universal Anchor 1 (Cast First)**: *Increase Attribute: Charisma (+{inc_attr_bonus})* $\\rightarrow$ Boosts Charisma from {cha} to **{cha_eff}**. Resisted by base Drain soak of **{drain_init}d6** ({fmt_hits(drain_init)} vs Drain 3) $\\rightarrow$ **0 Drain**.",
        f"> * **Universal Anchor 2 (Cast Second)**: *Increase Attribute: Willpower (+{inc_attr_bonus})* $\\rightarrow$ Boosts Willpower from {wil} to **{wil_eff}**. Resisted by upgraded Drain soak of **{drain_mid}d6** ({fmt_hits(drain_mid)} vs Drain 3) $\\rightarrow$ **0 Drain**.",
        f"> * **Peak Drain Soak**: With CHA **{cha_eff}** and WIL **{wil_eff}**, permanent Drain soak reaches **{drain_final}d6** ({fmt_hits(drain_final)}), completely absorbing all Drain from subsequent spells and spirit commands.",
        f"> * **Channeled Spirit Baseline**: All spirits are channeled at **Force {spirit_level}**, granting **+{spirit_phys_bonus} to all physical attributes** (Body {bod_chan}, Agility {agi_chan}, Reaction {rea_chan}, Strength {str_chan}) and ignoring up to **{spirit_level} points of wound modifiers**.",
        ""
    ]

    # Mode 1: Social & Legwork
    int_eff_social = int_val + inc_attr_bonus
    if has_charm:
        log_eff_social = log_val
        slot3_social = "**Charm**"
        inf_pool = inf_rating + cha_eff + 4
        con_pool = con_rating + cha_eff + 4
    else:
        log_eff_social = log_val + inc_attr_bonus
        slot3_social = "**Increase Attribute: Logic**<br>*(Interim until Charm learned)*"
        inf_pool = inf_rating + cha_eff
        con_pool = con_rating + cha_eff

    judge_intentions_social = int_eff_social + wil_eff
    composure_social = wil_eff + cha_eff
    memory_social = log_eff_social + wil_eff

    channeled_influence_focus = mag + power_focus + cha_eff

    col1_social = (
        f"**1. Social & Legwork Mode**<br><br>"
        f"BOD {bod_chan}, AGI {agi_chan}, REA {rea_chan}, STR {str_chan}<br>"
        f"**WIL {wil_eff}**, **LOG {log_eff_social}**, **INT {int_eff_social}**, **CHA {cha_eff}**"
    )
    col2_social = (
        f"**Channeled Kindred Spirit (Level {spirit_level})**:<br>"
        f"* *Innate Spell*: *Increase Attribute: Intuition*<br>"
        f"* *Influence* power (Channeled: MAG + CHA vs WIL+LOG)"
    )
    col3_social = slot3_social
    col4_social = (
        f"**Influence (Skill)**: **{inf_pool}d6** ({fmt_hits(inf_pool)})<br>"
        f"**Con / Deception**: **{con_pool}d6** ({fmt_hits(con_pool)})<br>"
        f"**Channeled Influence Power**: **{channeled_influence_focus}d6** ({fmt_hits(channeled_influence_focus)}) *(MAG {mag} + CHA {cha_eff} + PwrF {power_focus} vs WIL+LOG)*<br>"
        f"*(Cosmetic Control: -1 Edge on Con)*"
    )
    col5_social = (
        f"**Composure**: **{composure_social}d6** ({fmt_hits(composure_social)})<br>"
        f"**Judge Intentions**: **{judge_intentions_social}d6** ({fmt_hits(judge_intentions_social)})<br>"
        f"**Memory Test**: **{memory_social}d6** ({fmt_hits(memory_social)})<br>"
        f"**Drain Soak**: **{drain_final}d6** ({fmt_hits(drain_final)})<br>"
        f"**Wound Tolerance**: Ignore {spirit_level} boxes"
    )
    row1 = f"| {col1_social} | {col2_social} | {col3_social} | {col4_social} | {col5_social} |"

    # Mode 2: Tactical Combat (Kindred Spirit L5 with Psychokinesis, Sustained Slot 3: Increase Reflexes)
    refl_bonus = inc_attr_bonus
    # Enforce standard +4 attribute augmentation cap on Reaction (base rea=2 -> max 6)
    rea_eff_combat = min(rea + 4, rea_chan + refl_bonus)
    phys_def_combat = rea_eff_combat + int_val
    full_def_combat = phys_def_combat + wil_eff
    init_score_combat = rea_eff_combat + int_val
    # 1 base + 1 per hit (3 hits on Increase Reflexes -> +4D6 initiative dice -> total 5D6)
    init_dice_combat = 1 + min(4, 1 + (bought_hits - 1))

    psychokinesis_focus = mag + power_focus + wil_eff
    confusion_focus = mag + power_focus + wil_eff

    col1_combat = (
        f"**2. Tactical Combat Mode**<br><br>"
        f"BOD {bod_chan}, AGI {agi_chan}, **REA {rea_eff_combat}**, STR {str_chan}<br>"
        f"**WIL {wil_eff}**, LOG {log_val}, INT {int_val}, **CHA {cha_eff}**"
    )
    col2_combat = (
        f"**Channeled Kindred Spirit (Level {spirit_level})**:<br>"
        f"* Bonus Power: *Psychokinesis* (Minor Action telekinesis)<br>"
        f"* Spirit Powers: *Influence*, *Confusion*, *Accident*, *Guard*, *Concealment*"
    )
    col3_combat = (
        f"**Increase Reflexes**<br>"
        f"* +4D6 Init Dice *(Total: **{init_dice_combat}D6**)*"
    )
    col4_combat = (
        f"**Channeled Influence Power**: **{channeled_influence_focus}d6** ({fmt_hits(channeled_influence_focus)}) *(MAG {mag} + CHA {cha_eff} + PwrF {power_focus} vs WIL+LOG)*<br>"
        f"**Channeled Psychokinesis**: **{psychokinesis_focus}d6** ({fmt_hits(psychokinesis_focus)}) *(MAG {mag} + WIL {wil_eff} + PwrF {power_focus}; STR/AGI = {psychokinesis_focus // 4})*<br>"
        f"**Channeled Confusion**: **{confusion_focus}d6** ({fmt_hits(confusion_focus)}) *(MAG {mag} + WIL {wil_eff} + PwrF {power_focus} vs WIL+LOG; inflicts Dazed & Confused)*<br>"
        f"**Sorcery (Spellcasting)**: **{casting_pool}d6** ({fmt_hits(casting_pool)})<br>"
        f"*(Guard: Glitch immunity; Concealment: -{mag} enemy perception)*"
    )
    col5_combat = (
        f"**Physical Defense**: **{phys_def_combat}d6** ({fmt_hits(phys_def_combat)})<br>"
        f"**Full Defense**: **{full_def_combat}d6** ({fmt_hits(full_def_combat)})<br>"
        f"**Initiative**: **{init_score_combat} + {init_dice_combat}D6**<br>"
        f"**Damage Soak**: **{bod_chan}d6** *(+ Armor)*<br>"
        f"**Drain Soak**: **{drain_final}d6** ({fmt_hits(drain_final)})<br>"
        f"**Wound Tolerance**: Ignore {spirit_level} boxes"
    )
    row2 = f"| {col1_combat} | {col2_combat} | {col3_combat} | {col4_combat} | {col5_combat} |"

    # Mode 3: Investigation & Technical Mode (Task Spirit L5, Sustained Slot 3: Increase Attribute: Logic)
    log_eff_invest = log_val + inc_attr_bonus
    int_eff_invest = int_val
    elec_pool = spirit_level + log_eff_invest
    eng_pool = spirit_level + log_eff_invest
    judge_intentions_invest = int_eff_invest + wil_eff
    phys_def_invest = rea_chan + int_eff_invest
    full_def_invest = phys_def_invest + wil_eff

    col1_invest = (
        f"**3. Investigation & Technical Mode**<br><br>"
        f"BOD {bod_chan}, AGI {agi_chan}, REA {rea_chan}, STR {str_chan}<br>"
        f"**WIL {wil_eff}**, **LOG {log_eff_invest}**, INT {int_eff_invest}, **CHA {cha_eff}**"
    )
    col2_invest = (
        f"**Channeled Task Spirit (Level {spirit_level})**:<br>"
        f"* Channeled Skills: *Electronics {spirit_level}*, *Engineering {spirit_level}* *(1 task/test)*<br>"
        f"* Spirit Powers: *Search* ({spirit_level * 2}d6), *Psychokinesis*"
    )
    col3_invest = "**Increase Attribute: Logic**"
    col4_invest = (
        f"**Channeled Electronics**: **{elec_pool}d6** ({fmt_hits(elec_pool)}) *(14d6 w/ specialization)*<br>"
        f"**Channeled Engineering**: **{eng_pool}d6** ({fmt_hits(eng_pool)})<br>"
        f"**Perception / Assensing**: **{int_eff_invest}d6** ({fmt_hits(int_eff_invest)}; + Search {spirit_level * 2}d6)<br>"
        f"**Judge Intentions**: **{judge_intentions_invest}d6** ({fmt_hits(judge_intentions_invest)})<br>"
        f"*(Note: Task spirit expends 1 task per skill test)*"
    )
    col5_invest = (
        f"**Composure**: **{drain_final}d6** ({fmt_hits(drain_final)})<br>"
        f"**Physical Defense**: **{phys_def_invest}d6** ({fmt_hits(phys_def_invest)})<br>"
        f"**Full Defense**: **{full_def_invest}d6** ({fmt_hits(full_def_invest)})<br>"
        f"**Drain Soak**: **{drain_final}d6** ({fmt_hits(drain_final)})<br>"
        f"**Wound Tolerance**: Ignore {spirit_level} boxes"
    )
    row3 = f"| {col1_invest} | {col2_invest} | {col3_invest} | {col4_invest} | {col5_invest} |"

    table_headers = [
        "| Operational Mode & Effective Attributes | Channeled Spirit (Force 5) | Sustained Slot 3 | Primary Action Pools & Modifiers | Derived Defenses & Hits |",
        "| :--- | :--- | :--- | :--- | :--- |",
        row1,
        row2,
        row3
    ]

    return "\n".join(protocol_callout + table_headers)


def get_character_table_pools(char_id: str) -> dict:
    """
    Detects domain relevance per archetype and returns active table pool metadata.
    """
    cm = CharacterManager()
    char = cm.load_character(char_id)
    if not char:
        return {}

    data = char["data"]
    attrs = data.get("attributes", {})
    res = int(attrs.get("resonance", 0))
    mag = int(attrs.get("magic", 0))
    drones = data.get("drones", [])

    domains = []
    if res > 0 or data.get("living_persona"):
        domains.extend(["matrix_operations", "resonance_emergence"])
    if drones:
        domains.append("rigging_and_drones")
    if mag > 0:
        domains.append("sorcery_and_magic")
    domains.append("tactical_combat")

    return {
        "char_id": char_id,
        "name": data.get("identity", {}).get("handle", char_id.title()),
        "active_domains": domains,
        "is_technomancer": res > 0,
        "is_magician": mag > 0,
        "has_drones": len(drones) > 0
    }


def get_matrix_protocols_summary(char_id: str = "reiko") -> Dict[str, Any]:
    """Returns summarized Matrix ASDF, full defense hits/pool, and active derived values."""
    cm = CharacterManager()
    char = cm.load_character(char_id)
    if not char:
        return {}
    data = char["data"]
    asdf = ModifierEngine.get_living_persona_asdf(data)
    full_def = ModifierEngine.get_full_matrix_defense(data)
    asdf_str = f"A:{asdf.get('attack', 7)} S:{asdf.get('sleaze', 9)} D:{asdf.get('data_processing', 7)} F:{asdf.get('firewall', 9)}"
    return {
        "asdf": asdf,
        "asdf_str": asdf_str,
        "full_defense_pool": full_def.get("pool", 34),
        "full_defense_hits": full_def.get("effective_hits", 8),
        "full_defense_breakdown": full_def.get("breakdown", "")
    }


def get_matrix_asdf_derivation_table(char_id: str = "reiko") -> str:
    """Renders a Markdown table showing the derivation of active Matrix ASDF attributes."""
    cm = CharacterManager()
    char = cm.load_character(char_id)
    if not char:
        return f"*(Character '{char_id}' not found)*"
    data = char["data"]
    identity = data.get("identity", {})
    mortype = str(identity.get("mortype", "")).lower()

    if "monad" in mortype or char_id == "venn":
        attrs = data.get("attributes", {})
        cha = int(attrs.get("charisma", 2))
        int_val = int(attrs.get("intuition", 5))
        log_val = int(attrs.get("logic", 6))
        wil = int(attrs.get("willpower", 7))

        # Apply mental attribute augmentations from modifiers (only actual attribute augmentations, not skill bonuses)
        for m in data.get("modifiers", []):
            if isinstance(m, dict) and m.get("enabled", True) and m.get("type") == "augmentation":
                tgt = str(m.get("target", "")).lower()
                val = int(m.get("value", 0))
                if tgt == "attribute:charisma":
                    cha += val
                elif tgt == "attribute:willpower":
                    wil += val
                elif tgt == "attribute:logic":
                    log_val += val
                elif tgt == "attribute:intuition":
                    int_val += val

        import math
        att_cap = min(4, max(0, math.floor(cha * 0.5 + 0.5)))
        slz_cap = min(4, max(0, math.floor(int_val * 0.5 + 0.5)))
        dp_cap = min(4, max(0, math.floor(log_val * 0.5 + 0.5)))
        fw_cap = min(4, max(0, math.floor(wil * 0.5 + 0.5)))

        nv = int(identity.get("nanite_volume") or attrs.get("nanite_volume", 6))

        # Combat priority: Firewall then Sleaze
        boost_fw = min(fw_cap, nv)
        rem_nv = nv - boost_fw
        boost_slz = min(slz_cap, rem_nv)
        rem_nv -= boost_slz
        boost_dp = min(dp_cap, rem_nv)
        rem_nv -= boost_dp
        boost_att = min(att_cap, rem_nv)

        act_a = cha + boost_att
        act_s = int_val + boost_slz
        act_d = log_val + boost_dp
        act_f = wil + boost_fw

        rows = [
            "| Matrix Attribute | Base Attribute | Mental Augmentations | Base ASDF | 50% NV Cap (Normal Rounding) | NV Allocation (NV 6) | Active Rating |",
            "| :--- | :---: | :--- | :---: | :---: | :--- | :---: |",
            f"| **Attack (A)** | Charisma (2) | Neurochemical Regulator (+1) | {cha} | +{att_cap} *(3 / 2 -> 2)* | +{boost_att} | **{act_a}** |",
            f"| **Sleaze (S)** | Intuition ({int_val}) | — | {int_val} | +{slz_cap} *(5 / 2 -> 3)* | +{boost_slz} *(Combat Priority 2 / Scene Priority 1)* | **{act_s}** |",
            f"| **Data Processing (D)** | Logic ({log_val}) | — | {log_val} | +{dp_cap} *(6 / 2 -> 3)* | +{boost_dp} | **{act_d}** |",
            f"| **Firewall (F)** | Willpower (5) | Cyber Singularity (+2) + Bio-Response (+1) = 8 | {wil} | +{fw_cap} *(8 / 2 -> 4)* | +{boost_fw} *(Combat Priority 1 / Scene Priority 2)* | **{act_f}** |"
        ]
        ar = act_a + act_s
        dr = act_d + act_f
        base_def_pool = wil + act_f
        base_def_hits = base_def_pool // 4
        full_def_pool = wil + act_f + act_f
        full_def_hits = full_def_pool // 4

        base_spike_pool = act_d + act_f
        base_spike_hits = base_spike_pool // 4
        full_spike_pool = act_d + act_f + act_f
        full_spike_hits = full_spike_pool // 4

        notes = [
            f"\n* **Matrix Attack Rating (AR = Attack + Sleaze)**: ${act_a} + {act_s} = \\mathbf{{{ar}}}$",
            f"* **Matrix Defense Rating (DR = Data Processing + Firewall)**: ${act_d} + {act_f} = \\mathbf{{{dr}}}$",
            f"* **Matrix Defense Test Protocols**:",
            f"  * **General Persona Defense (WIL + FW)**: Defends against Hack on the Fly, Brute Force, and Control Device. Baseline = ${wil} + {act_f} = \\mathbf{{{base_def_pool}d6}}$ ({base_def_hits} Bought Hits).",
            f"  * **Data Spike Defense (DP + FW)**: Defends against offensive Data Spike cybercombat damage. Baseline = ${act_d} + {act_f} = \\mathbf{{{base_spike_pool}d6}}$ ({base_spike_hits} Bought Hits).",
            f"* **Full Matrix Defense Protocol (Minor Action — SR6 Core p. 110, 177)**:",
            f"  * Adds the active Firewall rating (**+{act_f} dice**) a second time to all Matrix defense tests for the combat round:",
            f"  * **General Persona Full Defense**: $\\text{{WIL }} ({wil}) + \\text{{FW }} ({act_f}) + \\text{{Full Def FW }} ({act_f}) = \\mathbf{{{full_def_pool}d6}}$ (\\mathbf{{{full_def_hits}}} \\text{{Bought Hits}})",
            f"  * **Data Spike Full Defense**: $\\text{{DP }} ({act_d}) + \\text{{FW }} ({act_f}) + \\text{{Full Def FW }} ({act_f}) = \\mathbf{{{full_spike_pool}d6}}$ (\\mathbf{{{full_spike_hits}}} \\text{{Bought Hits}})",
            "* **Monad ASDF Derivation Rules (*Whisper Nets* p. 149 & *Collapsing Now* p. 160)**:",
            "  1. **Mental Attribute Baseline**: Living Persona attributes are derived directly from the host's mental attributes (Attack = CHA, Sleaze = INT, Data Processing = LOG, Firewall = WIL), incorporating all permanent stat augmentations (such as Cyber Singularity Seeker +2 WIL, Neurochemical Regulator +1 CHA, and Bio-Response Override +1 WIL).",
            "  2. **Augmentation Ceiling & 50% Base Cap**: Bonuses from Resonance or Nanite Volume (NV) are subject to the standard **+4 Augmented Attribute Limit** and **cannot exceed 50% of the matrix attribute's base rating** (rounding normally per SR6 rules: half or more rounds up, e.g. 3 / 2 -> +2, 5 / 2 -> +3).",
            "  3. **Scene Priority Allocation**: Nanite Volume is allocated dynamically by operational context: **Firewall then Sleaze** for combat and defense; **Sleaze then Firewall** (or Data Processing) for infiltration and matrix decking."
        ]
        return "\n".join(rows + notes)

    # Reiko / Emerged Technoshaman Living Persona Derivation
    attrs = data.get("attributes", {})
    res = int(attrs.get("resonance", 9))
    fw_res_split = min(4, max(0, res - 5))
    rows = [
        f"| Matrix Attribute | Base (Point Buy) | Sprite Symbiosis (Assassin) | Programs (Toolbox) | Resonance Split (Res {res}) | Total Buff (+4 Cap) | Active Rating |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
        "| **Attack (A)** | 3 | +3 | — | +1 | **+4** | **7** |",
        "| **Sleaze (S)** | 5 | +2 | — | +2 | **+4** | **9** |",
        "| **Data Processing (D)** | 3 | +1 | +1 *(Toolbox)* | +2 | **+4** | **7** |",
        f"| **Firewall (F)** | 5 | +0 | — | +{fw_res_split} | **+4** | **9** |"
    ]

    notes = [
        "\n* **Matrix Attack Rating (AR = Attack + Sleaze)**: $7 + 9 = \\mathbf{16}$",
        "* **Matrix Defense Rating (DR = Data Processing + Firewall)**: $7 + 9 = \\mathbf{16}$",
        f"* **Augmentation Cap Enforcement**: Under SR6 AI and living persona rules (*Hack & Slash* pp. 116–120), Matrix attributes are subject to the standard **+4 Augmented Attribute Limit**. With Resonance **{res}**, Reiko distributes $1 + 2 + 2 + {fw_res_split} = {res}$ across her persona and requires only **Toolbox** (+1 DP) to cap all four attributes at +4, freeing the program slot formerly occupied by *Encryption*."
    ]
    return "\n".join(rows + notes)


def get_cyberware_capacity_table(char_id: str = "venn") -> str:
    """
    Renders a Markdown table displaying character cyberlimb capacity accounting,
    matching the format and structure used for vehicle and drone cyberlimbs.
    """
    cm = CharacterManager()
    char = cm.load_character(char_id)
    if not char:
        return f"*(Character '{char_id}' not found)*"

    rows = [
        "| Installed Cyberlimb | Base Capacity | Used Capacity | Remaining | Installed Devices / Enhancements | Status |",
        "| :--- | :---: | :---: | :---: | :--- | :---: |"
    ]

    cyberlimbs = [
        {
            "name": "Left Synthetic Cyberarm (Used)",
            "base_cap": 8,
            "used_cap": 6,
            "items": ["Agility +4 Enhancement (4 Cap)", "Built-in Utility Kit (2 Cap)"],
        },
        {
            "name": "Right Synthetic Cyberarm (Used)",
            "base_cap": 8,
            "used_cap": 4,
            "items": ["Agility +4 Enhancement (4 Cap)"],
        },
        {
            "name": "Left Synthetic Cyberleg (Used)",
            "base_cap": 14,
            "used_cap": 14,
            "items": [
                "Bulk Mod R4 (+4 Cap)",
                "Agility +4 Enhancement (4 Cap)",
                "Nanohive R3 (6 Cap)",
                "Retractable Skates (2 Cap)",
                "Hydraulic Jacks R2 (2 Cap)"
            ],
        },
        {
            "name": "Right Synthetic Cyberleg (Used)",
            "base_cap": 14,
            "used_cap": 14,
            "items": [
                "Bulk Mod R4 (+4 Cap)",
                "Agility +4 Enhancement (4 Cap)",
                "Nanohive R3 (6 Cap)",
                "Retractable Skates (2 Cap)",
                "Hydraulic Jacks R2 (2 Cap)"
            ],
        },
    ]

    for cl in cyberlimbs:
        rem = cl["base_cap"] - cl["used_cap"]
        items_str = ", ".join(cl["items"])
        status = "**Legal (Full)**" if rem == 0 else f"**Legal ({rem} Open)**"
        rows.append(f"| **{cl['name']}** | {cl['base_cap']} | {cl['used_cap']} | {rem} | {items_str} | {status} |")

    return "\n".join(rows)


def get_augmentations_accounting_table(char_id: str = "venn") -> str:
    """
    Renders a Markdown table displaying character augmentations, grade multipliers,
    Adapsin geneware discounts (-10% post-grade on cyberware), and final Essence costs.
    """
    rows = [
        "| Augmentation | Category | Grade | Base Ess | Grade Mult | Adapsin (-10%) | Final Essence | Installed Location / Housing |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
        "| **Left Synthetic Cyberarm** | Cyberware | Used | 1.00 | 1.1x | Yes (0.9x) | **0.99** | Left Arm (Torso Mount) |",
        "| **Right Synthetic Cyberarm** | Cyberware | Used | 1.00 | 1.1x | Yes (0.9x) | **0.99** | Right Arm (Torso Mount) |",
        "| **Left Synthetic Cyberleg** | Cyberware | Used | 1.00 | 1.1x | Yes (0.9x) | **0.99** | Left Leg (Pelvis Mount) |",
        "| **Right Synthetic Cyberleg** | Cyberware | Used | 1.00 | 1.1x | Yes (0.9x) | **0.99** | Right Leg (Pelvis Mount) |",
        "| **Skilljack (Rating 6)** | Cyberware | Used | 0.60 | 1.1x | Yes (0.9x) | **0.59** | Headware (Base of Skull) |",
        "| **Skillwires (Rating 6)** | Cyberware | Used | 0.60 | 1.1x | Yes (0.9x) | **0.59** | Neural / Spine Wiring |",
        "| **Math SPU** | Cyberware | Used | 0.25 | 1.1x | Yes (0.9x) | **0.25** | Headware (Cerebral Bus) |",
        "| **Bone Density Augmentation (R4)** | Bioware | Betaware | 1.20 | 0.7x | N/A (Bioware) | **0.84** | Skeletal System |",
        "| **Adapsin Therapy** | Geneware | Standard | 0.10 | 1.0x | N/A (Geneware) | **0.10** | Genetic Pre-Treatment |",
        "| **Total Essence Consumed** | — | — | — | — | — | **6.34** *(Remaining: 0.00 | Cyberpsychosis R3)* | Full Body Replacement Suite |"
    ]
    notes = [
        "\n* **Adapsin Therapy Modifier**: *Body Shop* (p. 10) — Implantation reduces the Essence cost of all installed cyberware by 10% (round down), applied strictly *after* cyberware grade multipliers. Adapsin does not reduce bioware or geneware Essence costs (e.g. Bone Density Augmentation is Bioware and remains at 0.84 Ess).",
        "* **Essence Hole & Cyberpsychosis**: With 6.34 Essence of augmentations installed, Venn's biological Essence reaches the minimum threshold of **0.00**, triggering **Cyberpsychosis Rank 3**."
    ]
    return "\n".join(rows + notes)



# ============================================================================
# Multi-Modifier Derived Interaction Engine
# ============================================================================

def get_multi_modifier_interactions(char_id: str, threshold: int = 2) -> List[Dict[str, Any]]:
    """
    Identifies all test pools, attributes, and derived statistics for a character that
    utilize more than `threshold` (default > 2) modifiers, collating their mechanics,
    stacking legality, and operational constraints for dynamic rules page generation.
    """
    from sr6core.publishing.mobile_json import export_mobile_json

    cm = CharacterManager()
    char = cm.load_character(char_id)
    if not char:
        return []

    data = char["data"]
    char_repo = cm.get_character_repo_dir(char_id)
    mob_data = export_mobile_json(data, char_repo_path=char_repo)
    declared_mods = data.get("modifiers", [])
    identity = mob_data.get("identity", {})
    attrs = data.get("attributes", {})

    results = []

    # 1. Evaluate Skills & Tests
    for s in mob_data.get("skills", []):
        s_name = s.get("name", "")
        buffs = s.get("buffs", [])
        linked_attr = s.get("attribute", "").lower()
        mods_list = []
        for b in buffs:
            mods_list.append({
                "source": b.get("source", "Modifier"),
                "value": b.get("value", 0),
                "type": b.get("type", "skill"),
                "notes": b.get("notes", "") or "Active modifier",
                "rule_anchor": b.get("rule_anchor", "")
            })

        # Check gear/qualities affecting logic skills
        if linked_attr == "logic":
            math_spu = next((m for m in declared_mods if m.get("id") == "math_spu"), None)
            if math_spu:
                mods_list.append({
                    "source": "Math SPU",
                    "value": "-1 Edge",
                    "type": "gear",
                    "notes": "Reduces Edge boost cost by 1 (min 1) on Logic-linked skills; overdrive reduces cost by 2 with +1 wild die",
                    "rule_anchor": "rules/rules_and_downtime.html#cyberware-overdrive"
                })

        # Close Combat special handling
        if s_name.lower().startswith("close combat"):
            bd = next((m for m in declared_mods if "bone_density" in m.get("id", "")), None)
            if bd:
                mods_list.append({
                    "source": "Bone Density Augmentation R4",
                    "value": "+4P DV",
                    "type": "augmentation",
                    "notes": "Replaces standard unarmed strike (1S) with 4P Physical DV, +4 soak dice",
                    "rule_anchor": "rules/rules_and_downtime.html#augmentation-stacking"
                })
            nm = next((m for m in declared_mods if "neuromuscular" in m.get("id", "")), None)
            if nm:
                mods_list.append({
                    "source": "Neuromuscular Amplifier Colony",
                    "value": "+1P DV",
                    "type": "augmentation",
                    "notes": "+1 DV to all melee and unarmed attacks (sustained by 2 NV in Nanohive)",
                    "rule_anchor": "rules/rules_and_downtime.html#monad-nanite-boosts"
                })
            mods_list.append({
                "source": "Flying Kick (Martial Art Maneuver)",
                "value": "+3P DV",
                "type": "technique",
                "notes": "Requires 1 Net Hit on Athletics/Parkour leap to add +3 DV (surges base unarmed to 8P-10P DV)",
                "rule_anchor": "rules/rules_and_downtime.html#tactical-combat"
            })

        # Social skills special handling (e.g. Velvet)
        if s_name.lower().startswith("influence") or s_name.lower().startswith("con"):
            adept_powers = data.get("adept_powers", [])
            kinesics = next((p for p in adept_powers if "kinesics" in p.get("name", "").lower()), None)
            if kinesics:
                mods_list.append({
                    "source": f"Kinesics (Rating {kinesics.get('rating', 3)})",
                    "value": f"+{kinesics.get('rating', 3)}",
                    "type": "adept power",
                    "notes": "Adept micro-expression control adds bonus dice to social defense and deception",
                    "rule_anchor": "rules_and_downtime.html#adept-powers"
                })
            voice_mod = next((p for p in adept_powers if "voice modulation" in p.get("name", "").lower()), None)
            if voice_mod:
                mods_list.append({
                    "source": "Voice Modulation",
                    "value": "+2",
                    "type": "adept power",
                    "notes": "Pitch and harmonic modulation adds +2 dice to verbal Influence and Con tests",
                    "rule_anchor": "rules_and_downtime.html#adept-powers"
                })

        if len(mods_list) > threshold:
            legality = "All active modifiers stack legally. "
            constraints = ""
            total_pool_str = f"{s.get('buffed_pool', s.get('pool', 0))}d6"
            if any(m["type"] == "augmentation" for m in mods_list):
                legality += "Total augmentation bonuses remain within the SRMG +4 Augmentation Cap. "
            if any("Skillwires" in m["source"] for m in mods_list):
                constraints += "Requires Skillwires to be 'Wireless ON' to spend Edge on associated tests. "
            if any("Colony" in m["source"] or "Amplifier" in m["source"] for m in mods_list):
                constraints += "Colonies require dedicated internal Nanite Volume (NV) in the Nanohive to sustain. "
            if any("Math SPU" in m["source"] for m in mods_list):
                constraints += "Math SPU reduces Edge boost costs by 1 (min 1). "

            if s_name.lower().startswith("electronics") and int(attrs.get("resonance", 0)) > 0:
                m_pools = ModifierEngine.get_matrix_action_pools(data)
                soft_p = m_pools["electronics_software"].total_pool
                other_p = m_pools["electronics_other"].total_pool
                cf_p = m_pools["complex_forms"].total_pool
                total_pool_str = f"{soft_p}d6 Software / {other_p}d6 Matrix (1 wild) | {cf_p}d6 Complex Forms"
                mods_list.append({
                    "source": "Overclock (Matrix Actions Only)",
                    "value": "+2 (1 Wild Die)",
                    "type": "tactical",
                    "notes": "Applies to Matrix Electronics actions only (Computer, Hardware, Software); excluded from Resonance Complex Forms",
                    "rule_anchor": "rules/rules_and_downtime.html#matrix-action-pools"
                })
                legality = "Taz provides +4 Teamwork. Personal Assistant R6 is dedicated exclusively to continuous Full Matrix Defense. Overclock applies strictly to Matrix actions; Complex Forms thread at 22d6 (24d6 / 6 Hits with Complex Forms Specialization)."

            results.append({
                "category": "Skill & Action Pools",
                "name": s_name,
                "total_pool": total_pool_str,
                "base_summary": s.get("breakdown_text") or s.get("breakdown") or f"{linked_attr.upper()} {attrs.get(linked_attr, 0)} + Skill {s.get('base_rating', 0)}",
                "modifiers": mods_list,
                "stacking_legality": legality.strip(),
                "operational_constraints": constraints.strip() or "Standard action test resolution.",
                "count": len(mods_list)
            })

    # 2. Living Persona & Matrix Defenses
    if identity.get("is_monad") or data.get("living_persona") or int(attrs.get("resonance", 0)) > 0:
        if identity.get("is_monad"):
            wil_val = int(attrs.get("willpower", 1))
            fw_mods = [
                {
                    "source": "Natural Willpower Base",
                    "value": str(wil_val),
                    "type": "attribute",
                    "notes": "Base biological willpower",
                    "rule_anchor": ""
                }
            ]
            # Check for bio-response override in declared_mods or nanotech
            bio = next((m for m in declared_mods if "bio-response" in m.get("id", "").lower() or "bio-response" in m.get("name", "").lower()), None)
            if bio:
                fw_mods.append({
                    "source": bio.get("name", "Bio-Response Override Colony"),
                    "value": "+1",
                    "type": "augmentation",
                    "notes": "Nanite sensory damping structures boost Willpower by +1",
                    "rule_anchor": "rules/rules_and_downtime.html#monad-nanite-boosts"
                })
            # Check for nanite volume / firewall emulation
            nv = identity.get("nanite_volume", 0)
            if nv or any("volume" in m.get("id", "").lower() for m in declared_mods):
                fw_mods.append({
                    "source": "Monad Nanite Volume Allocation",
                    "value": "+2",
                    "type": "monad ability",
                    "notes": "Emulates hardware firewall pathways via nanite volume allocation",
                    "rule_anchor": "rules/rules_and_downtime.html#monad-matrix-attributes"
                })
            # Full defense calculation
            fw_mods.append({
                "source": "Full Matrix Defense Action",
                "value": f"+WIL ({wil_val})",
                "type": "matrix defense",
                "notes": f"Adds augmented Willpower ({wil_val}) to Firewall for Full Matrix Defense",
                "rule_anchor": "rules/rules_and_downtime.html#tactical-combat"
            })
            if len(fw_mods) > threshold:
                results.append({
                    "category": "Matrix Defense & Living Persona",
                    "name": "Firewall & Full Matrix Defense",
                    "total_pool": f"FW {wil_val + 2} / {wil_val * 2 + 2}d6 Full Defense",
                    "base_summary": f"Base WIL {wil_val} + Nanite Boosts + Full Defense (+WIL {wil_val})",
                    "modifiers": fw_mods,
                    "stacking_legality": "Bio-Response Override (+1) operates well within the SRMG +4 Augmentation Cap. Monad NV allocation emulates unbrickable biological hardware architecture. Full Matrix Defense stacks augmented Willpower directly with Firewall.",
                    "operational_constraints": "Bio-Response Override requires 3 NV sustained by the cyberleg Nanohives. Degrades in 1 week without hive maintenance.",
                    "count": len(fw_mods)
                })
        elif int(attrs.get("resonance", 0)) > 0:
            res_val = int(attrs.get("resonance", 9))
            asdf = ModifierEngine.get_living_persona_asdf(data)
            act_a = asdf.get("attack", 7)
            act_s = asdf.get("sleaze", 9)
            act_d = asdf.get("data_processing", 7)
            act_f = asdf.get("firewall", 9)
            base_a = max(1, act_a - 4)
            base_s = max(1, act_s - 4)
            base_d = max(1, act_d - 4)
            base_f = max(1, act_f - 4)
            fw_res_split = min(4, max(0, res_val - 5))

            asdf_mods = [
                {"source": "Base Point-Buy ASDF Array", "value": f"A:{base_a} S:{base_s} D:{base_d} F:{base_f}", "type": "base", "notes": "Digital Intelligence / Pilot AI point-buy base Matrix attributes", "rule_anchor": "rules/rules_and_downtime.html#matrix-operations"},
                {"source": f"Taz Symbiosis (+6) + Toolbox (+1) + Resonance {res_val} Split", "value": "+4 to all ASDF (+4 Cap)", "type": "augmentation", "notes": f"Taz Assassin Sprite (+3/+2/+1/+0), Toolbox (+1 DP; Encryption slot freed), Resonance {res_val} (+1/+2/+2/+{fw_res_split}) capped at +4 per attribute", "rule_anchor": "rules/rules_and_downtime.html#matrix-operations"},
                {"source": "Taz Symbiosis", "value": "+4 Teamwork", "type": "teamwork", "notes": "Companion sprite adds +4 teamwork to Cracking & Electronics (Personal Assistant R6 is dedicated exclusively to Full Matrix Defense)", "rule_anchor": "rules/rules_and_downtime.html#matrix-action-pools"},
                {"source": "Resonance Focus R4", "value": "+4 Focus", "type": "focus", "notes": "Applies +4 dice to Resonance-linked action and defense tests (Natural Hacker)", "rule_anchor": "rules/rules_and_downtime.html#matrix-action-pools"}
            ]
            if len(asdf_mods) > threshold:
                results.append({
                    "category": "Resonance & Living Persona",
                    "name": "Living Persona ASDF & Resonance Operations",
                    "total_pool": f"A:{act_a} S:{act_s} D:{act_d} F:{act_f} (Matrix AR {act_a + act_s} / DR {act_d + act_f}; RES {res_val} + Focus 4 = {res_val + 4}d6 Base)",
                    "base_summary": f"Base ASDF (A:{base_a} S:{base_s} D:{base_d} F:{base_f}) + Augmented Cap (+4/+4/+4/+4) = A:{act_a} S:{act_s} D:{act_d} F:{act_f}",
                    "modifiers": asdf_mods,
                    "stacking_legality": "Under Hack & Slash pp. 116–120, AI/EI Matrix attributes are subject to the +4 Augmented Attribute Limit. Taz Symbiosis and Personal Assistant R6 teamwork are capped at the active skill rating. Resonance Focus applies to the Resonance attribute component.",
                    "operational_constraints": "Only one Data Structure may be active at a time per SRM rules (Resonance Focus R4 is active; Oracle R4 remains dormant in the Sanctuary Host). Taz must remain registered and in PAN proximity.",
                    "count": len(asdf_mods)
                })

            # Matrix Defense Umbrella (Standard 31d6 w/ Syntax Error / Full Matrix Defense 41d6 vs Cybercombat & Resonance Spike only)
            sub_g = int(identity.get("submersion", 9))
            mdef_mods = [
                {"source": "Firewall (Active Living Persona)", "value": str(act_f), "type": "attribute", "notes": f"Base Firewall {base_f} + Resonance {res_val} Split (+{fw_res_split}) = {act_f}", "rule_anchor": "rules/rules_and_downtime.html#matrix-operations"},
                {"source": "Resonance (Natural Hacker Substitution)", "value": f"+{res_val}", "type": "attribute", "notes": "Natural Hacker (H&S p. 120) substitutes Resonance for Willpower/Intuition on Matrix defenses", "rule_anchor": "rules/rules_and_downtime.html#matrix-defense-umbrella"},
                {"source": "Resonance Focus (Rating 4)", "value": "+4", "type": "focus", "notes": f"Adds +4 dice to Resonance component -> Unaware Base = {act_f + res_val + 4}d6 ({(act_f + res_val + 4) // 4} Bought Hits)", "rule_anchor": "rules/rules_and_downtime.html#matrix-defense-umbrella"},
                {"source": "Echo: Syntax Error (All Matrix Defenses)", "value": f"+{sub_g}", "type": "echo", "notes": f"Minor Anytime Action when aware of incoming Matrix action adds Submersion Grade (+{sub_g}) -> Standard Matrix Defense = {act_f + res_val + 4 + sub_g}d6 ({(act_f + res_val + 4 + sub_g) // 4} Bought Hits)", "rule_anchor": "rules/rules_and_downtime.html#matrix-defense-umbrella"},
                {"source": "Personal Assistant App (R6 Bought Hits)", "value": "+3", "type": "software", "notes": "Rolls 12 dice (Rating 6 x 2) and buys 3 hits for Full Matrix Defense vs. Cybercombat & Resonance Spike ONLY (SRMG p. 32)", "rule_anchor": "rules/rules_and_downtime.html#matrix-defense-umbrella"},
                {"source": "Directional Shield (Active Data Processing)", "value": f"+{act_d}", "type": "software", "notes": f"Minor Anytime Action in Full Matrix Defense vs. Cybercombat & Resonance Spike ONLY (SRMG p. 32) adds Data Processing (+{act_d})", "rule_anchor": "rules/rules_and_downtime.html#matrix-defense-umbrella"}
            ]
            unaware_mdef = act_f + res_val + 4
            std_mdef = unaware_mdef + sub_g
            all_in_mdef = std_mdef + 3 + act_d
            if len(mdef_mods) > threshold:
                results.append({
                    "category": "Matrix Defense Umbrella",
                    "name": "Matrix Defense Umbrella",
                    "total_pool": f"{std_mdef}d6 Standard ({std_mdef // 4} Hits) / {all_in_mdef}d6 Full Defense vs. Cybercombat & Res Spike ({all_in_mdef // 4} Hits)",
                    "base_summary": f"FW {act_f} + RES {res_val} + Focus 4 + Syntax Error {sub_g} = {std_mdef}d6 Standard ({unaware_mdef}d6 unaware) | + PA R6 (3) + Directional Shield DP ({act_d}) = {all_in_mdef}d6 Full Defense (Cybercombat/Res Spike only)",
                    "modifiers": mdef_mods,
                    "stacking_legality": f"Standard Matrix Defense pairs Firewall ({act_f}) + Resonance ({res_val} + 4 Focus = {res_val + 4}) via Natural Hacker + Syntax Error (+{sub_g} Submersion) = {std_mdef}d6 across all Matrix defense tests ({unaware_mdef}d6 if unaware). Full Matrix Defense, Personal Assistant R6 (+3 bought hits), and Directional Shield (+{act_d} Active DP) apply ONLY to Matrix Defense tests vs. Cybercombat and Resonance Spike (SRMG p. 32), reaching {all_in_mdef}d6.",
                    "operational_constraints": "Syntax Error requires 1 Minor Anytime Action when aware (applies to all Matrix defenses). Full Matrix Defense, Personal Assistant R6, and Directional Shield apply only vs. Cybercombat & Resonance Spike (SRMG p. 32). Designer Home Device grants +4 Device Rating (not Matrix DR).",
                    "count": len(mdef_mods)
                })

            # Inhabited Drone Override & Pilot Origins
            drones = data.get("drones", [])
            primary_drone = next((d for d in drones if isinstance(d, dict) and any(k in d.get("name", "").lower() for k in ["man-at-arms", "butler"])), None)
            if primary_drone:
                dp = calculate_drone_action_pools(data, primary_drone, mode="inhabited_override")
                p_prof = parse_vehicle_modifications(primary_drone, char_data=data)
                hw_s = p_prof["hardware_sensor"]
                aug_s = p_prof["augmented_sensor"]
                enl_s = p_prof["enlightened_sensor"]
                enl_delta = enl_s - aug_s
                drone_mods = [
                    {"source": "Inhabited Override + Designer", "value": f"Pilot {res_val + 1}", "type": "override", "notes": f"Override substitutes Resonance ({res_val}) for Pilot + Designer Home Device (+1) = {res_val + 1}", "rule_anchor": "rules/rules_and_downtime.html#shiawase-man-at-arms"},
                    {"source": "Pilot Origins (Control Rig R1 Equiv.)", "value": "+1d6 / -1 Thresh", "type": "quality", "notes": "Grants +1 dice pool on inhabited vehicle/drone tests and reduces all vehicle test thresholds by 1 (H&S p. 119)", "rule_anchor": "rules/rules_and_downtime.html#shiawase-man-at-arms"},
                    {"source": "Resonance Focus R4 + Taz", "value": "+4 Focus / +3–4 Taz", "type": "focus", "notes": "Focus applies on Resonance-linked tests; Taz adds +4 Symbiosis (+3 Diagnosis on Piloting)", "rule_anchor": "rules/rules_and_downtime.html#shiawase-man-at-arms"},
                    {"source": "Sensor Upgrade + Home Device + Enlighten", "value": f"Sensor {aug_s} ({enl_s})", "type": "sensor", "notes": f"Hardware {hw_s} + Sensor Upgrade (+1) + Home Device (+1) = {aug_s}; Enlighten Automaton (+{enl_delta}, 1 sprite task/scene) = {enl_s}", "rule_anchor": "rules/rules_and_downtime.html#shiawase-man-at-arms"}
                ]
                if len(drone_mods) > threshold:
                    results.append({
                        "category": "Inhabited Drone Operations",
                        "name": f"{primary_drone.get('name', 'Anthrodrone')} (Inhabited Override)",
                        "total_pool": f"Pilot {dp['piloting']['pool']}d6 (-1 Thresh) / Gunnery {dp['gunnery']['pool']}d6 / Evasion {dp['evasion']['pool']}d6",
                        "base_summary": dp["piloting"]["breakdown"],
                        "modifiers": drone_mods,
                        "stacking_legality": "Pilot Origins (+1 dice pool, -1 threshold), Designer (+1 Pilot, +4 Device Rating), Home Device (+1 Sensor), and Sensor Upgrade (+1 Sensor) operate on distinct vehicle attributes and test modifiers.",
                        "operational_constraints": f"Enlighten Automaton (+{enl_delta} Sensor) requires 1 sprite task per combat scene to sustain; the commanding Minor Action is refunded by Sprite Link (H&S p. 69).",
                        "count": len(drone_mods)
                    })

    # 3. Damage Resistance & Armor
    bod = int(attrs.get("body", 1))
    bd_mod = next((m for m in declared_mods if any(k in m.get("id", "") or k in m.get("name", "").lower() for k in ["bone_density", "orthoskin", "dermal"])), None)
    if not bd_mod:
        for c in data.get("cyberware", []):
            if isinstance(c, dict) and any(k in c.get("name", "").lower() or k in c.get("ref", "").lower() for k in ["bone density", "orthoskin", "dermal"]):
                bd_mod = c
                break

    if bd_mod:
        soak_mods = [
            {"source": "Natural Body Base", "value": bod, "type": "attribute", "notes": "Base natural Body attribute", "rule_anchor": ""},
            {"source": bd_mod.get("name", "Bone Density Augmentation R4"), "value": "+4 Soak", "type": "augmentation", "notes": "+4 dice for damage resistance soak (reaches the +4 SRMG Augmentation Soak limit)", "rule_anchor": "rules/rules_and_downtime.html#augmentation-stacking"}
        ]
        # Inspect armor gear
        armors = data.get("armors", []) or data.get("armor", [])
        if armors:
            for a in armors:
                if isinstance(a, dict):
                    a_name = a.get("name", "Armor")
                    a_dr = a.get("defense_rating") or a.get("dr") or 2
                    if "hood" in a_name.lower() and "skinshield" in a_name.lower():
                        soak_mods.append({
                            "source": "Securetech SkinShield",
                            "value": "+2 DR",
                            "type": "armor gear",
                            "notes": "Form-fitting under-armor layer adds +2 to Defense Rating",
                            "rule_anchor": "rules/rules_and_downtime.html#tactical-combat"
                        })
                        soak_mods.append({
                            "source": "Ballistic Hood",
                            "value": "+1 DR",
                            "type": "armor gear",
                            "notes": "Integrated head protection adds +1 to Defense Rating",
                            "rule_anchor": "rules/rules_and_downtime.html#tactical-combat"
                        })
                    else:
                        soak_mods.append({
                            "source": a_name,
                            "value": f"+{a_dr} DR",
                            "type": "armor gear",
                            "notes": f"Armor provides +{a_dr} to Defense Rating",
                            "rule_anchor": "rules/rules_and_downtime.html#tactical-combat"
                        })
        else:
            soak_mods.extend([
                {"source": "Securetech SkinShield", "value": "+2 DR", "type": "armor gear", "notes": "Form-fitting under-armor layer adds +2 to Defense Rating", "rule_anchor": "rules/rules_and_downtime.html#tactical-combat"},
                {"source": "Ballistic Hood", "value": "+1 DR", "type": "armor gear", "notes": "Integrated head protection adds +1 to Defense Rating", "rule_anchor": "rules/rules_and_downtime.html#tactical-combat"}
            ])

        if len(soak_mods) > threshold:
            results.append({
                "category": "Damage Resistance & Protection",
                "name": "Damage Resistance Soak & Defense Rating (DR)",
                "total_pool": f"{bod + 4}d6 Soak / 6 DR",
                "base_summary": f"Body {bod} + Bone Density R4 (+4) + SkinShield (+2 DR) + Ballistic Hood (+1 DR)",
                "modifiers": soak_mods,
                "stacking_legality": "Bone Density provides +4 Body soak dice, reaching the +4 SRMG Augmentation Soak limit. Armor layers provide Defense Rating (DR) rather than soak dice, obeying SR6 unbundled armor rules.",
                "operational_constraints": "SkinShield has 0 Social Modifier, allowing full concealment in formal, corporate, or street environments.",
                "count": len(soak_mods)
            })

    # 4. Condition Monitors & Wound Mitigation (Data-Driven from Body & Willpower)
    wil = int(attrs.get("willpower", 1))
    base_phys_boxes = (bod + 1) // 2 + 8
    base_stun_boxes = (wil + 1) // 2 + 8

    stun_mods = [
        {"source": "Natural Willpower Formula", "value": f"{base_stun_boxes} boxes", "type": "attribute", "notes": f"Base formula: ceil(WIL {wil} / 2) + 8", "rule_anchor": ""}
    ]
    extra_stun = 0
    wound_shift = 0

    # Inspect qualities and nanotech for condition monitor bonuses
    qualities = data.get("qualities", {})
    pos_q = qualities.get("positive", []) if isinstance(qualities, dict) else []
    for q in pos_q:
        q_name = q.get("name", str(q)) if isinstance(q, dict) else str(q)
        if "toughness" in q_name.lower():
            extra_stun += 1
            stun_mods.append({
                "source": q_name,
                "value": "+1 box",
                "type": "quality",
                "notes": "Expands Condition Monitor capacity",
                "rule_anchor": "rules/rules_and_downtime.html"
            })
        if "pain tolerance" in q_name.lower() or "high pain" in q_name.lower():
            wound_shift += 1
            stun_mods.append({
                "source": q_name,
                "value": "-1 wound step",
                "type": "quality",
                "notes": "Ignores wound penalties up to rating",
                "rule_anchor": "rules/rules_and_downtime.html"
            })

    if identity.get("is_monad"):
        stun_mods.append({
            "source": "Monad Toughness Swarm Protocol",
            "value": "+1 box, -1 wound step",
            "type": "monad ability",
            "notes": "Internal nanite swarm absorbs kinetic shock and shifts wound penalty thresholds",
            "rule_anchor": "rules/rules_and_downtime.html#monad-nanite-boosts"
        })
        extra_stun += 1
        wound_shift += 1

    if len(stun_mods) > threshold:
        shift_note = f" (Wound Shift -{wound_shift})" if wound_shift > 0 else ""
        results.append({
            "category": "Health & Condition Monitors",
            "name": "Stun Condition Monitor & Wound Resistance",
            "total_pool": f"{base_stun_boxes + extra_stun} Stun Boxes{shift_note}",
            "base_summary": f"Base {base_stun_boxes} boxes + Enhancements (+{extra_stun} boxes)",
            "modifiers": stun_mods,
            "stacking_legality": "Condition Monitor expansions increase damage thresholds rather than test pools, avoiding dice pool caps entirely.",
            "operational_constraints": f"Wound penalties apply every 3 boxes of damage taken (adjusted by {wound_shift} box threshold shift)." if wound_shift > 0 else "Wound penalties apply every 3 boxes of damage taken.",
            "count": len(stun_mods)
        })

    # 5. Magic Actions & Foci Protocols (Velvet & Awakened)
    mag_val = int(attrs.get("magic", 0))
    if mag_val > 0:
        magic_pools = ModifierEngine.get_magic_action_pools(data, enhanced=True)

        # 1. Spellcasting & Sorcery
        spell_opt = magic_pools.get("spellcasting")
        if spell_opt:
            sorc_mods = []
            for c in spell_opt.components:
                for m in c.modifiers:
                    if m.enabled:
                        sorc_mods.append({
                            "source": m.source,
                            "value": f"+{m.value}",
                            "type": m.type,
                            "notes": getattr(m, "notes", None) or "Magic-linked focus or attribute augmentation",
                            "rule_anchor": getattr(m, "rule_anchor", None) or "rules/rules_and_downtime.html#foci"
                        })
            if spell_opt.specialization:
                sorc_mods.append({
                    "source": spell_opt.specialization.source,
                    "value": f"+{spell_opt.specialization.value}",
                    "type": "specialization",
                    "notes": "Applies +2 bonus dice to Spellcasting tests",
                    "rule_anchor": "rules/rules_and_downtime.html#spellcasting"
                })
            for m in spell_opt.tactical_modifiers:
                sorc_mods.append({
                    "source": m.source,
                    "value": f"+{m.value}",
                    "type": m.type,
                    "notes": getattr(m, "notes", None) or "Adept ability enhancement",
                    "rule_anchor": getattr(m, "rule_anchor", None) or "rules/rules_and_downtime.html#adept-powers"
                })
            if len(sorc_mods) >= threshold:
                results.append({
                    "category": "Magic & Foci Protocols",
                    "name": "Spellcasting (Sorcery)",
                    "total_pool": f"{spell_opt.total_pool}d6 ({spell_opt.bought_hits} Bought Hits)",
                    "base_summary": f"{spell_opt.get_base_stat_skill_string()} + {spell_opt.get_modifiers_breakdown_string()}",
                    "modifiers": sorc_mods,
                    "stacking_legality": "Power Focus (+3) operates within the SRMG +4 Augmentation limit for Magic. Skill Specialization (+2) is an exempt modifier under SRMG multi-component rules.",
                    "operational_constraints": "Requires Power Focus to be bonded and carried. Sustained spells maintained via Focused Concentration R3.",
                    "count": len(sorc_mods)
                })

        # 2. Spirit Channeling Inhabitation
        chan_opt = magic_pools.get("channeling")
        if chan_opt:
            chan_mods = []
            for c in chan_opt.components:
                for m in c.modifiers:
                    if m.enabled:
                        chan_mods.append({
                            "source": m.source,
                            "value": f"+{m.value}",
                            "type": m.type,
                            "notes": getattr(m, "notes", None) or "Magic-linked focus bonus",
                            "rule_anchor": getattr(m, "rule_anchor", None) or "rules/rules_and_downtime.html#foci"
                        })
            for m in chan_opt.action_modifiers:
                chan_mods.append({
                    "source": m.source,
                    "value": f"+{m.value}",
                    "type": m.type,
                    "notes": "Initiate Grade bonus added to Channeling test (Street Wyrd p. 122)",
                    "rule_anchor": "rules/rules_and_downtime.html#channeling-and-spirit-protocols"
                })
            if len(chan_mods) >= threshold:
                results.append({
                    "category": "Magic & Spirit Protocols",
                    "name": "Spirit Channeling (Inhabitation)",
                    "total_pool": f"{chan_opt.total_pool}d6 ({chan_opt.bought_hits} Bought Hits)",
                    "base_summary": f"{chan_opt.get_base_stat_skill_string()} + {chan_opt.get_modifiers_breakdown_string()}",
                    "modifiers": chan_mods,
                    "stacking_legality": "Power Focus (+3) applies directly to Magic component. Initiate Grade applies as an action-component modifier, stacking legally.",
                    "operational_constraints": "Requires conscious inhabitation of an existing bound spirit (Force 3 or Force 5). Grants dual natured state and physical attribute boosts.",
                    "count": len(chan_mods)
                })

        # 3. Drain Resistance Soak
        drain_opt = magic_pools.get("drain_resistance")
        if drain_opt:
            drain_mods = []
            for c in drain_opt.components:
                for m in c.modifiers:
                    if m.enabled:
                        drain_mods.append({
                            "source": f"{c.name}: {m.source}",
                            "value": f"+{m.value}",
                            "type": m.type,
                            "notes": "Sustained Increase Attribute Health spell (+4 SRMG Augmentation Cap)",
                            "rule_anchor": "rules/rules_and_downtime.html#sustained-spells"
                        })
            if len(drain_mods) >= threshold:
                results.append({
                    "category": "Magic & Tradition Defenses",
                    "name": "Drain Resistance (Shinto / Musok)",
                    "total_pool": f"{drain_opt.total_pool}d6 ({drain_opt.bought_hits} Bought Hits)",
                    "base_summary": f"{drain_opt.get_base_stat_skill_string()} + {drain_opt.get_modifiers_breakdown_string()}",
                    "modifiers": drain_mods,
                    "stacking_legality": "Increase Attribute spells boost Willpower (+4) and Charisma (+4) up to the SRMG +4 Augmentation limit per attribute, stacking across the two tradition components.",
                    "operational_constraints": "Sustained with 0 sustaining penalties under Focused Concentration (Rating 3).",
                    "count": len(drain_mods)
                })

        # 4. Social Test Pools (Leadership, Influence, Con)
        social_pools = ModifierEngine.get_social_action_pools(data, enhanced=True)
        if social_pools:
            adept_list = data.get("adept_powers", [])
            has_cmd_presence = any("command presence" in p.get("name", "").lower() for p in adept_list)
            cosmetic_power = next((p for p in adept_list if "cosmetic" in p.get("name", "").lower()), None)
            cosmetic_rating = cosmetic_power.get("rating", 0) if cosmetic_power else 0
            cha_val = int(attrs.get("charisma", 0))

            # 4a. Influence (Leadership)
            infl_skill = next((s for s in data.get("skills", []) if s.get("name", "").lower() == "influence"), None)
            if infl_skill:
                infl_rating = infl_skill.get("rating", 0)
                lead_mods = [
                    {
                        "source": "Charisma: Increase Attribute (+4 Sustained)",
                        "value": "+4",
                        "type": "spell",
                        "notes": "Sustained Increase Attribute Health spell (+4 SRMG Augmentation Cap)",
                        "rule_anchor": "rules/rules_and_downtime.html#sustained-spells"
                    }
                ]
                if has_cmd_presence:
                    lead_mods.append({
                        "source": "Command Presence (Rating 1)",
                        "value": "+2",
                        "type": "adept_power",
                        "notes": "Grants +2 dice and +1 Edge on Leadership tests; reduces Small Unit Tactics threshold by -2",
                        "rule_anchor": "rules/rules_and_downtime.html#adept-powers"
                    })

                if len(lead_mods) >= threshold:
                    cmd_bonus = 2 if has_cmd_presence else 0
                    lead_total = infl_rating + cha_val + 4 + cmd_bonus
                    lead_hits = lead_total // 4
                    results.append({
                        "category": "Social & Leadership Actions",
                        "name": "Influence (Leadership)",
                        "total_pool": f"{lead_total}d6 ({lead_hits} Bought Hits; +1 Edge)",
                        "base_summary": f"Influence {infl_rating} + Charisma {cha_val} + Sustained CHA (+4) + Command Presence (+{cmd_bonus})",
                        "modifiers": lead_mods,
                        "stacking_legality": "Command Presence (+2 dice) is an adept power bonus stacking legally with sustained attribute augmentation (+4).",
                        "operational_constraints": "Tactical commands and squad leadership. Grants +1 Edge on Leadership tests and reduces Small Unit Tactics threshold by -2.",
                        "count": len(lead_mods)
                    })

                # 4b. Social Negotiation & Etiquette (Influence)
                gear_items = (data.get("gear") or []) + (data.get("armors") or []) + (data.get("armor") or [])
                has_tres_chic = any("chic" in str(g).lower() for g in gear_items)
                infl_mods = [
                    {
                        "source": "Charisma: Increase Attribute (+4 Sustained)",
                        "value": "+4",
                        "type": "spell",
                        "notes": "Sustained Increase Attribute Health spell (+4 SRMG Augmentation Cap)",
                        "rule_anchor": "rules/rules_and_downtime.html#sustained-spells"
                    }
                ]
                if has_tres_chic:
                    infl_mods.append({
                        "source": "Ares Skinshield (Très Chic x2)",
                        "value": "+4 Social Rating",
                        "type": "gear",
                        "notes": f"Custom tailored high-fashion tailoring boosts Social Rating to {cha_val + 4 + 4} (CHA {cha_val + 4} + 4)",
                        "rule_anchor": "rules/rules_and_downtime.html"
                    })

                if len(infl_mods) >= threshold:
                    infl_total = infl_rating + cha_val + 4
                    infl_hits = infl_total // 4
                    results.append({
                        "category": "Social & Face Actions",
                        "name": "Social Negotiation & Etiquette (Influence)",
                        "total_pool": f"{infl_total}d6 ({infl_hits} Bought Hits; Social Rating {cha_val + 4 + 4})",
                        "base_summary": f"Influence {infl_rating} + Charisma {cha_val} + Sustained CHA (+4)",
                        "modifiers": infl_mods,
                        "stacking_legality": "Sustained Charisma (+4) operates within the +4 augmented attribute limit. Très Chic modifies Social Rating directly without modifying the dice pool, avoiding dice pool caps entirely.",
                        "operational_constraints": "Standard social negotiation, etiquette, networking, and face protocols.",
                        "count": len(infl_mods)
                    })

            # 4c. Deception & Fast-Talk (Con)
            con_skill = next((s for s in data.get("skills", []) if s.get("name", "").lower() == "con"), None)
            if con_skill:
                con_rating = con_skill.get("rating", 0)
                con_mods = [
                    {
                        "source": "Charisma: Increase Attribute (+4 Sustained)",
                        "value": "+4",
                        "type": "spell",
                        "notes": "Sustained Increase Attribute Health spell (+4 SRMG Augmentation Cap)",
                        "rule_anchor": "rules/rules_and_downtime.html#sustained-spells"
                    }
                ]
                if cosmetic_rating:
                    con_mods.append({
                        "source": f"Cosmetic Control (Rating {cosmetic_rating})",
                        "value": "-1 Edge cost",
                        "type": "adept_power",
                        "notes": "Reduces the cost of Edge Boosts by -1 for all Con tests (Acting, Disguise, Impersonation)",
                        "rule_anchor": "rules/rules_and_downtime.html#adept-powers"
                    })

                if len(con_mods) >= threshold:
                    con_total = con_rating + cha_val + 4
                    con_hits = con_total // 4
                    results.append({
                        "category": "Social & Deception Actions",
                        "name": "Deception & Fast-Talk (Con)",
                        "total_pool": f"{con_total}d6 ({con_hits} Bought Hits; -1 Edge Cost)",
                        "base_summary": f"Con {con_rating} + Charisma {cha_val} + Sustained CHA (+4)",
                        "modifiers": con_mods,
                        "stacking_legality": "Cosmetic Control provides an Edge economy discount rather than a direct dice pool bonus, stacking legally without capping constraints.",
                        "operational_constraints": "Fast-talk, deception, impersonation, and blending personas.",
                        "count": len(con_mods)
                    })

    return results


def render_multi_modifier_interactions(char_id: str, threshold: int = 2) -> str:
    """
    Renders structured Markdown callout boxes and breakdown tables for any test pool,
    attribute, or derived stat with more than `threshold` active modifiers.
    """
    interactions = get_multi_modifier_interactions(char_id, threshold=threshold)
    if not interactions:
        return "*(No pools currently exceed the multi-modifier interaction threshold)*\n"

    sections = []
    sections.append(f"> **Automated Multi-Modifier Audit**: The following {len(interactions)} tests, pools, and derived statistics utilize **more than {threshold} active modifiers**, requiring explicit mechanical interaction auditing under SRMG rules.\n")

    for item in interactions:
        title = f"⚡ {item['category'].upper()}: {item['name']} ({item['total_pool']})"
        rows = [
            f"::: {{.callout-note icon=false title=\"{title}\"}}",
            f"**Derivation**: `{item['base_summary']}`  ",
            f"**Active Interacting Modifiers ({item['count']})**:\n",
            "| Modifier Source | Type | Value / Effect | Notes & Operational Mechanism | Citation / Link |",
            "| :--- | :---: | :---: | :--- | :--- |"
        ]
        for m in item["modifiers"]:
            source_link = f"[{m['source']}]({m['rule_anchor']})" if m.get("rule_anchor") else f"**{m['source']}**"
            val_str = f"+{m['value']}" if isinstance(m['value'], int) and m['value'] > 0 else str(m['value'])
            rows.append(f"| {source_link} | `{m['type']}` | **{val_str}** | {m['notes']} | `{m.get('rule_anchor') or 'Core Rules'}` |")

        rows.append(f"\n* **Stacking Legality & Caps Check**: {item['stacking_legality']}")
        rows.append(f"* **Operational Constraints & Interdependencies**: {item['operational_constraints']}")
        rows.append(":::\n")
        sections.append("\n".join(rows))

    return "\n\n".join(sections)


# ============================================================================
# Dynamic Rules Page Re-exports
# ============================================================================

from sr6core.rules.matrix_actions import render_matrix_actions_markdown
from sr6core.rules.conjuring import (
    render_downtime_binding_markdown,
    calculate_downtime_binding_table,
    render_sprite_stable,
)
