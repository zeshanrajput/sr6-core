"""
Virtual Character & Split-Sheet Builder for Roll20 Exports.

Discovers `*_character_build.qmd` virtual character definitions in a portfolio's
`core/` directory and splits a shared dossier into two self-contained Roll20 PC
dossiers (e.g., Étaín + Aisling) without hardcoded character IDs.
"""

import copy
import glob
import os
import re
from typing import Any, Dict, List, Tuple
import yaml

from sr6core.publishing.autosoft_router import (
    classify_and_route_autosofts,
    is_autosoft_or_routed_soft,
)


def discover_virtual_builds(char_repo_path: str) -> List[Dict[str, Any]]:
    """Scan `<char_repo_path>/core/*_character_build.qmd` for `virtual_character: true`."""
    if not char_repo_path or not os.path.isdir(char_repo_path):
        return []
    core_dir = os.path.join(char_repo_path, "core")
    if not os.path.isdir(core_dir):
        return []

    configs: List[Dict[str, Any]] = []
    for path in sorted(glob.glob(os.path.join(core_dir, "*_character_build.qmd"))):
        try:
            with open(path, "r", encoding="utf-8") as f:
                text = f.read()
        except Exception:
            continue
        if not text.startswith("---"):
            continue
        end_idx = text.find("---", 3)
        if end_idx == -1:
            continue
        try:
            fm = yaml.safe_load(text[3:end_idx])
        except Exception:
            continue
        if isinstance(fm, dict) and fm.get("virtual_character") is True:
            fm["_source_path"] = path
            configs.append(fm)
    return configs


def _filter_programs(programs: List[Any], exclude_names: List[str]) -> List[Any]:
    excl_low = {e.strip().lower() for e in exclude_names if e}
    out = []
    for p in programs or []:
        pname = p.get("name", "") if isinstance(p, dict) else str(p)
        if pname.strip().lower() in excl_low:
            continue
        out.append(p)
    return out


