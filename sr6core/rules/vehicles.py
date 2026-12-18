"""
Vehicle & Drone Modification Parser, Augmented Profile Calculator, and Rigging Engine for SR6.

Supports:
  - Dynamic Vehicle Modifications (Structural Body, Armor Increase, Enhanced Sensors, Rotor Propulsion, Wrist Shields)
  - Standardized SR6 Single-Line Abbreviations (HAN, ACC, SPD, BOD, ARM, PLT, SEN)
  - Pilot Origins & Emergent AI Rigging Evaluation (Inhabited Override, Remote AR, Autopilot)

FUTURE RIGGER & RCC EXPANSION HOOKS:
  When expanding to meat-space riggers and RCC-based rigging:
  - Mode 1 (Autopilot): Drone Pilot + Shared RCC Autosofts
  - Mode 2 (Remote AR): Meat Physical Stats (BOD, AGI, REA, STR) + PC Skills (Piloting, Firearms, Stealth)
  - Mode 3 (Remote VR): Meat Mental Stats (WIL, LOG, INT, CHA) + PC Skills
  - Mode 4 (Jumped-In VR): Meat Mental Stats + PC Skills + Control Rig Rating (applies to AR, DR, threshold reductions)
  - Mode 5 (Autosoft Substitution): Emergent Intelligence or Pilot Origins substituting Autosofts
  - Mode 6 (Sprite / Form Override): Sprite Power Override or Enhance Automaton Complex Form
  - RCC Features: Noise Reduction (reduces distance/spam penalties), Program Sharing (Autosofts broadcast to swarm).
"""

import math
import re
from typing import Dict, Any, List, Optional, Tuple
from sr6core.rules.modifiers import ModifierEngine


def _resolve_sensor_upgrade(base_sensor: int, mod_text: str) -> Optional[Tuple[int, int]]:
    """
    Resolve (target_hardware_sensor, slots_cost) for Enhanced/Increased Sensors mods (DC p. 120, 142; SR6 FAQ).
    Under Double Clutch p. 142 and the Official SR6 FAQ, vehicle/drone Sensor attributes ignore CRB p. 277
    package size caps and scale up to Rating 9.
    """
    m_low = mod_text.lower()
    m = re.search(r"(?:enhanced|increased)\s+sensors?\s*(?:\((?:rating|r)?\s*)?(\+?)\s*(\d+)\)?", m_low)
    if not m:
        return None
    has_plus = m.group(1) == "+"
    val = int(m.group(2))
    if val > base_sensor and not has_plus:
        target = min(9, val)
    else:
        target = min(9, base_sensor + val)
    slots = max(0, target - base_sensor)
    return target, slots