def _split_shared_gear(
    gear_list: List[Any],
    split_names: List[str],
    *,
    is_virtual: bool,
    carries_rcc: bool,
) -> Tuple[List[Dict[str, Any]], int]:
    """
    Partition shared gear between primary and virtual sheets:
    - Routed autosofts/datasofts/linguasofts are stripped from Gear.
    - `Parashield DART Pistol` is extracted to Weapons (1 per sheet).
    - `Software Tags` stays with whichever sheet carries the RCC.
    - `split_names` items are divided evenly (e.g. 20 Narcoject -> 10 each, 4 Blight -> 2 each).
    """
    split_low = [s.lower() for s in split_names]
    out_gear: List[Dict[str, Any]] = []
    dart_pistol_qty = 0

    for item in gear_list or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        low = name.lower()
        cat = str(item.get("category") or "")

        if is_autosoft_or_routed_soft(name, cat):
            continue
        if "software tags" in low:
            if carries_rcc:
                # Carried on RCC accessories; do not duplicate in loose Gear
                continue
            continue

        if "parashield dart pistol" in low:
            dart_pistol_qty = 1
            continue

        if (
            "très chic" in low
            or "tres chic" in low
            or "caliban" in low
            or "stun grenade" in low
            or "fichetti" in low
            or "instrument of death" in low
            or "zapper coating" in low
            or "smart materials" in low
            or "personalized grip" in low
        ):
            # Routed to Armor, Weapons, or Matrix Devices tab
            continue

        is_split = any(sk in low for sk in split_low)
        if is_split:
            qty = int(item.get("qty") or item.get("count") or 1)
            half_qty = max(1, qty // 2)
            clone = copy.deepcopy(item)
            clone["qty"] = half_qty
            out_gear.append(clone)
        elif not is_virtual:
            out_gear.append(copy.deepcopy(item))

    return out_gear, dart_pistol_qty


def _build_dart_pistol_weapon(
    targeting_rating: int,
    sensor_rating: int,
    *,
    pilot_origins_bonus: int,
    enlightened_sensor: int,
    label_owner: str,
    ammo_label: str = "Narcoject",
    mount_label: str = "Forearm Right-Arm Standard Weapon Mount (under sleeve)",
) -> Dict[str, Any]:
    pool = targeting_rating + sensor_rating + pilot_origins_bonus + 1  # +1 Internal Smartgun
    enl_pool = targeting_rating + enlightened_sensor + pilot_origins_bonus + 1
    po_txt = f" + Pilot Origins (+{pilot_origins_bonus})" if pilot_origins_bonus else ""
    toxin_txt = (
        "Street-Cooked Narcoject (Power 15S)."
        if "narcoject" in ammo_label.lower()
        else "Street-Cooked Blight (Power 9S vs Drain Resistance)."
    )
    return {
        "name": f"Parashield DART Pistol ({ammo_label})",
        "skill": "firearms",
        "pool": pool,
        "primary": "narcoject" in ammo_label.lower(),
        "damage": "1P*",
        "attackRating": "13/14/12/-/-",
        "modes": "SA",
        "ammunition": "100-dart / 250-dart box mag",
        "page": "CRB pp.258, 261 / Double Clutch p.142",
        "wifi": ["Internal Smartgun (+1d6)"],
        "accessories": [
            "Internal Smartgun",
            mount_label,
            f"Targeting [Parashield DART Pistol] (R{targeting_rating})",
        ],
        "description": (
            f"Mounted in {label_owner}'s {mount_label}. "
            f"Override Targeting Pool: {pool}d6 ({enl_pool}d6 w/ Enlighten Automaton Sensor {enlightened_sensor}) = "
            f"Targeting (R{targeting_rating}) + Sensor ({sensor_rating}){po_txt} + Smartgun (+1). "
            f"Loaded w/ {toxin_txt}"
        ),
    }


def _build_ranged_arsenal(
    parent_gear: List[Any],
    *,
    has_dart: bool,
    targeting_r: int,
    eff_sen: int,
    pilot_origins_bonus: int,
    enl_sen: int,
    owner_name: str,
) -> List[Dict[str, Any]]:
    ranged: List[Dict[str, Any]] = []
    if has_dart:
        ranged.append(
            _build_dart_pistol_weapon(
                targeting_r,
                eff_sen,
                pilot_origins_bonus=pilot_origins_bonus,
                enlightened_sensor=enl_sen,
                label_owner=owner_name,
                ammo_label="Narcoject",
                mount_label="Forearm Right-Arm Standard Weapon Mount (under sleeve)",
            )
        )
        ranged.append(
            _build_dart_pistol_weapon(
                targeting_r,
                eff_sen,
                pilot_origins_bonus=pilot_origins_bonus,
                enlightened_sensor=enl_sen,
                label_owner=owner_name,
                ammo_label="Blight",
                mount_label="Forearm Left-Arm Small Weapon Mount (under sleeve)",
            )
        )
    if any(isinstance(g, dict) and "fichetti" in str(g.get("name", "")).lower() for g in (parent_gear or [])):
        fichetti_pool = max(1, eff_sen - 1 + pilot_origins_bonus + 1)
        fichetti_enl_pool = max(1, enl_sen - 1 + pilot_origins_bonus + 1)
        ranged.append(
            {
                "name": "Fichetti Security 600",
                "skill": "firearms",
                "pool": fichetti_pool,
                "primary": False,
                "damage": "2P",
                "attackRating": "12/11/8/-/-",
                "modes": "SA",
                "ammunition": "30(c) Capsule Rounds (DMSO Blight)",
                "page": "CRB p.253 / SRM 2081-20",
                "wifi": ["Smartgun (+1d6)"],
                "accessories": ["Smartgun System", "30x Capsule Rounds (DMSO Blight)"],
                "description": (
                    f"Carried by {owner_name} (SRM 2081-20 HTR salvage). "
                    f"Defaulting Firearms (-1) + Sensor ({eff_sen}; {enl_sen} Enlightened) + Smartgun (+1)"
                    f"{f' + Pilot Origins (+{pilot_origins_bonus})' if pilot_origins_bonus else ''} = "
                    f"{fichetti_pool}d6 ({fichetti_enl_pool}d6 Enlightened). Loaded w/ 30x DMSO Blight capsule rounds."
                ),
            }
        )
    return ranged


def _build_grenade_arsenal(
    parent_gear: List[Any],
    *,
    pilot_origins_bonus: int,
    owner_name: str,
) -> List[Dict[str, Any]]:
    grenades: List[Dict[str, Any]] = []
    if any(isinstance(g, dict) and "stun grenade" in str(g.get("name", "")).lower() for g in (parent_gear or [])):
        # Stock Man-at-Arms anthroform cyberlimbs start at Agility 2 (CRB p.289 / DC p.131); -1 unskilled Athletics + Pilot Origins
        throw_pool = max(1, 2 - 1 + pilot_origins_bonus)
        grenades.append(
            {
                "name": "Stun Grenade (x2)",
                "type": "@{athletics}+@{agility}",
                "pool": throw_pool,
                "ground_zero": "10S",
                "close": "8S",
                "near": "6S",
                "blast": "15m",
                "page": "CRB p.262",
                "description": (
                    f"2x Stun Grenades carried by {owner_name} (DV 10S / 8S / 6S, Blast 15m). "
                    f"Thrown w/ Anthroform Cyberlimb Agility (2) - 1 (unskilled Athletics)"
                    f"{f' + Pilot Origins (+{pilot_origins_bonus})' if pilot_origins_bonus else ''} = {throw_pool}d6."
                ),
            }
        )
    return grenades


def _build_melee_weapons(
    owner_name: str,
    pilot_rating: int,
    sensor_rating: int,
    pilot_origins_bonus: int,
    enlightened_sensor: int,
    instrument_weapon_name: str = "",
    has_ram_plate: bool = False,
    has_personalized_grip: bool = False,
    has_zapper_coating: bool = False,
    has_smart_materials: bool = False,
) -> List[Dict[str, Any]]:
    ram_pool = 9 + pilot_rating + pilot_origins_bonus
    ram_plate_ar = 10 if has_ram_plate else 0
    ram_ar = pilot_rating + sensor_rating + ram_plate_ar
    ram_ar_enl = pilot_rating + enlightened_sensor + ram_plate_ar
    cc_pool = 9 + sensor_rating + pilot_origins_bonus
    cc_enl_pool = 9 + enlightened_sensor + pilot_origins_bonus
    po_txt = f" + Pilot Origins (+{pilot_origins_bonus}, -1 Thresh)" if pilot_origins_bonus else ""
    po_cc_txt = f" + Pilot Origins (+{pilot_origins_bonus})" if pilot_origins_bonus else ""
    ram_plate_desc = " Ram Plate (+10 AR, halves blowback DV: BOD/8 vehicles, BOD/16 non-vehicles)." if has_ram_plate else ""
    ram_accs = ["Ram Plate (Standard Hardpoint)"] if has_ram_plate else []
    iod_base_ar = 8 + (2 if has_personalized_grip else 0)
    iod_ar = iod_base_ar + (2 if has_smart_materials else 0)
    iod_dmg = "6S(e)" if has_zapper_coating else "5S(e)"
    iod_accs = ["Internal Synth Link", "Concealed Stun Baton (-4 Concealability)"]
    if has_personalized_grip:
        iod_accs.append("Personalized Grip (+2 AR)")
    if has_zapper_coating:
        iod_accs.append("Zapper Coating (+1 DV electrical, 3 charges)")
    if has_smart_materials:
        iod_accs.append("Smart Materials (+2 AR Minor Action, +1 Edge wireless)")
    iod_wifi = ["Stun Baton: wireless recharge (1 charge/10s)"]
    if has_zapper_coating:
        iod_wifi.append("Zapper Coating: wireless induction recharge (1 charge/15 min)")
    if has_smart_materials:
        iod_wifi.append("Smart Materials: +1 Edge on melee attacks when wireless active")
    iod_page = "CRB p.249 / NF p.156"
    if has_zapper_coating or has_smart_materials or has_personalized_grip:
        iod_page += " / FS pp.63,66"
    dv_desc = "5S(e) base / 6S(e) w/ Zapper Coating (3 charges)" if has_zapper_coating else "5S(e)"
    ar_desc_parts = ["Base 6 - 1 IoD + 3 Man-at-Arms STR"]
    if has_personalized_grip:
        ar_desc_parts.append("+ 2 Personalized Grip")
    if has_smart_materials:
        ar_desc_parts.append("+ 2 Smart Materials (Minor Action, +1 Edge wireless)")
    ar_desc = f"AR {iod_base_ar}" + (f" ({iod_ar} w/ Smart Materials)" if has_smart_materials else "") + " = " + " ".join(ar_desc_parts)
    weapons = [
        {
            "name": "Unarmed",
            "category": "close_combat",
            "skill": "close_combat",
            "pool": cc_pool,
            "primary": not bool(instrument_weapon_name),
            "damage": "2S",
            "attackRating": "5/-/-/-/-",
            "precomputed_ar": True,
            "page": "CRB p.109 / DC p.144",
            "wifi": [],
            "accessories": [],
            "description": (
                f"{owner_name}'s Man-at-Arms anthroform cyberlimbs (STR 3) unarmed strike. "
                f"Close Combat (R9) + Sensor ({sensor_rating}; {enlightened_sensor} Enlightened){po_cc_txt} = "
                f"{cc_pool}d6 ({cc_enl_pool}d6 Enlightened)."
            ),
        },
        {
            "name": "Drone Ramming (Man-at-Arms)",
            "category": "close_combat",
            "skill": "close_combat",
            "pool": ram_pool,
            "primary": False,
            "damage": "5P*",
            "attackRating": f"{ram_ar}/-/-/-/-",
            "precomputed_ar": True,
            "page": "CRB p.201 / DC p.144" if has_ram_plate else "CRB p.201",
            "wifi": [],
            "accessories": ram_accs,
            "description": (
                f"CRB p.201. {owner_name} Man-at-Arms Ramming Pool: {ram_pool}d6 "
                f"(Maneuvering R9 + Override Pilot {pilot_rating}{po_txt}). "
                f"Ramming AR {ram_ar} ({ram_ar_enl} w/ Enlighten Automaton Sensor {enlightened_sensor}), "
                f"Base DV 5P (Body 10 / 2, +1 per Speed Interval).{ram_plate_desc}"
            ),
        },
    ]
    if instrument_weapon_name:
        weapons.append(
            {
                "name": instrument_weapon_name,
                "category": "close_combat",
                "skill": "close_combat",
                "pool": cc_pool,
                "primary": True,
                "damage": iod_dmg,
                "attackRating": f"{iod_ar}/-/-/-/-",
                "precomputed_ar": True,
                "page": iod_page,
                "wifi": iod_wifi,
                "accessories": iod_accs,
                "description": (
                    f"Instrument of Death — Stun Baton (No Future p.156, CRB p.249). Professional instrument w/ Internal "
                    f"Synth Link and concealed HTR-salvaged Stun Baton (-4 Concealability, {dv_desc}, 10 charges, wireless recharge). "
                    f"Close Combat (R9) + Sensor ({sensor_rating}; {enlightened_sensor} Enlightened){po_cc_txt} = "
                    f"{cc_pool}d6 ({cc_enl_pool}d6 Enlightened). {ar_desc}."
                ),
            }
        )
    return weapons


def build_split_character_dossiers(
    parent_data: Dict[str, Any],
    virtual_cfg: Dict[str, Any],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Split a joint AI+Sprite dossier into `(primary_char_data, virtual_char_data)`."""
    split_rules = virtual_cfg.get("split_rules") or {}
    sprite_cfg = virtual_cfg.get("sprite") or {}
    v_ident = virtual_cfg.get("identity") or {}

    primary_id = str(virtual_cfg.get("primary_sheet_id") or "etain").lower()
    primary_name = str(virtual_cfg.get("primary_sheet_name") or "Étaín")
    virtual_id = str(v_ident.get("id") or "aisling").lower()
    virtual_name = str(v_ident.get("name") or "Aisling")

    exclude_progs = list(split_rules.get("roll20_exclude_programs") or ["Overclock"])
    split_gear_names = list(split_rules.get("split_gear_items") or [])
    primary_drone_match = str(split_rules.get("primary_drone_match") or primary_name).lower()
    virtual_drone_match = str(split_rules.get("drone_match") or virtual_name).lower()
    virtual_carries_rcc = bool(split_rules.get("carries_rcc", True))

    # Classify all network autosofts once from parent_data
    routed = classify_and_route_autosofts(
        parent_data.get("gear") or [],
        parent_data.get("autosofts") or [],
        parent_data.get("knowledge_skills") or [],
    )
    targeting_r = routed.weapon_targeting.get("parashield dart pistol", routed.weapon_targeting.get("default", 9))

    # ── 1. Primary Sheet (Étaín) ──────────────────────────────────────────────
    primary = copy.deepcopy(parent_data)
    p_ident = primary.setdefault("identity", {})
    p_ident["id"] = primary_id
    p_ident["name"] = primary_name
    p_ident["handle"] = primary_name
    p_ident["real_name"] = f"Takahashi {primary_name}"

    primary["programs"] = _filter_programs(primary.get("programs") or [], exclude_progs)
    primary["commlink_apps"] = [{"name": "Personal Assistant (R6)"}]
    primary["drones"] = [
        d for d in (primary.get("drones") or [])
        if isinstance(d, dict) and primary_drone_match in str(d.get("name") or "").lower()
    ]
    for pd in primary["drones"]:
        pd["name"] = "Shiawase Man-At-Arms"
    def _normalize_caliban(md: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "name": "Fairlight Caliban",
            "device_type": "Commlink",
            "rating": 6,
            "device_rating": 6,
            "data_processing": 2,
            "firewall": 4,
            "concurrent_programs": 3,
            "qty": 1,
            "accessories": [
                "Securelink (R3)",
                "Armorlink (R6)",
                "Sim Module (Hot-Sim)",
                "AshE-Branded Trodes",
            ],
            "programs": [
                "Personal Assistant (R6)",
                "P-ICE Spines",
                "MeFeed",
            ],
        }

    caliban_devs = [
        _normalize_caliban(md)
        for md in (parent_data.get("matrix_devices") or [])
        if isinstance(md, dict) and "caliban" in str(md.get("name") or "").lower()
    ]
    if not caliban_devs and any(
        isinstance(g, dict) and "caliban" in str(g.get("name") or "").lower()
        for g in (parent_data.get("gear") or [])
    ):
        caliban_devs = [_normalize_caliban({})]
    if virtual_carries_rcc:
        primary["matrix_devices"] = [
            _normalize_caliban(md) if "caliban" in str(md.get("name") or "").lower() else md
            for md in (primary.get("matrix_devices") or [])
            if isinstance(md, dict) and str(md.get("device_type") or "").upper() != "RCC" and "rcc" not in str(md.get("name") or "").lower()
        ]
        if caliban_devs and not any("caliban" in str(md.get("name") or "").lower() for md in primary["matrix_devices"]):
            primary["matrix_devices"].extend(copy.deepcopy(caliban_devs))
    elif caliban_devs:
        primary["matrix_devices"] = [
            _normalize_caliban(md) if "caliban" in str(md.get("name") or "").lower() else md
            for md in (primary.get("matrix_devices") or [])
            if isinstance(md, dict)
        ]
        if not any("caliban" in str(md.get("name") or "").lower() for md in primary["matrix_devices"]):
            primary["matrix_devices"].extend(copy.deepcopy(caliban_devs))
    p_gear, p_dart = _split_shared_gear(
        parent_data.get("gear") or [],
        split_gear_names,
        is_virtual=False,
        carries_rcc=not virtual_carries_rcc,
    )
    primary["gear"] = p_gear
    p_res = int((primary.get("attributes") or {}).get("resonance") or 6)
    p_focus = 4 if any("resonance focus" in str(m.get("name", "")).lower() for m in (primary.get("modifiers") or [])) else 0
    p_hw_sen = 2
    if primary["drones"]:
        d0 = primary["drones"][0]
        p_hw_sen = int(d0.get("hardware_sensor") or d0.get("sensor") or 2)
        for mod in d0.get("modifications") or []:
            m_sen = re.search(r"enhanced sensors\s*\((?:rating|r)?\s*(\d+)\)", str(mod), re.IGNORECASE)
            if m_sen:
                p_hw_sen = max(p_hw_sen, int(m_sen.group(1)))
    for g in parent_data.get("gear") or []:
        if isinstance(g, dict):
            m_sen = re.search(r"enhanced sensors\s*\((?:rating|r)?\s*(\d+)\)", str(g.get("name", "")), re.IGNORECASE)
            if m_sen:
                p_hw_sen = max(p_hw_sen, int(m_sen.group(1)))
    p_eff_sen = p_hw_sen + 1
    p_enl_sen = (p_hw_sen * 2) + 1
    has_iod = any("instrument of death" in str(g.get("name", "")).lower() for g in (parent_data.get("gear") or []) if isinstance(g, dict))
    has_ram_plate = any(
        "ram plate" in str(g.get("name", "")).lower()
        for g in (parent_data.get("gear") or [])
        if isinstance(g, dict)
    ) or any(
        "ram plate" in str(m).lower()
        for d in (parent_data.get("drones") or [])
        if isinstance(d, dict)
        for m in (d.get("modifications") or [])
    )
    has_personalized_grip = any(
        "personalized grip" in str(g.get("name", "")).lower()
        for g in (parent_data.get("gear") or [])
        if isinstance(g, dict)
    )
    has_zapper_coating = any(
        "zapper coating" in str(g.get("name", "")).lower()
        for g in (parent_data.get("gear") or [])
        if isinstance(g, dict)
    )
    has_smart_materials = any(
        "smart materials" in str(g.get("name", "")).lower()
        for g in (parent_data.get("gear") or [])
        if isinstance(g, dict)
    )
    p_melee = _build_melee_weapons(
        primary_name,
        p_res + p_focus,
        p_eff_sen,
        # Pilot Origins' Control Rig bonus only applies when jumped in, not when using Override.
        0,
        p_enl_sen,
        instrument_weapon_name="Retro Keytar" if has_iod else "",
        has_ram_plate=has_ram_plate,
        has_personalized_grip=has_personalized_grip,
        has_zapper_coating=has_zapper_coating,
        has_smart_materials=has_smart_materials,
    )
    primary["weapons"] = {
        "ranged": _build_ranged_arsenal(
            parent_data.get("gear") or [],
            has_dart=bool(p_dart),
            targeting_r=targeting_r,
            eff_sen=p_eff_sen,
            pilot_origins_bonus=0,
            enl_sen=p_enl_sen,
            owner_name=primary_name,
        ),
        "close_combat": p_melee,
        "grenades": _build_grenade_arsenal(
            parent_data.get("gear") or [],
            pilot_origins_bonus=0,
            owner_name=primary_name,
        ),
    }
    _tres_chic_armor = {
        "name": "Très Chic (Rating 2)",
        "rating": 0,
        "social_rating": 4,
        "primary": False,
        "isIgnored": False,
        "source": "Smooth Operations / SRMG v2.4",
        "page": "115-116",
        "description": "High-fashion clothing (Rating 2) + matching Très Chic Accessories (+2) = +4 effective Social Rating (0 Armor Rating).",
        "accessories": ["Très Chic Accessories"],
    }
    if not primary.get("armors"):
        primary["armors"] = [
            {
                "name": "Man-At-Arms Base Armor",
                "rating": 8,
                "primary": True,
                "source": "Double Clutch",
                "page": "140",
            },
            copy.deepcopy(_tres_chic_armor),
        ]

    primary["_use_indexed_autosofts"] = True
    primary["_routed_autosofts"] = routed
    primary["_roll20_disable_overclock"] = "overclock" in {e.lower() for e in exclude_progs}
    primary["_split_role"] = "primary"

    # ── 2. Virtual Sheet (Aisling / Ally or Modular Sprite) ─────────────────────
    SPRITE_TYPE_TEMPLATES = {
        "modular": {
            "asdf": lambda l: (l + 1, l + 2, l + 1, l + 2),
            "res": lambda l: l,
            "skills": [
                {"name": "Electronics", "id": "electronics", "attribute": "Resonance"},
                {"name": "Cracking", "id": "cracking", "attribute": "Resonance"},
                {"name": "Engineering", "id": "engineering", "attribute": "Logic"},
            ],
        },
        "music": {
            "asdf": lambda l: (l, l, l + 4, l),
            "res": lambda l: l + 1,
            "skills": [
                {"name": "Electronics", "id": "electronics", "attribute": "Resonance"},
                {
                    "name": "Con",
                    "id": "con",
                    "attribute": "Charisma",
                    "specialization": "Performance",
                },
            ],
        },
    }
    sprite_type = str(sprite_cfg.get("type") or "Modular").strip()
    is_ally = bool(sprite_cfg.get("is_ally", False))
    echoes = [str(e) for e in (sprite_cfg.get("echoes") or []) if e]
    level = int(sprite_cfg.get("level") or 6)
    tmpl = SPRITE_TYPE_TEMPLATES.get(sprite_type.lower(), SPRITE_TYPE_TEMPLATES["modular"])
    atk, slz, dp, fw = tmpl["asdf"](level)
    res = tmpl["res"](level)

    v_drones = [
        copy.deepcopy(d) for d in (parent_data.get("drones") or [])
        if isinstance(d, dict) and virtual_drone_match in str(d.get("name") or "").lower()
    ]
    for vd in v_drones:
        vd["pilot"] = level
        vd["name"] = "Shiawase Man-At-Arms"

    v_gear, v_dart = _split_shared_gear(
        parent_data.get("gear") or [],
        split_gear_names,
        is_virtual=True,
        carries_rcc=virtual_carries_rcc,
    )

    shared_pos_names = [s.lower() for s in (split_rules.get("shared_positive_qualities") or [])]
    p_quals = parent_data.get("qualities") or {}
    v_pos_quals = [
        (
            {
                "name": f"{sprite_type} Ally Sprite (Level {level})",
                "notes": "Hack & Slash pp.73, 77-78 / SRMG v2.4 pp.64-65. Permanently bonded Ally Sprite; all powers are active simultaneously.",
            }
            if is_ally
            else {
                "name": f"{sprite_type} Sprite (Level {level})",
                "notes": "Hack & Slash p.73. Possesses 1 active sprite power at a time (Override default); swap power via 1 Task + Major Action.",
            }
        ),
        {
            "name": "Override Pilot",
            "notes": f"CRB p.194. Uses Level ({level}) as inhabited Man-at-Arms Pilot rating.",
        },
    ]
    for pq in p_quals.get("positive") or []:
        if isinstance(pq, dict):
            pq_name = str(pq.get("name") or "")
            if any(spn in pq_name.lower() for spn in shared_pos_names):
                if not any(existing.get("name", "").lower() == pq_name.lower() for existing in v_pos_quals):
                    v_pos_quals.append(copy.deepcopy(pq))
    v_neg_quals = (
        copy.deepcopy(p_quals.get("negative") or [])
        if split_rules.get("share_all_negative_qualities", False)
        else []
    )
    # Pilot Origins' Control Rig bonus only applies when jumped in, not when using Override.
    v_po_b = 0

    v_hw_sen = 2
    if v_drones:
        vd0 = v_drones[0]
        v_hw_sen = int(vd0.get("hardware_sensor") or vd0.get("sensor") or 2)
        for mod in vd0.get("modifications") or []:
            m_sen = re.search(r"enhanced sensors\s*\((?:rating|r)?\s*(\d+)\)", str(mod), re.IGNORECASE)
            if m_sen:
                v_hw_sen = max(v_hw_sen, int(m_sen.group(1)))
    for g in parent_data.get("gear") or []:
        if isinstance(g, dict):
            m_sen = re.search(r"enhanced sensors\s*\((?:rating|r)?\s*(\d+)\)", str(g.get("name", "")), re.IGNORECASE)
            if m_sen:
                v_hw_sen = max(v_hw_sen, int(m_sen.group(1)))
    v_eff_sen = v_hw_sen + (1 if any("sensor upgrade" in str(q.get("name", "")).lower() for q in v_pos_quals) else 0)
    v_enl_sen = (v_hw_sen * 2) + (1 if any("sensor upgrade" in str(q.get("name", "")).lower() for q in v_pos_quals) else 0)
    v_ranged = _build_ranged_arsenal(
        parent_data.get("gear") or [],
        has_dart=bool(v_dart),
        targeting_r=targeting_r,
        eff_sen=v_eff_sen,
        pilot_origins_bonus=v_po_b,
        enl_sen=v_enl_sen,
        owner_name=virtual_name,
    )
    v_melee = _build_melee_weapons(
        virtual_name,
        level,
        v_eff_sen,
        v_po_b,
        v_enl_sen,
        instrument_weapon_name="Electric Stratocaster" if has_iod else "",
        has_ram_plate=has_ram_plate,
        has_personalized_grip=has_personalized_grip,
        has_zapper_coating=has_zapper_coating,
        has_smart_materials=has_smart_materials,
    )

    rcc_devices = list(caliban_devs)
    if virtual_carries_rcc:
        for md in parent_data.get("matrix_devices") or []:
            if isinstance(md, dict) and (str(md.get("device_type") or "").upper() == "RCC" or "rcc" in str(md.get("name") or "").lower()):
                rcc_copy = copy.deepcopy(md)
                accs = list(rcc_copy.get("accessories") or [])
                if split_rules.get("rcc_carries_software_tags", True):
                    accs.append("Software Tags (×10)")
                rcc_copy["accessories"] = accs
                rcc_devices.append(rcc_copy)

    stubbed_powers = list(sprite_cfg.get("stubbed_powers") or ["Override", "Phantom", "Harmonize", "Death Mark", "Diagnostics"])
    active_power = str(sprite_cfg.get("active_power") or "Override")

    v_skills = []
    for sk in tmpl["skills"]:
        entry = {
            "name": sk["name"],
            "id": sk["id"],
            "rating": level,
            "attribute": sk["attribute"],
        }
        if sk.get("specialization"):
            entry["specialization"] = sk["specialization"]
        v_skills.append(entry)

    existing_skill_ids = {s["id"] for s in v_skills}
    for esk in sprite_cfg.get("extra_skills") or []:
        if isinstance(esk, str):
            ename = esk.strip()
            eid = ename.lower().replace(" ", "_")
            eattr = "Logic" if eid == "engineering" else ("Charisma" if eid in ("con", "influence") else "Resonance")
            espec = None
        elif isinstance(esk, dict):
            ename = str(esk.get("name") or "").strip()
            eid = str(esk.get("id") or ename.lower().replace(" ", "_")).strip()
            eattr = str(esk.get("attribute") or "Resonance").strip()
            espec = esk.get("specialization")
        else:
            continue
        if not eid or eid in existing_skill_ids:
            continue
        entry = {
            "name": ename,
            "id": eid,
            "rating": level,
            "attribute": eattr,
        }
        if espec:
            entry["specialization"] = espec
        v_skills.append(entry)
        existing_skill_ids.add(eid)

    v_echoes = [{"name": e, "ref": e.lower().replace(" ", "_"), "notes": ""} for e in echoes]

    virtual: Dict[str, Any] = {
        "identity": {
            "id": virtual_id,
            "name": virtual_name,
            "handle": virtual_name,
            "real_name": str(v_ident.get("real_name") or f"Takahashi {virtual_name}"),
            "metatype": str(v_ident.get("metatype") or f"{sprite_type} {'Ally ' if is_ally else ''}Sprite (Level {level} — AI Sheet Adaptation)"),
            "stream": f"{sprite_type} {'Ally ' if is_ally else ''}Sprite",
            "gender": str(v_ident.get("gender") or "FEMALE"),
            "age": str(v_ident.get("age") or "~ 1"),
            "system": "shadowrun6e",
            "karma": 0,
            "lifetime_karma": 0,
            "nuyen": 0,
            "lifetime_nuyen": 0,
            "heat": p_ident.get("heat", 0),
        },
        "attributes": {
            "body": fw,
            "agility": dp,
            "reaction": slz,
            "strength": atk,
            "willpower": level,
            "logic": level,
            "intuition": level,
            "charisma": level,
            "edge": 0,
            "magic": 0,
            "resonance": res,
            "essence": 6.0,
        },
        "qualities": {
            "positive": v_pos_quals,
            "negative": v_neg_quals,
        },
        "skills": v_skills,
        "echoes": v_echoes,
        "meta_echoes": v_echoes,
        "knowledge_skills": copy.deepcopy(parent_data.get("knowledge_skills") or []),
        "contacts": copy.deepcopy(parent_data.get("contacts") or {}),
        "drones": v_drones,
        "vehicles": [],
        "weapons": {
            "ranged": v_ranged,
            "close_combat": v_melee,
            "grenades": _build_grenade_arsenal(
                parent_data.get("gear") or [],
                pilot_origins_bonus=v_po_b,
                owner_name=virtual_name,
            ),
        },
        "armors": [
            {
                "name": "Man-At-Arms Base Armor",
                "rating": 8,
                "primary": True,
                "source": "Double Clutch",
                "page": "140",
            },
            {
                "name": "Très Chic (Rating 2)",
                "rating": 0,
                "social_rating": 4,
                "primary": False,
                "isIgnored": False,
                "source": "Smooth Operations / SRMG v2.4",
                "page": "115-116",
                "description": "High-fashion clothing (Rating 2) + matching Très Chic Accessories (+2) = +4 effective Social Rating (0 Armor Rating).",
                "accessories": ["Très Chic Accessories"],
            },
        ],
        "matrix_devices": rcc_devices,
        "programs": [],
        "lifestyles": [],
        "gear": v_gear,
        "sins": copy.deepcopy(parent_data.get("sins") or []),
        "licenses": [],
        "sprite_powers": [
            {"name": p, "active": (True if is_ally else p.lower() == active_power.lower())} for p in stubbed_powers
        ],
        "_is_virtual_sprite": True,
        "_sprite_type": sprite_type,
        "_sprite_is_ally": is_ally,
        "_sprite_level": level,
        "_sprite_asdf": (atk, slz, dp, fw),
        "_use_indexed_autosofts": True,
        "_routed_autosofts": routed,
        "_roll20_disable_overclock": True,
        "_split_role": "virtual",
    }

    return primary, virtual