def parse_vehicle_modifications(drone_dict: Dict[str, Any], char_data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Parses a vehicle or drone's modifications list and returns the augmented chassis profile.
    Uncapped for Body, Armor, and Sensors.
    """
    name = drone_dict.get("name", "Drone")
    body = int(drone_dict.get("body", 1))
    armor = int(drone_dict.get("armor", 0))
    pilot = int(drone_dict.get("pilot", 2))
    sensor = int(drone_dict.get("sensor", 2))
    speed = drone_dict.get("speed", 30)
    h_on = drone_dict.get("handling_on", 3)
    h_off = drone_dict.get("handling_off", h_on)
    a_on = drone_dict.get("accel_on", 5)
    a_off = drone_dict.get("accel_off", a_on)
    mods = drone_dict.get("modifications", [])

    body_bonus = 0
    armor_bonus = 0
    sensor_bonus = 0
    hardware_sensor = sensor
    has_rotor = False
    has_retractable_skates = False
    has_wheeled = False
    has_vector = False
    has_wrist_shield = False
    has_ram_plate = False
    notes_list = []

    # Inspect Character Network Sensor Upgrade
    if char_data:
        qualities = char_data.get("qualities", {})
        pos_q = qualities.get("positive", []) if isinstance(qualities, dict) else []
        pos_names = [q.get("name", "").lower() if isinstance(q, dict) else str(q).lower() for q in pos_q]
        if any("sensor upgrade" in qn or "sensor_upgrade" in qn for qn in pos_names):
            sensor_bonus += 1
            notes_list.append("Network Sensor Upgrade (+1)")

    # Anthroform Drone Detection
    is_anthro = any(k in name.lower() for k in ["butler", "man-at-arms", "man_at_arms", "samurai", "duelist", "anthro"]) or "anthro" in str(drone_dict.get("category", "")).lower()

    has_smart_tires = False
    improved_accel_ranks = 0
    top_speed_ranks = 0

    # Parse Modifications
    for m in mods:
        m_str = str(m).strip()
        m_lower = m_str.lower()

        # 1. Structural Integrity (+Body)
        struct_match = re.search(r"structural\s+integrity\s+(\d+)", m_lower)
        if struct_match:
            b_val = int(struct_match.group(1))
            body_bonus += b_val
            notes_list.append(f"Structural Integrity (+{b_val} BOD)")

        # 2. Armor Increase (+Armor)
        armor_match = re.search(r"armor\s+increase\s+(\d+)", m_lower)
        if armor_match:
            a_val = int(armor_match.group(1))
            armor_bonus += a_val
            notes_list.append(f"Armor Increase (+{a_val} ARM)")

        # 3. Enhanced / Increased Sensors (Rating replacement / upgrade, DC p. 120, 142; SR6 FAQ ignores p. 277 size cap)
        sens_res = _resolve_sensor_upgrade(sensor, m_str)
        if sens_res is not None:
            target_hardware, _ = sens_res
            if target_hardware >= hardware_sensor:
                hardware_sensor = target_hardware
                notes_list = [n for n in notes_list if not n.startswith("Enhanced Sensors (")]
                if target_hardware > sensor:
                    sensor_bonus = max(sensor_bonus, (target_hardware - sensor) + (1 if any("Network Sensor Upgrade" in n for n in notes_list) else 0))
                    notes_list.append(f"Enhanced Sensors ({sensor} -> {target_hardware} SEN)")
                else:
                    notes_list.append(f"Enhanced Sensors (Rating {target_hardware})")

        # 4. Secondary Propulsion (Rotor)
        if "rotor" in m_lower:
            has_rotor = True

        # 4b. Secondary Propulsion (Wheeled)
        if "wheeled" in m_lower:
            has_wheeled = True

        # 4c. Secondary Propulsion (Vector Thrust / LAV)
        if "vector" in m_lower or "lav" in m_lower:
            has_vector = True

        # 4d. Improved Acceleration & Top Speed Increase (DC p. 134, 138)
        imp_acc_m = re.search(r"improved\s+acceleration(?:\s*\(?(\d+)(?:\s*ranks?)?\)?)?", m_lower)
        if imp_acc_m and "rp purposes only" not in m_lower:
            improved_accel_ranks = int(imp_acc_m.group(1)) if imp_acc_m.group(1) else 1

        top_spd_m = re.search(r"top\s+speed\s+increase(?:\s*\(?(\d+)(?:\s*ranks?)?\)?)?", m_lower)
        if top_spd_m and "rp purposes only" not in m_lower:
            top_speed_ranks = int(top_spd_m.group(1)) if top_spd_m.group(1) else 1

        # 5. Retractable Skates
        if "skates" in m_lower:
            has_retractable_skates = True

        # 6. Wrist Shield
        if "wrist shield" in m_lower or "wrist_shield" in m_lower:
            has_wrist_shield = True

        # 7. RAM Plating
        ram_match = re.search(r"ram\s+plating\s+(\d+)", m_lower)
        if ram_match:
            ram_val = int(ram_match.group(1))
            armor_bonus += ram_val
            notes_list.append(f"RAM Plating (+{ram_val} ARM)")

        # 7b. Ram Plate (DC p. 144: Standard hardpoint; +Body to Ramming AR, halves return damage)
        if "ram plate" in m_lower or "ram_plate" in m_lower:
            has_ram_plate = True
            if not any("Ram Plate" in n for n in notes_list):
                notes_list.append("Ram Plate (+BOD Ram AR, ½ Return DMG)")

        # 8. Smart Tires
        if "smart tires" in m_lower or "smart_tires" in m_lower:
            has_smart_tires = True
            if not any("Smart Tires" in n for n in notes_list):
                notes_list.append("Smart Tires (+5 ACC, +10 SPD Interval)")

    # Anthroform Drone Armor Stacking:
    # Anthrodrones may wear metahuman armor (highest primary DR + cumulative layers) or use natural vehicle armor (whichever is higher).
    # Both can deploy a Wrist Shield for an additional +4 Defense Rating.
    
    shield_dr = 4 if has_wrist_shield else 0
    if has_wrist_shield and not any("Wrist Shield" in n for n in notes_list):
        notes_list.append("Wrist Shield (+4 ARM)")

    if is_anthro and char_data:
        armors = char_data.get("armors", [])
        primary_armor = 0
        cumulative_armor = 0
        worn_notes = []
        for a in armors:
            if isinstance(a, dict):
                a_name = a.get("name", "")
                rating = int(a.get("rating", a.get("armor", 0)))
                is_primary = a.get("primary", True)
                if is_primary:
                    if rating > primary_armor:
                        primary_armor = rating
                else:
                    cumulative_armor += rating
                    worn_notes.append(f"{a_name} (+{rating})")
        
        total_worn_armor = primary_armor + cumulative_armor
        vehicle_built_in = armor + armor_bonus
        
        if total_worn_armor > vehicle_built_in:
            effective_base_armor = total_worn_armor
            notes_list.append(f"Worn Anthro Armor ({total_worn_armor}: Primary {primary_armor} + Cumulative {cumulative_armor})")
        else:
            effective_base_armor = vehicle_built_in

        aug_armor = effective_base_armor + shield_dr
    else:
        aug_armor = armor + armor_bonus + shield_dr

    aug_body = body + body_bonus
    # Inhabited / Override Pilot & Designer Quality (+1 Pilot, 2 Noise Reduction on Home Device)
    is_home_device = any(k in name.lower() for k in ["man-at-arms", "man_at_arms", "butler", "home device", "primary chassis"])
    res = int(char_data.get("attributes", {}).get("resonance", 9)) if char_data else 9
    pos_qualities = char_data.get("qualities", {}).get("positive", []) if char_data else []
    has_designer = any("designer" in str(q.get("name", q) if isinstance(q, dict) else q).lower() for q in pos_qualities)
    designer_pilot_bonus = 1 if has_designer else 0

    if is_home_device:
        inhabited_body = aug_body  # Home Device tuning shifted from Body to Sensor (+1 SEN)
        focus_mods = ModifierEngine.get_focus_modifiers(char_data, "resonance") if char_data else []
        focus_bonus = sum(fm.value for fm in focus_mods)
        if has_designer:
            inhabited_pilot = res + designer_pilot_bonus
        else:
            inhabited_pilot = res + focus_bonus
        if has_designer:
            notes_list.append("Designer Quality (+1 Pilot, 2 Noise Reduction on Home Device)")
        notes_list.append("Home Device Tuning (+1 SEN)")
        pilot_str = f"{pilot} (Override: {inhabited_pilot})"
    else:
        inhabited_body = aug_body
        inhabited_pilot = pilot
        pilot_str = str(pilot)

    home_device_sensor_bonus = 1 if is_home_device else 0
    aug_sensor = sensor + sensor_bonus + home_device_sensor_bonus

    cfs = char_data.get("complex_forms", []) if char_data else []
    has_enlighten = any("enlighten" in (cf.get("name", "") if isinstance(cf, dict) else str(cf)).lower() for cf in cfs)
    if has_enlighten and is_home_device:
        cf_pools = ModifierEngine.get_matrix_action_pools(char_data) if char_data else {}
        cf_obj = cf_pools.get("complex_forms")
        cf_hits = getattr(cf_obj, "bought_hits", 0) if cf_obj is not None else 0
        enlighten_bonus = min(hardware_sensor, cf_hits) if cf_hits > 0 else hardware_sensor
    else:
        enlighten_bonus = 0
    enlightened_sensor = aug_sensor + enlighten_bonus
    if enlighten_bonus:
        notes_list.append(f"Enlighten Automaton (+{enlighten_bonus} SEN when sustained)")
        sensor_str = f"{hardware_sensor} (Attribute: {aug_sensor}, Enlightened: {enlightened_sensor})"
    elif aug_sensor != hardware_sensor:
        sensor_str = f"{hardware_sensor} (Attribute: {aug_sensor})"
    else:
        sensor_str = str(aug_sensor)

    # Clean Top Row Handling, Accel & Speed strings
    han_str = f"{h_on}/{h_off}"
    acc_str = f"{a_on}/{a_off}"
    spd_str = str(speed)

    # 2nd Row Mobility & Propulsion Modes (Rotor, Wheeled & Retractable Skates)
    mobility_parts = []
    if has_rotor:
        mobility_parts.append("Rotor: Han 5, Acc 10, SPD 120 (20)")
    if has_wheeled:
        if has_smart_tires:
            mobility_parts.append("Wheeled (Smart Tires): Han 3/4, Acc 15, SPD 25/120")
        else:
            mobility_parts.append("Wheeled: Han 3/4, Acc 10, SPD 15/120")
    if has_retractable_skates:
        mobility_parts.append("Skates: 10/30/+2")
    if has_vector:
        vt_acc = 25 + improved_accel_ranks * math.ceil(25 * 0.30)
        vt_top = 300 + top_speed_ranks * math.ceil(300 * 0.20)
        mobility_parts.append(f"Vector Thrust (LAV): Han 4, Acc {vt_acc}, SPD 50/{vt_top} (Iron-Man thrusters)")
    mobility_str = ". ".join(mobility_parts)

    return {
        "name": name,
        "is_home_device": is_home_device,
        "base_body": body,
        "augmented_body": aug_body,
        "inhabited_body": inhabited_body,
        "base_armor": armor,
        "chassis_armor": effective_base_armor if (is_anthro and char_data) else (armor + armor_bonus),
        "shield_dr": shield_dr,
        "augmented_armor": aug_armor,
        "base_pilot": pilot,
        "inhabited_pilot": inhabited_pilot,
        "base_sensor": sensor,
        "hardware_sensor": hardware_sensor,
        "augmented_sensor": aug_sensor,
        "enlightened_sensor": enlightened_sensor,
        "sensor_str": sensor_str,
        "handling_str": han_str,
        "accel_str": acc_str,
        "speed_str": spd_str,
        "pilot_str": pilot_str,
        "has_rotor": has_rotor,
        "has_skates": has_retractable_skates,
        "has_ram_plate": has_ram_plate,
        "mobility_str": mobility_str,
        "notes": notes_list,
        "mod_slots": calculate_vehicle_mod_slots(drone_dict, char_data=char_data),
        "summary_line": (
            f"HAN: {han_str} | ACC: {acc_str} | SPD: {spd_str} | "
            f"BOD: {aug_body} | ARM: {aug_armor} | "
            f"PLT: {pilot_str} | SEN: {sensor_str}"
        )
    }


def calculate_vehicle_mod_slots(
    drone_dict: Dict[str, Any],
    char_data: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Computes Double Clutch (p. 120) vehicle & drone modification slots, hardpoints,
    and cyberlimb internal capacity accounting.

    Rules:
      - A vehicle or drone has Chassis, Powertrain, and Electronic mod slots equal to
        its unmodified Body in each category. Body increases (e.g. Structural Integrity)
        do not increase mod slots.
      - 2:1 permanent shifting: Available slots in any category can be shifted to another
        at a 2:1 ratio (spending 2 available slots to gain 1 needed slot).
      - Automated least-used conversion: When a category has a deficit, slots are automatically
        pulled from the category with the highest remaining available capacity.
      - Matching components replacement differential: Replacing a base component with a
        higher rating costs (rating - base) slots.
      - SRM Anthroform Limb Rule: Stock limbs on anthroform drones cost 0 Chassis slots and
        have 0 cyberware capacity. Replacing a stock limb with an actual cyberlimb costs 0
        additional Chassis slots (1-for-1 exchange) and unlocks full cyberlimb capacity.
      - Hardpoints: Base Standard Hardpoints = Body // 3.
    """
    name = drone_dict.get("name", "Drone")
    ref = str(drone_dict.get("ref", "")).lower()
    body = int(drone_dict.get("body", 1))
    base_sensor = int(drone_dict.get("sensor", 1))
    is_anthro = any(k in name.lower() for k in ["butler", "man-at-arms", "man_at_arms", "samurai", "duelist", "anthro"]) or "anthro" in str(drone_dict.get("category", "")).lower()
    is_small = "small" in str(drone_dict.get("category", "")).lower()

    base_slots = {
        "chassis": body,
        "powertrain": body,
        "electronic": body
    }

    if is_small and body > 3:
        base_hardpoints = 0.5  # 1 small hardpoint = 0.5 standard
        hp_type_desc = "Small (1)"
    elif body >= 3:
        base_hardpoints = body // 3
        hp_type_desc = f"Standard ({base_hardpoints})"
    else:
        base_hardpoints = 0
        hp_type_desc = "None (0)"

    raw_mods = list(drone_dict.get("modifications", []))
    accessories = list(drone_dict.get("accessories", []))
    all_mod_items = raw_mods + [a for a in accessories if a not in raw_mods]

    categorized = {
        "chassis": [],
        "powertrain": [],
        "electronic": [],
        "hardpoint": [],
        "accessory": []
    }
    cyberlimbs = []

    # First pass: identify cyberlimbs
    for m in all_mod_items:
        m_str = str(m.get("name", m) if isinstance(m, dict) else m).strip()
        m_low = m_str.lower()
        if "rp purposes only" in m_low or "narrative/rp only" in m_low:
            continue
        if "cyberarm" in m_low or "cyberleg" in m_low or "cyberskull" in m_low or "cybertorso" in m_low:
            is_synth = "synthetic" in m_low
            base_cap = (8 if "arm" in m_low else (10 if "leg" in m_low else 2)) if is_synth else (15 if "arm" in m_low else (20 if "leg" in m_low else 4))
            cap_match = re.search(r"(\d+)\s+capacity", m_low)
            limb_cap = int(cap_match.group(1)) if cap_match else base_cap
            cyberlimbs.append({
                "name": m_str,
                "base_capacity": base_cap,
                "capacity": limb_cap,
                "used_capacity": 0,
                "items": []
            })

    # Second pass: classify modifications
    for m in all_mod_items:
        m_str = str(m.get("name", m) if isinstance(m, dict) else m).strip()
        m_low = m_str.lower()

        # 0. Narrative / RP-only inactive props (0 active mod slots claimed)
        if "rp purposes only" in m_low or "narrative/rp only" in m_low:
            categorized["accessory"].append({
                "name": m_str,
                "category": "accessory",
                "rating": None,
                "slots_cost": 0,
                "notes": "Narrative/RP prop only (consumes 0 active mod slots)",
                "rule_ref": "DC p. 120 (Inactive RP Prop)"
            })
            continue

        # 1. Weapon Mounts
        if "weapon mount" in m_low:
            x_m = re.search(r"x(\d+)", m_low)
            count = int(x_m.group(1)) if x_m else 1
            if "small" in m_low:
                hp_cost = 0.5 * count
                size_str = "Small"
            elif "large" in m_low:
                hp_cost = 2.0 * count
                size_str = "Large"
            elif "huge" in m_low:
                hp_cost = 3.0 * count
                size_str = "Huge"
            else:
                hp_cost = 1.0 * count
                size_str = "Standard"
            categorized["hardpoint"].append({
                "name": m_str,
                "category": "hardpoint",
                "rating": None,
                "slots_cost": 0,
                "hardpoints_used": hp_cost,
                "notes": f"Attached to {size_str} Hardpoint ({count}x)",
                "rule_ref": "DC p. 142"
            })
            continue

        # 2. Drone Rack / Bay
        if "drone rack" in m_low or "drone bay" in m_low:
            x_m = re.search(r"x(\d+)", m_low)
            count = int(x_m.group(1)) if x_m else 1
            if "mini" in m_low or "micro" in m_low:
                hp_cost = 0.5 * count
                size_str = "Mini/Micro"
            elif "medium" in m_low:
                hp_cost = 2.0 * count
                size_str = "Medium"
            elif "large" in m_low:
                hp_cost = 3.0 * count
                size_str = "Large"
            else:
                hp_cost = 1.0 * count
                size_str = "Small"
            categorized["hardpoint"].append({
                "name": m_str,
                "category": "hardpoint",
                "rating": None,
                "slots_cost": 0,
                "hardpoints_used": hp_cost,
                "notes": f"Drone Rack ({size_str})",
                "rule_ref": "DC p. 143"
            })
            continue

        # 3. Pop-Out Concealment (DC p. 143-144: Small = 0.5, Standard = 1, Large = 2, Huge = 3)
        if "pop-out concealment" in m_low:
            x_m = re.search(r"x(\d+)", m_low)
            count = int(x_m.group(1)) if x_m else 1
            if "small" in m_low:
                per_slot = 0.5
                size_str = "Small"
            elif "large" in m_low:
                per_slot = 2.0
                size_str = "Large"
            elif "huge" in m_low:
                per_slot = 3.0
                size_str = "Huge"
            else:
                per_slot = 1.0
                size_str = "Standard"
            slot_cost = per_slot * count
            categorized["chassis"].append({
                "name": m_str,
                "category": "chassis",
                "rating": None,
                "slots_cost": slot_cost,
                "notes": f"Conceals {size_str} weapon mounts under vehicle skin ({count}x)",
                "rule_ref": "DC p. 143-144"
            })
            continue

        # 3b. Ram Plate (DC p. 144: Standard hardpoint, 0 mod slots)
        if "ram plate" in m_low or "ram_plate" in m_low:
            categorized["hardpoint"].append({
                "name": m_str,
                "category": "hardpoint",
                "rating": None,
                "slots_cost": 0,
                "hardpoints_used": 1.0,
                "notes": "Adds Body to Ramming AR & halves return collision damage",
                "rule_ref": "DC p. 144"
            })
            continue

        # 4. Cyberlimb (Arm/Leg)
        if "cyberarm" in m_low or "cyberleg" in m_low:
            if is_anthro:
                slot_cost = 0
                notes = "Replaces stock anthro limb (0 Chassis slots per SRM guide). Unlocks cyberware capacity."
            else:
                slot_cost = 1
                notes = "Integrated cyberlimb mounted to chassis (1 Chassis slot)."
            categorized["chassis"].append({
                "name": m_str,
                "category": "chassis",
                "rating": None,
                "slots_cost": slot_cost,
                "notes": notes,
                "rule_ref": "DC p. 130, SRM Guide"
            })
            continue

        # 5. Cyberlimb Capacity Modules (Bulk Mod, Tesla Coil, Sensor Dazzler, Wrist Shield, Utility Kit)
        def _target_cyberlimb(side_hint: str) -> Optional[Dict[str, Any]]:
            if not cyberlimbs:
                return None
            if side_hint:
                for cl in cyberlimbs:
                    if side_hint in cl["name"].lower():
                        return cl
            return cyberlimbs[-1] if side_hint == "left" and len(cyberlimbs) > 1 else cyberlimbs[0]

        if "bulk modification" in m_low or "bulk mod" in m_low:
            bulk_m = re.search(r"(?:bulk\s+mod(?:ification)?)\s*(?:r|rating\s*)?(\d+)", m_low)
            b_val = int(bulk_m.group(1)) if bulk_m else 4
            side = "left" if "left" in m_low else ("right" if "right" in m_low else "")
            cl = _target_cyberlimb(side)
            if cl is not None:
                cl["capacity"] = max(cl["capacity"], cl.get("base_capacity", 8) + b_val)
                cl["items"].append(f"Bulk Modification R{b_val} (+{b_val} Cap)")
            categorized["accessory"].append({
                "name": m_str,
                "category": "accessory",
                "rating": b_val,
                "slots_cost": 0,
                "notes": f"Installed in Cyberlimb: +{b_val} internal capacity (Body Shop p. 44)",
                "rule_ref": "Body Shop p. 44"
            })
            continue

        if "tesla coil" in m_low:
            cl = _target_cyberlimb("right")
            if cl is not None:
                cl["used_capacity"] += 8
                cl["items"].append("Tesla Coil (8 Capacity, 5S(e) Spray 20m)")
                categorized["accessory"].append({
                    "name": m_str,
                    "category": "accessory",
                    "rating": None,
                    "slots_cost": 0,
                    "notes": "Installed in Cyberarm: 8 Capacity [c] (SS, 5S(e) Spray 20m)",
                    "rule_ref": "Body Shop p. 76"
                })
            else:
                categorized["accessory"].append({
                    "name": m_str,
                    "category": "accessory",
                    "rating": None,
                    "slots_cost": 0,
                    "notes": "Cyber implant weapon (5S(e) Spray 20m)",
                    "rule_ref": "Body Shop p. 76"
                })
            continue

        if "sensor dazzler" in m_low:
            cl = _target_cyberlimb("right")
            if cl is not None:
                cl["used_capacity"] += 4
                cl["items"].append("Sensor Dazzler (4 Capacity)")
            categorized["accessory"].append({
                "name": m_str,
                "category": "accessory",
                "rating": None,
                "slots_cost": 0,
                "notes": "Installed in Cyberarm: 4 Capacity [c] (Body Shop p. 35)",
                "rule_ref": "Body Shop p. 35"
            })
            continue

        if "wrist shield" in m_low:
            cl = _target_cyberlimb("left")
            if cl is not None:
                cl["used_capacity"] += 10
                cl["items"].append("Wrist Shield (10 Capacity, +4 DR)")
            categorized["accessory"].append({
                "name": m_str,
                "category": "accessory",
                "rating": None,
                "slots_cost": 0,
                "notes": "Installed in Cyberarm: 10 Capacity [c] (+4 DR, Body Shop p. 49)",
                "rule_ref": "Body Shop p. 49"
            })
            continue

        if "utility kit" in m_low:
            cl = _target_cyberlimb("left")
            if cl is not None:
                cl["used_capacity"] += 2
                cl["items"].append("Built-In Utility Kit (2 Capacity)")
            categorized["accessory"].append({
                "name": m_str,
                "category": "accessory",
                "rating": None,
                "slots_cost": 0,
                "notes": "Installed in Cyberarm: 2 Capacity [c] (Body Shop p. 49)",
                "rule_ref": "Body Shop p. 49"
            })
            continue

        # 6. Structural Integrity
        struct_m = re.search(r"structural\s+integrity\s+(\d+)", m_low)
        if struct_m:
            r_val = int(struct_m.group(1))
            categorized["chassis"].append({
                "name": m_str,
                "category": "chassis",
                "rating": r_val,
                "slots_cost": r_val,
                "notes": f"+{r_val} Body (Max 1/2 Base BOD)",
                "rule_ref": "DC p. 125"
            })
            continue

        # 7. Realistic Features
        real_m = re.search(r"realistic\s+features(?:\s*\(?(?:rating|r)?\s*)?(\d+)", m_low)
        if real_m:
            r_val = int(real_m.group(1))
            is_gnat = "gnat" in name.lower() or "gnat" in ref
            if is_gnat:
                # DC p. 146: MCT Gnat includes Realistic Features 4 as stock equipment (0 slots)
                slot_cost = max(0, r_val - 4)
                notes = (
                    f"Stock equipment per DC p. 146 (0 Chassis slots; Perception {r_val} threshold)"
                    if slot_cost == 0
                    else f"Upgraded stock Realistic Features (Differential: {r_val} - 4 = {slot_cost} slots)"
                )
                rule_ref = "DC p. 131, 146"
            else:
                slot_cost = r_val
                notes = f"Perception ({r_val}) threshold to identify as artificial"
                rule_ref = "DC p. 131"

            categorized["chassis"].append({
                "name": m_str,
                "category": "chassis",
                "rating": r_val,
                "slots_cost": slot_cost,
                "notes": notes,
                "rule_ref": rule_ref
            })
            continue

        # 8. RAM Plating
        ram_m = re.search(r"ram\s+plating\s+(\d+)", m_low)
        if ram_m:
            r_val = int(ram_m.group(1))
            categorized["chassis"].append({
                "name": m_str,
                "category": "chassis",
                "rating": r_val,
                "slots_cost": 0.5 * r_val,
                "notes": f"+{r_val} Armor, Edge on Stealth, noise modifier vs sensor locks",
                "rule_ref": "DC p. 134"
            })
            continue

        # 9. Armor Increase / Standard Armor
        arm_m = re.search(r"(?:armor\s+increase|standard\s+armor)\s+(\d+)", m_low)
        if arm_m:
            r_val = int(arm_m.group(1))
            categorized["chassis"].append({
                "name": m_str,
                "category": "chassis",
                "rating": r_val,
                "slots_cost": r_val,
                "notes": f"+{r_val} Armor",
                "rule_ref": "DC p. 133"
            })
            continue

        # 10. Secondary Propulsion
        if "propulsion" in m_low or "rotor" in m_low or "wheeled" in m_low:
            if "rotor" in m_low:
                s_cost = 4
                notes = "Han 5, Acc 10, SPD 120 (20)"
            elif "wheeled" in m_low:
                s_cost = 2
                has_st = any("smart tires" in str(x).lower() or "smart_tires" in str(x).lower() for x in all_mod_items)
                if has_st:
                    notes = "Han 3/4, Acc 15, SPD 25/120 (with Smart Tires: +5 ACC, +10 SPD Interval)"
                else:
                    notes = "Han 3/4, Acc 10, SPD 15/120"
            elif "tracked" in m_low:
                s_cost = 2
                notes = "Han 4/2, Acc 4, SPD 15/60"
            elif "hovercraft" in m_low:
                s_cost = 3
                notes = "Han 4, Acc 10, SPD 15/90"
            elif "vector" in m_low:
                s_cost = 5
                notes = "Han 4, Acc 25, SPD 50/300"
            else:
                s_cost = 3
                notes = "Secondary Propulsion System"
            categorized["powertrain"].append({
                "name": m_str,
                "category": "powertrain",
                "rating": None,
                "slots_cost": s_cost,
                "notes": notes,
                "rule_ref": "DC pp. 136-137"
            })
            continue

        # 10b. Improved Acceleration (DC p. 134)
        imp_acc_m = re.search(r"improved\s+acceleration(?:\s*\(?(\d+)(?:\s*ranks?)?\)?)?", m_low)
        if imp_acc_m:
            r_val = int(imp_acc_m.group(1)) if imp_acc_m.group(1) else 1
            categorized["powertrain"].append({
                "name": m_str,
                "category": "powertrain",
                "rating": r_val,
                "slots_cost": r_val,
                "notes": f"+{r_val * 30}% Acceleration (round up per rank)",
                "rule_ref": "DC p. 134"
            })
            continue

        # 10c. Top Speed Increase (DC p. 138)
        top_spd_m = re.search(r"top\s+speed\s+increase(?:\s*\(?(\d+)(?:\s*ranks?)?\)?)?", m_low)
        if top_spd_m:
            r_val = int(top_spd_m.group(1)) if top_spd_m.group(1) else 1
            categorized["powertrain"].append({
                "name": m_str,
                "category": "powertrain",
                "rating": r_val,
                "slots_cost": r_val,
                "notes": f"+{r_val * 20}% Top Speed",
                "rule_ref": "DC p. 138"
            })
            continue

        # 10d. Hydrocarbon Fuel Converter (DC p. 135)
        if "hydrocarbon fuel converter" in m_low:
            categorized["powertrain"].append({
                "name": m_str,
                "category": "powertrain",
                "rating": None,
                "slots_cost": 2,
                "notes": "Electrical recharge from commercial hydrocarbon fuels",
                "rule_ref": "DC p. 135"
            })
            continue

        # 11. Nitro Boost
        if "nitro boost" in m_low:
            categorized["powertrain"].append({
                "name": m_str,
                "category": "powertrain",
                "rating": None,
                "slots_cost": 2,
                "notes": "Doubles Acceleration for 1D6 rounds (1 Wild Die)",
                "rule_ref": "DC pp. 134-135"
            })
            continue

        # 11b. Passive Stealth Features (DC p. 139)
        if "passive stealth features" in m_low:
            categorized["electronic"].append({
                "name": m_str,
                "category": "electronic",
                "rating": None,
                "slots_cost": 1,
                "notes": "+1 Detection threshold / -1 defender hit on Stealth",
                "rule_ref": "DC p. 139"
            })
            continue

        # 12. Chameleon Coating
        cham_m = re.search(r"chameleon\s+coating(?:\s*\(?(?:rating|r)?\s*(\d+)\)?)?", m_low)
        if cham_m:
            r_val = int(cham_m.group(1)) if cham_m.group(1) else 2
            categorized["electronic"].append({
                "name": m_str,
                "category": "electronic",
                "rating": r_val,
                "slots_cost": 2,
                "notes": f"Invisible (Improved) Rating {r_val}",
                "rule_ref": "DC p. 138"
            })
            continue

        # 13. Enhanced / Increased Sensors (DC p. 120, 142; SR6 FAQ)
        sens_res = _resolve_sensor_upgrade(base_sensor, m_str)
        if sens_res is not None:
            target_sen, slots_cost = sens_res
            existing_sen = [
                e for e in categorized["electronic"]
                if str(e.get("notes", "")).startswith("Enhanced Sensors Rating ")
            ]
            max_existing = max((int(e.get("rating") or 0) for e in existing_sen), default=0)
            if target_sen >= max_existing:
                categorized["electronic"] = [
                    e for e in categorized["electronic"]
                    if not str(e.get("notes", "")).startswith("Enhanced Sensors Rating ")
                ]
                categorized["electronic"].append({
                    "name": m_str,
                    "category": "electronic",
                    "rating": target_sen,
                    "slots_cost": slots_cost,
                    "notes": f"Enhanced Sensors Rating {target_sen} ({slots_cost} slots)",
                    "rule_ref": "DC p. 120, 142"
                })
            continue

        # 14. ECM
        ecm_m = re.search(r"ecm(?:\s+(\d+))?", m_low)
        if ecm_m:
            r_val = int(ecm_m.group(1)) if ecm_m.group(1) else 1
            categorized["electronic"].append({
                "name": m_str,
                "category": "electronic",
                "rating": r_val,
                "slots_cost": 1,
                "notes": f"ECM Rating {r_val} (Area or directional jammer)",
                "rule_ref": "DC p. 140"
            })
            continue

        # 15. Retrans Unit
        if "retrans" in m_low:
            categorized["electronic"].append({
                "name": m_str,
                "category": "electronic",
                "rating": None,
                "slots_cost": 1,
                "notes": "Signal rebroadcast eliminating accumulated noise",
                "rule_ref": "DC p. 141"
            })
            continue

        # 16. Smart Tires
        if "smart tires" in m_low or "smart_tires" in m_low:
            categorized["accessory"].append({
                "name": m_str,
                "category": "accessory",
                "rating": None,
                "slots_cost": 0,
                "notes": "+5 Acceleration, +10 Speed Interval (Wheeled mode, run-flat / adaptive terrain)",
                "rule_ref": "DC p. 120-121"
            })
            continue

        # 17. Accessories
        categorized["accessory"].append({
            "name": m_str,
            "category": "accessory",
            "rating": None,
            "slots_cost": 0,
            "notes": "Vehicle accessory (consumes 0 mod slots)",
            "rule_ref": "DC p. 120-121"
        })

    # Slot accounting & 2:1 shift
    cats = ["chassis", "powertrain", "electronic"]
    raw_used = {c: sum(m["slots_cost"] for m in categorized[c]) for c in cats}
    effective_cap = {c: base_slots[c] for c in cats}
    shifted_in = {c: 0 for c in cats}
    shifted_out = {c: 0 for c in cats}
    shifts_list = []

    # 1. Process explicit shifts if provided in drone_dict
    explicit_shifts = drone_dict.get("shifted_slots") or drone_dict.get("mod_slot_shifts") or {}
    if isinstance(explicit_shifts, dict):
        for k_s, v_s in explicit_shifts.items():
            m_sh = re.match(r"([a-zA-Z]+)_to_([a-zA-Z]+)", k_s.lower())
            if m_sh:
                f_c, t_c = m_sh.group(1), m_sh.group(2)
                if f_c in cats and t_c in cats and f_c != t_c:
                    spend = (int(v_s) // 2) * 2
                    gain = spend // 2
                    if spend > 0:
                        shifted_out[f_c] += spend
                        shifted_in[t_c] += gain
                        effective_cap[f_c] -= spend
                        effective_cap[t_c] += gain
                        shifts_list.append({
                            "from": f_c,
                            "to": t_c,
                            "slots_spent": spend,
                            "slots_gained": gain,
                            "explicit": True
                        })

    # 2. Automated conversion from least-used resource for any remaining deficit
    for def_c in cats:
        while raw_used[def_c] > effective_cap[def_c]:
            deficit = int(raw_used[def_c] - effective_cap[def_c])
            needed_spend = deficit * 2
            donor_candidates = []
            for donor_c in cats:
                if donor_c != def_c:
                    avail = effective_cap[donor_c] - raw_used[donor_c]
                    if avail >= 2:
                        donor_candidates.append((donor_c, avail))
            if not donor_candidates:
                break
            # Sort donor candidates descending by available capacity (least-used resource first!)
            donor_candidates.sort(key=lambda x: x[1], reverse=True)
            best_donor, best_avail = donor_candidates[0]
            max_donor_spend = (int(best_avail) // 2) * 2
            actual_spend = min(needed_spend, max_donor_spend)
            actual_gained = actual_spend // 2
            shifted_out[best_donor] += actual_spend
            shifted_in[def_c] += actual_gained
            effective_cap[best_donor] -= actual_spend
            effective_cap[def_c] += actual_gained
            shifts_list.append({
                "from": best_donor,
                "to": def_c,
                "slots_spent": actual_spend,
                "slots_gained": actual_gained,
                "explicit": False,
                "auto": True
            })

    remaining = {c: effective_cap[c] - raw_used[c] for c in cats}
    hardpoints_used = sum(m.get("hardpoints_used", 0) for m in categorized["hardpoint"])
    hp_remaining = base_hardpoints - hardpoints_used

    is_legal = all(remaining[c] >= 0 for c in cats) and (hp_remaining >= 0)
    for cl in cyberlimbs:
        if cl["used_capacity"] > cl["capacity"]:
            is_legal = False

    return {
        "drone_name": name,
        "unmodified_body": body,
        "is_anthro": is_anthro,
        "is_legal": is_legal,
        "base_slots": base_slots,
        "raw_used": raw_used,
        "effective_cap": effective_cap,
        "remaining": remaining,
        "shifted_in": shifted_in,
        "shifted_out": shifted_out,
        "shifts": shifts_list,
        "base_hardpoints": base_hardpoints,
        "hardpoints_used": hardpoints_used,
        "hardpoints_remaining": hp_remaining,
        "categorized_mods": categorized,
        "cyberlimbs": cyberlimbs
    }


def format_vehicle_mod_tables(mod_slots_data: Dict[str, Any], drone_name: Optional[str] = None) -> str:
    """
    Renders standard Markdown tables for:
      1. Modification Slots & Capacity Summary (with 2:1 shift annotations)
      2. Installed Modifications by Category (Chassis, Powertrain, Electronic, Hardpoint, Accessory)
      3. Installed Cyberlimbs & Internal Capacity (if cyberlimbs exist)
    """
    if not mod_slots_data or not isinstance(mod_slots_data, dict):
        return ""

    raw_used = mod_slots_data.get("raw_used", {})
    hp_used = mod_slots_data.get("hardpoints_used", 0)
    cyberlimbs = mod_slots_data.get("cyberlimbs", [])

    total_slots_consumed = sum(raw_used.values())
    # Omit modification slots tables if there are no slot-consuming components, hardpoints used, or cyberlimbs
    if total_slots_consumed == 0 and hp_used == 0 and not cyberlimbs:
        return ""

    base_slots = mod_slots_data.get("base_slots", {})
    effective_cap = mod_slots_data.get("effective_cap", {})
    remaining = mod_slots_data.get("remaining", {})
    shifts = mod_slots_data.get("shifts", [])
    categorized = mod_slots_data.get("categorized_mods", {})
    base_hp = mod_slots_data.get("base_hardpoints", 0)
    hp_rem = mod_slots_data.get("hardpoints_remaining", 0)

    drone_label = drone_name or mod_slots_data.get("drone_name") or "Vehicle"

    # 1. Capacity Summary Table
    rows_summary = [
        f"### {drone_label} Modification Slots & Capacity Summary",
        "",
        "| Category | Base Slots | Shifted Slots | Total Capacity | Used Slots | Remaining | Status |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |"
    ]

    cat_labels = [("chassis", "Chassis"), ("powertrain", "Powertrain"), ("electronic", "Electronic")]
    for c_key, c_label in cat_labels:
        b = base_slots.get(c_key, 0)
        u = raw_used.get(c_key, 0)
        c = effective_cap.get(c_key, b)
        r = remaining.get(c_key, 0)

        # Shift annotation
        shift_notes = []
        for s in shifts:
            if s.get("to") == c_key:
                src = str(s.get("from", "")).title()
                shift_notes.append(f"+{s.get('slots_gained', 0)} *(from {src} @ 2:1)*")
            elif s.get("from") == c_key:
                tgt = str(s.get("to", "")).title()
                shift_notes.append(f"-{s.get('slots_spent', 0)} *(to {tgt} @ 2:1)*")
        shift_str = "<br>".join(shift_notes) if shift_notes else "-"

        status_str = f"**Legal ({'Full' if r == 0 else f'Available: {r}'})**" if r >= 0 else f"**OVER BUDGET ({r})**"
        u_display = int(u) if isinstance(u, float) and u.is_integer() else u
        r_display = int(r) if isinstance(r, float) and r.is_integer() else r
        rows_summary.append(f"| **{c_label}** | {b} | {shift_str} | {c} | {u_display} | {r_display} | {status_str} |")

    # Hardpoints row
    hp_b_display = int(base_hp) if isinstance(base_hp, float) and base_hp.is_integer() else base_hp
    hp_u_display = int(hp_used) if isinstance(hp_used, float) and hp_used.is_integer() else hp_used
    hp_r_display = int(hp_rem) if isinstance(hp_rem, float) and hp_rem.is_integer() else hp_rem
    hp_status = "**Legal (3/3 Used)**" if hp_b_display == 3 and hp_u_display == 3 else ("**Legal**" if hp_r_display >= 0 else "**OVER BUDGET**")
    rows_summary.append(f"| **Hardpoints** | {hp_b_display} (Standard) | - | {hp_b_display} | {hp_u_display} | {hp_r_display} | {hp_status} |")

    # 2. Installed Modifications Table
    rows_mods = [
        "",
        "### Installed Modifications by Category",
        "",
        "| Category | Modification Name | Rating | Slots Consumed | Availability & Cost Notes | Rule Reference |",
        "| :--- | :--- | :---: | :---: | :--- | :--- |"
    ]

    all_mods_ordered = (
        categorized.get("chassis", []) +
        categorized.get("powertrain", []) +
        categorized.get("electronic", []) +
        categorized.get("hardpoint", []) +
        categorized.get("accessory", [])
    )

    for mod in all_mods_ordered:
        cat_disp = mod.get("category", "Mod").title()
        mod_name = mod.get("name", "Modification")
        rating_disp = str(mod.get("rating")) if mod.get("rating") is not None else "-"
        s_cost = mod.get("slots_cost", 0)
        hp_cost = mod.get("hardpoints_used", 0)
        if mod.get("category") == "hardpoint":
            slots_disp = f"0 ({int(hp_cost) if isinstance(hp_cost, float) and hp_cost.is_integer() else hp_cost} HP)"
        else:
            slots_disp = str(int(s_cost) if isinstance(s_cost, float) and s_cost.is_integer() else s_cost)
        notes_disp = mod.get("notes", "")
        rule_ref = mod.get("rule_ref", "DC p. 120")
        rows_mods.append(f"| **{cat_disp}** | {mod_name} | {rating_disp} | {slots_disp} | {notes_disp} | {rule_ref} |")

    # 3. Installed Cyberlimbs Table (if applicable)
    rows_limbs = []
    if cyberlimbs:
        rows_limbs = [
            "",
            "### Installed Cyberlimbs & Internal Capacity",
            "",
            "| Installed Cyberlimb | Base Capacity | Used Capacity | Remaining | Installed Devices / Enhancements | Status |",
            "| :--- | :---: | :---: | :---: | :--- | :---: |"
        ]
        for cl in cyberlimbs:
            cl_name = cl.get("name", "Cyberlimb")
            c_tot = cl.get("capacity", 8)
            c_used = cl.get("used_capacity", 0)
            c_rem = c_tot - c_used
            items_str = ", ".join(cl.get("items", [])) if cl.get("items") else "*(Empty)*"
            cl_status = "**Legal (Full)**" if c_rem == 0 else ("**Legal**" if c_rem > 0 else "**OVER BUDGET**")
            rows_limbs.append(f"| **{cl_name}** | {c_tot} | {c_used} | {c_rem} | {items_str} | {cl_status} |")

    return "\n".join(rows_summary + rows_mods + rows_limbs)



def calculate_drone_action_pools(
    char_data: Dict[str, Any],
    drone_dict: Dict[str, Any],
    mode: str = "inhabited_override"
) -> Dict[str, Any]:
    """
    Calculates the 5 standardized drone action pools:
      - Piloting / Maneuvering
      - Gunnery / Targeting Attack
      - Evasion / Defense Test
      - Perception / Clearsight Test
      - Stealth Test

    Modes:
      - 'inhabited_override': Reiko Sprite Power Override + Designer Quality (Pilot=Resonance+1, Focus=4, Taz Symbiosis=4, Diagnosis=3)
      - 'remote_ar': Pilot Origins AI Matrix ASDF attributes + Autosofts + Symbiosis
      - 'autopilot': Drone Base Pilot + Autosofts
      - 'jumped_in_vr': Rigger VR control rig operation (Piloting+INT, Gunnery+LOG)
    """
    is_home_device = any(k in drone_dict.get("name", "").lower() for k in ["man-at-arms", "man_at_arms", "butler", "home device", "primary chassis"])
    if mode == "inhabited_override" and not is_home_device:
        # Reiko only overrides her Man-at-Arms home device; secondary drones operate on Autopilot
        mode = "autopilot"

    res = int(char_data.get("attributes", {}).get("resonance", 8))
    asdf = ModifierEngine.get_living_persona_asdf(char_data)
    active_d = asdf.get("data_processing", 7)
    active_s = asdf.get("sleaze", 9)
    active_f = asdf.get("firewall", 9)

    pos_qualities = char_data.get("qualities", {}).get("positive", []) if char_data else []
    has_designer = any("designer" in str(q.get("name", q) if isinstance(q, dict) else q).lower() for q in pos_qualities)
    designer_pilot_bonus = 1 if (has_designer and is_home_device) else 0
    inhabited_pilot = res + designer_pilot_bonus

    has_pilot_origins = any(
        "pilot_origins" in str(q.get("ref", q.get("name", q)) if isinstance(q, dict) else q).lower()
        or "pilot origins" in str(q.get("name", q) if isinstance(q, dict) else q).lower()
        for q in pos_qualities
    )
    pilot_origins_bonus = 1 if (has_pilot_origins and is_home_device) else 0
    po_str = f" + Pilot Origins {pilot_origins_bonus}" if pilot_origins_bonus else ""
    thresh_note = " (-1 Threshold)" if pilot_origins_bonus else ""

    drone_profile = parse_vehicle_modifications(drone_dict, char_data=char_data)
    sensor_val = drone_profile["augmented_sensor"]
    focus_mods = ModifierEngine.get_focus_modifiers(char_data, "resonance") if is_home_device else []
    focus_bonus = sum(fm.value for fm in focus_mods)
    companion_mods = ModifierEngine.get_companion_modifiers(char_data, "cracking")
    taz_symbiosis = sum(cm.value for cm in companion_mods)
    diag_mods = ModifierEngine.get_companion_modifiers(char_data, "piloting")
    taz_diagnosis = sum(dm.value for dm in diag_mods)
    comp_label = companion_mods[0].source if companion_mods else "Companion"

    # Check if Sneak-Sneak TacApp / Tactical Soft is actually owned (or legacy companion fixture)
    raw_devs = char_data.get("matrix_devices", [])
    if isinstance(raw_devs, dict):
        raw_devs = raw_devs.get("commlinks", [])
    dev_accs = [
        str(acc).lower()
        for dev in (raw_devs if isinstance(raw_devs, list) else [])
        if isinstance(dev, dict)
        for acc in (dev.get("accessories") or [])
    ]
    prog_strs = [
        str(p.get("name", p) if isinstance(p, dict) else p).lower()
        for p in (char_data.get("programs", []) + char_data.get("software", []))
    ]
    has_sneak_soft = any("sneak-sneak" in s or "tactical soft" in s for s in dev_accs + prog_strs) or bool(
        (char_data.get("synergies") or {}).get("companions")
    )
    sneak_bonus = 2 if has_sneak_soft else 0

    # Check for declared 'other' modifiers targeting targeting autosofts (e.g. Smartlink wireless bonus)
    targeting_other_bonus = 0
    targeting_other_breakdown = []
    for mod in char_data.get("modifiers", []):
        if not isinstance(mod, dict) or not mod.get("enabled", True):
            continue
        tgt = str(mod.get("target", "")).lower().strip()
        m_type = str(mod.get("type", "")).lower().strip()
        val = int(mod.get("value", 0))
        m_name = mod.get("name", "Modifier")
        if tgt in ["autosoft:targeting", "skill:targeting", "targeting", "gunnery"] and m_type == "other":
            targeting_other_bonus += val
            targeting_other_breakdown.append(f"{m_name} {val}")

    other_gunnery_str = f" + {' + '.join(targeting_other_breakdown)}" if targeting_other_breakdown else ""

    cfs = char_data.get("complex_forms", []) if char_data else []
    has_enlighten = any("enlighten" in (cf.get("name", "") if isinstance(cf, dict) else str(cf)).lower() for cf in cfs)
    enlighten_bonus = drone_profile["enlightened_sensor"] - drone_profile["augmented_sensor"]

    if mode == "inhabited_override" and is_home_device:
        # Mode 1: Inhabited Override
        # Pilot replaced with Resonance + Designer Quality (+1). Resonance Focus (+4) adds to Resonance-linked tests.
        # Pilot Origins grants Control Rig R1 equivalent (+1 dice pool to all inhabited vehicle/drone tests, -1 threshold).
        sym_seg = f" + {comp_label} Symbiosis {taz_symbiosis}" if taz_symbiosis > 0 else ""
        diag_seg = f" + {comp_label} Diagnosis {taz_diagnosis}" if taz_diagnosis > 0 else ""
        focus_seg = f" + Focus {focus_bonus}" if focus_bonus > 0 else ""
        sneak_seg = f" + Tactical Soft Sneak-Sneak {sneak_bonus}" if sneak_bonus > 0 else ""

        piloting_pool = active_d + inhabited_pilot + focus_bonus + taz_diagnosis + pilot_origins_bonus
        piloting_breakdown = f"Maneuvering {active_d} + Pilot/RES {inhabited_pilot}{focus_seg}{diag_seg}{po_str} = {piloting_pool}d6{thresh_note}"

        gunnery_pool = active_d + sensor_val + taz_symbiosis + pilot_origins_bonus + targeting_other_bonus
        enlighten_g_note = f" ({gunnery_pool + enlighten_bonus}d6 with Enlighten Automaton sustained)" if (has_enlighten and is_home_device and enlighten_bonus > 0) else ""
        gunnery_breakdown = f"Targeting {active_d} + Sensor {sensor_val}{sym_seg}{po_str}{other_gunnery_str} = {gunnery_pool}d6{enlighten_g_note}"

        evasion_pool = active_d + inhabited_pilot + focus_bonus + taz_symbiosis + pilot_origins_bonus
        evasion_breakdown = f"Evasion {active_d} + Pilot/RES {inhabited_pilot}{focus_seg}{sym_seg}{po_str} = {evasion_pool}d6"

        perception_pool = active_d + sensor_val + taz_symbiosis + pilot_origins_bonus
        enlighten_p_note = f" ({perception_pool + enlighten_bonus}d6 with Enlighten Automaton sustained)" if (has_enlighten and is_home_device and enlighten_bonus > 0) else ""
        perception_breakdown = f"Clearsight {active_d} + Sensor {sensor_val}{sym_seg}{po_str} = {perception_pool}d6{enlighten_p_note}"

        stealth_pool = active_d + inhabited_pilot + focus_bonus + taz_symbiosis + sneak_bonus + pilot_origins_bonus
        stealth_breakdown = f"Stealth {active_d} + Pilot/RES {inhabited_pilot}{focus_seg}{sym_seg}{sneak_seg}{po_str} = {stealth_pool}d6"

    elif mode == "remote_ar":
        # Mode 2: Remote AR Control (AI Physical attributes mapped to ASDF)
        sym_seg = f" + {comp_label} Symbiosis {taz_symbiosis}" if taz_symbiosis > 0 else ""
        diag_seg = f" + {comp_label} Diagnosis {taz_diagnosis}" if taz_diagnosis > 0 else ""
        sneak_seg = f" + Tactical Soft {sneak_bonus}" if sneak_bonus > 0 else ""

        piloting_pool = active_d + active_s + taz_diagnosis
        piloting_breakdown = f"Maneuvering {active_d} + Sleaze/REA {active_s}{diag_seg} = {piloting_pool}d6"

        gunnery_pool = active_d + sensor_val + taz_symbiosis + targeting_other_bonus
        enlighten_g_note = f" ({gunnery_pool + enlighten_bonus}d6 with Enlighten Automaton sustained)" if (has_enlighten and is_home_device and enlighten_bonus > 0) else ""
        gunnery_breakdown = f"Targeting {active_d} + Sensor {sensor_val}{sym_seg}{other_gunnery_str} = {gunnery_pool}d6{enlighten_g_note}"

        evasion_pool = active_d + active_s + taz_symbiosis
        evasion_breakdown = f"Evasion {active_d} + Sleaze/REA {active_s}{sym_seg} = {evasion_pool}d6"

        perception_pool = active_d + sensor_val + taz_symbiosis
        enlighten_p_note = f" ({perception_pool + enlighten_bonus}d6 with Enlighten Automaton sustained)" if (has_enlighten and is_home_device and enlighten_bonus > 0) else ""
        perception_breakdown = f"Clearsight {active_d} + Sensor {sensor_val}{sym_seg} = {perception_pool}d6{enlighten_p_note}"

        stealth_pool = active_d + active_d + taz_symbiosis + sneak_bonus
        stealth_breakdown = f"Stealth {active_d} + Data Proc/AGI {active_d}{sym_seg}{sneak_seg} = {stealth_pool}d6"

    elif mode == "sprite_override":
        # Mode: Sprite Override (Level 7 Companion / Registered Sprite)
        sprite_rating = 7
        piloting_pool = active_d + sprite_rating + taz_diagnosis
        piloting_breakdown = f"Maneuvering {active_d} + Sprite Pilot {sprite_rating} + Taz Diagnosis {taz_diagnosis} = {piloting_pool}d6"
        gunnery_pool = active_d + sensor_val + taz_symbiosis + targeting_other_bonus
        gunnery_breakdown = f"Targeting {active_d} + Sensor {sensor_val} + Taz Symbiosis {taz_symbiosis}{other_gunnery_str} = {gunnery_pool}d6"
        evasion_pool = active_d + sprite_rating + taz_symbiosis
        evasion_breakdown = f"Evasion {active_d} + Sprite Pilot {sprite_rating} + Taz Symbiosis {taz_symbiosis} = {evasion_pool}d6"
        perception_pool = active_d + sensor_val + taz_symbiosis
        perception_breakdown = f"Clearsight {active_d} + Sensor {sensor_val} + Taz Symbiosis {taz_symbiosis} = {perception_pool}d6"
        stealth_pool = active_d + sprite_rating + taz_symbiosis
        stealth_breakdown = f"Stealth {active_d} + Sprite Pilot {sprite_rating} + Taz Symbiosis {taz_symbiosis} = {stealth_pool}d6"

    else:
        # Mode 3: Autopilot
        base_plt = drone_profile["base_pilot"]
        piloting_pool = active_d + base_plt
        piloting_breakdown = f"Maneuvering {active_d} + Pilot {base_plt} = {piloting_pool}d6"
        autopilot_other = targeting_other_bonus if is_home_device else 0
        other_auto_str = f" + {' + '.join(targeting_other_breakdown)}" if (is_home_device and targeting_other_breakdown) else ""
        gunnery_pool = active_d + sensor_val + autopilot_other
        gunnery_breakdown = f"Targeting {active_d} + Sensor {sensor_val}{other_auto_str} = {gunnery_pool}d6"
        evasion_pool = active_d + base_plt
        evasion_breakdown = f"Evasion {active_d} + Pilot {base_plt} = {evasion_pool}d6"
        perception_pool = active_d + sensor_val
        perception_breakdown = f"Clearsight {active_d} + Sensor {sensor_val} = {perception_pool}d6"
        stealth_pool = active_d + base_plt
        stealth_breakdown = f"Stealth {active_d} + Pilot {base_plt} = {stealth_pool}d6"

    return {
        "drone_name": drone_dict.get("name", "Drone"),
        "mode": mode,
        "piloting": {"pool": piloting_pool, "breakdown": piloting_breakdown},
        "gunnery": {"pool": gunnery_pool, "breakdown": gunnery_breakdown},
        "evasion": {"pool": evasion_pool, "breakdown": evasion_breakdown},
        "perception": {"pool": perception_pool, "breakdown": perception_breakdown},
        "stealth": {"pool": stealth_pool, "breakdown": stealth_breakdown}
    }
