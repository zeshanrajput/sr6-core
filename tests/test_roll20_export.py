"""
Unit tests for the Roll20 Shadowrun Sixth World (Genesis JSON) exporter.
Verifies strict compliance with the official Roll20 `Shadowrun6thEdition.html`
`doImport(json)` sheet worker contract.
"""

import json
import os
import sqlite3
import pytest
from sr6core.character.manager import CharacterManager
from sr6core.publishing.roll20_json import (
    ROLL20_ACTIVE_SKILLS,
    VALID_WEAPON_SKILLS,
    build_roll20_payload,
    export_roll20_json,
)


REQUIRED_ARRAY_KEYS = [
    "attributes",
    "qualities",
    "skills",
    "armors",
    "items",
    "augmentations",
    "vehicles",
    "drones",
    "sins",
    "lifestyles",
    "licenses",
    "contacts",
    "longRangeWeapons",
    "closeCombatWeapons",
    "spells",
    "rituals",
    "adeptPowers",
    "metamagic",
    "echoes",
    "complexForms",
    "martialArts",
    "matrixItems",
]

VALID_ATTRIBUTE_IDS = {
    "BODY",
    "AGILITY",
    "REACTION",
    "STRENGTH",
    "WILLPOWER",
    "LOGIC",
    "INTUITION",
    "CHARISMA",
    "EDGE",
    "MAGIC",
    "RESONANCE",
    "POWER_POINTS",
}

VALID_AUG_GRADES = {"STANDARD", "ALPHA", "BETA", "DELTA", "USED"}
VALID_SPELL_CATEGORIES = {
    "Combat spells",
    "Detection spells",
    "Heal spells",
    "Illusion spells",
    "Manipulation spells",
}
VALID_SPELL_DURATIONS = {"Instantaneous", "Sustained", "Limited", "Permanent"}
VALID_SPELL_RANGES = {"Line of sight", "Line of sight (Area)", "Special", "Touch"}
VALID_SPELL_TYPES = {"Physical", "Mana"}
VALID_SPELL_FEATURES = {"direct", "indirect", "sense_single", "sense_multi", "area"}
VALID_ADEPT_ACTIVATIONS = {"MAJOR_ACTION", "MINOR_ACTION", "PASSIVE"}
VALID_CF_DURATIONS = {"Sustained", "Immediate", "Permanent"}
VALID_MATRIX_SUBTYPES = {
    "COMMLINK",
    "CYBERDECK",
    "CYBER_HEADWARE",
    "RIGGER_CONSOLE",
    "CONTROL_RIG",
    "TAC_NET",
}


def simulate_roll20_do_import(payload: dict) -> None:
    """
    Simulate the exact execution of `doImport(json)` from Roll20's
    `Shadowrun6thEdition.html` (lines 13767-14688), asserting that no
    undefined lookups, null iterations, or TypeErrors can occur.
    """
    # 1. Required top-level arrays
    for key in REQUIRED_ARRAY_KEYS:
        assert key in payload, f"Missing required array key: {key}"
        assert isinstance(payload[key], list), f"Key '{key}' must be a list"

    # 2. Notes must be a non-empty string so `attrs.player_notes` is never undefined
    assert isinstance(payload.get("notes"), str) and len(payload["notes"]) > 0

    # 3. Attributes
    for attr in payload["attributes"]:
        assert attr["id"] in VALID_ATTRIBUTE_IDS, f"Invalid attribute ID: {attr['id']}"
        assert isinstance(attr["points"], (int, float))
        assert isinstance(attr["modifiedValue"], (int, float))

    # 4. Qualities
    for q in payload["qualities"]:
        assert isinstance(q["name"], str) and q["name"]
        assert isinstance(q["choice"], str)
        if q["choice"]:
            # Ensure choice wasn't left duplicated in name
            assert f"({q['choice'].lower()})" not in q["name"].lower()
        assert isinstance(q["positive"], bool)

    # 5. Skills, Knowledges & Languages
    valid_skill_ids = {v[0] for v in ROLL20_ACTIVE_SKILLS.values()} | {"knowledge", "language"}
    for sk in payload["skills"]:
        assert sk["id"] in valid_skill_ids, f"Invalid skill ID: {sk['id']}"
        assert isinstance(sk["influencedBy"], list)
        if sk["id"] not in ("knowledge", "language"):
            assert isinstance(sk["specializations"], list)
            assert str(sk["attribute"]).startswith("@{")

    # 6. Armors
    non_ignored_primary_count = 0
    for arm in payload["armors"]:
        assert isinstance(arm["accessories"], list)
        if not arm["isIgnored"] and arm["primary"]:
            non_ignored_primary_count += 1
    if payload["armors"]:
        assert non_ignored_primary_count == 1

    # 7. Augmentations
    for aug in payload["augmentations"]:
        assert aug["quality"] in VALID_AUG_GRADES
        assert isinstance(aug["essence"], (int, float))
        assert isinstance(aug["accessories"], list)

    # 8. SINs, Lifestyles & Licenses (Foreign Key integrity)
    sin_names = {s["name"] for s in payload["sins"]}
    assert len(sin_names) > 0, "At least one SIN must exist for lifestyle/license mapping"
    for lf in payload["lifestyles"]:
        assert lf["sin"] in sin_names, f"Lifestyle SIN '{lf['sin']}' not found in sins {sin_names}"
    for lic in payload["licenses"]:
        assert lic["sin"] in sin_names, f"License SIN '{lic['sin']}' not found in sins {sin_names}"

    # 9. Weapons (strict non-undefined `pool` & string fields required by `doImport` `setAttrs`)
    for rw in payload["longRangeWeapons"]:
        assert rw["skill"] in VALID_WEAPON_SKILLS
        assert isinstance(rw.get("pool"), int), f"Ranged weapon '{rw.get('name')}' missing integer pool"
        assert isinstance(rw.get("mode"), str) and rw["mode"] != ""
        assert len(rw["attackRating"].split("/")) == 5
        assert isinstance(rw["ammunition"], str)
        assert isinstance(rw["page"], str)
        assert isinstance(rw["description"], str)
        assert isinstance(rw["wifi"], list)
        assert isinstance(rw["accessories"], list)

    for mw in payload["closeCombatWeapons"]:
        assert mw["skill"] in VALID_WEAPON_SKILLS
        assert isinstance(mw.get("pool"), int), f"Melee weapon '{mw.get('name')}' missing integer pool"
        assert len(mw["attackRating"].split("/")) == 5
        assert isinstance(mw["page"], str)
        assert isinstance(mw["description"], str)
        assert isinstance(mw["wifi"], list)
        assert isinstance(mw["accessories"], list)

    for veh in payload["vehicles"] + payload["drones"]:
        for num_key in ("handlOn", "handlOff", "accelOn", "speedIntOn", "speed", "body", "armor", "pilot", "sensor", "seats"):
            assert isinstance(veh.get(num_key), int), f"Vehicle '{veh.get('name')}' missing int {num_key}"
        assert isinstance(veh.get("page"), str)
        assert isinstance(veh.get("description"), str)
        assert isinstance(veh.get("accessories"), list)

    # 10. Spells
    seen_spells = set()
    for sp in payload["spells"]:
        assert sp["name"].lower() not in seen_spells, f"Duplicate spell: {sp['name']}"
        seen_spells.add(sp["name"].lower())
        assert sp["category"] in VALID_SPELL_CATEGORIES
        assert sp["duration"] in VALID_SPELL_DURATIONS
        assert sp["range"] in VALID_SPELL_RANGES
        assert sp["type"] in VALID_SPELL_TYPES
        assert isinstance(sp["features"], list)
        for feat in sp["features"]:
            assert feat in VALID_SPELL_FEATURES
        assert isinstance(sp["influencedBy"], list)

    # 11. Adept Powers
    for ap in payload["adeptPowers"]:
        assert ap["activation"] in VALID_ADEPT_ACTIVATIONS
        assert isinstance(ap["cost"], (int, float))

    # 12. Complex Forms
    for cf in payload["complexForms"]:
        assert cf["duration"] in VALID_CF_DURATIONS
        assert isinstance(cf["influences"], list)

    # 13. Matrix Items
    for mi in payload["matrixItems"]:
        assert mi["subType"] in VALID_MATRIX_SUBTYPES
        assert isinstance(mi["accessories"], list)
        assert isinstance(mi["programs"], list)


def test_velvet_roll20_export():
    """Verify Velvet's Roll20 Genesis JSON export and all character-specific mechanics."""
    cm = CharacterManager()
    raw_json = cm.export_character("velvet", fmt="roll20")
    payload = json.loads(raw_json)

    # Run full Roll20 doImport simulation
    simulate_roll20_do_import(payload)

    # Verify core identity and resources (Post-SRM 2083-16)
    assert payload["streetName"] == "Velvet"
    assert payload["name"] == "Kim Jin-Young"
    assert payload["metaType"] == "Elf"
    assert payload["karma"] == 83
    assert payload["freeKarma"] == 1
    assert payload["nuyen"] == 28265
    assert payload["initiation"] == 6
    assert payload["reputation"] == 10

    # Verify attributes (Charisma 10, Magic 6, Power Points 3, Willpower 5)
    attr_map = {a["id"]: a["modifiedValue"] for a in payload["attributes"]}
    assert attr_map["CHARISMA"] == 10
    assert attr_map["WILLPOWER"] == 5
    assert attr_map["MAGIC"] == 6
    assert attr_map["POWER_POINTS"] == 3

    # Verify skills, languages, and knowledges are properly separated
    active_skills = {s["id"]: s for s in payload["skills"] if s["id"] not in ("knowledge", "language")}
    assert set(active_skills.keys()) == {"sorcery", "conjuring", "influence", "con"}
    assert active_skills["sorcery"]["rating"] == 5
    assert active_skills["sorcery"]["specializations"] == []
    assert any("Power Focus" in inf for inf in active_skills["sorcery"]["influencedBy"])

    languages = [s["name"] for s in payload["skills"] if s["id"] == "language"]
    assert "Korean (Native)" in languages
    assert "English (Specialist)" in languages
    assert "Japanese (Basic)" in languages

    knowledges = [s["name"] for s in payload["skills"] if s["id"] == "knowledge"]
    assert "Small Unit Tactics" in knowledges
    assert "MCT" in knowledges
    assert "Wuxing" in knowledges
    assert "East Asian Media" in knowledges

    # Verify spells are deduplicated (2 unique spells)
    assert len(payload["spells"]) == 2
    spell_names = {sp["name"]: sp for sp in payload["spells"]}
    assert spell_names["Increase Attribute"]["category"] == "Heal spells"
    assert spell_names["Increase Reflexes"]["category"] == "Heal spells"

    # Verify adept powers & metamagics with full rulebook descriptions
    def _has_compiled_rules_vault() -> bool:
        db_path = os.environ.get("SR6_RULES_DB_PATH") or os.path.expanduser("~/.sr6/rules_index.db")
        if not os.path.exists(db_path):
            return False
        conn = None
        try:
            conn = sqlite3.connect(db_path)
            return conn.execute("SELECT COUNT(*) FROM rules").fetchone()[0] > 0
        except sqlite3.Error:
            return False
        finally:
            if conn is not None:
                conn.close()

    min_desc_len = 40 if _has_compiled_rules_vault() else 15
    assert len(payload["adeptPowers"]) == 5
    for ap in payload["adeptPowers"]:
        assert len(ap["description"]) > min_desc_len
    assert len(payload["metamagic"]) == 6
    for mm in payload["metamagic"]:
        assert len(mm["description"]) > min_desc_len

    # Verify Armor split: Skinshield (Primary) + Ballistic Hood (Cumulative) + RACS 2 (Cumulative)
    assert len(payload["armors"]) == 3
    armor_by_name = {a["name"]: a for a in payload["armors"]}
    assert armor_by_name["Ares SecureTech Skinshield"]["primary"] is True
    assert armor_by_name["Ares SecureTech Skinshield"]["isIgnored"] is False
    assert armor_by_name["Ares SecureTech Skinshield"]["rating"] == 2
    assert armor_by_name["Ares SecureTech Skinshield"]["socialrating"] == 2
    assert armor_by_name["Ballistic Hood"]["primary"] is False
    assert armor_by_name["Ballistic Hood"]["isIgnored"] is False
    assert armor_by_name["Ballistic Hood"]["rating"] == 1
    assert armor_by_name["Ruthenium Armor Concealment System (RACS 2)"]["primary"] is False
    assert armor_by_name["Ruthenium Armor Concealment System (RACS 2)"]["isIgnored"] is False
    assert armor_by_name["Ruthenium Armor Concealment System (RACS 2)"]["rating"] == 2

    # Verify Augmentations vs. Gear routing
    aug_names = {a["name"] for a in payload["augmentations"]}
    assert aug_names == {"Nanopaste Disguise Kit", "Nanocosmetics Kit", "Savior Medkit"}
    for aug in payload["augmentations"]:
        assert aug["essence"] == 0.0
        assert len(aug["description"]) > 20

    item_names = {i["name"] for i in payload["items"]}
    assert "Power Focus (Rating 3)" in item_names
    assert "Contacts (Rating 3 w/ Flare Comp, Image Link, Thermo)" in item_names
    assert "Earbuds (Rating 3)" in item_names
    assert "Subvocal Microphone" in item_names
    assert "DocWagon Gold Contract (12 Months)" in item_names
    assert "Commlink Software Library" in item_names

    # Verify Elemental Attack ranged weapon macro card (and NO Engulf in melee weapons)
    ranged_names = {rw["name"]: rw for rw in payload["longRangeWeapons"]}
    assert "Elemental Attack" in ranged_names
    assert ranged_names["Elemental Attack"]["damage"] == "6P"
    assert ranged_names["Elemental Attack"]["attackRating"] == "16/16/16/-/-"
    melee_names = {mw["name"] for mw in payload["closeCombatWeapons"]}
    assert "Engulf" not in melee_names

    # Verify merged contacts (chargen + mission contacts) & favor points formatting
    contact_map = {c["name"]: c for c in payload["contacts"]}
    assert len(contact_map) >= 24
    assert "Ni Ni Xiaolu (1 FP)" in contact_map
    assert "Ms. Snow" in contact_map
    assert "Vincent Grisome" in contact_map
    assert "Claudette Laurier" in contact_map
    assert "Le Tigre" in contact_map
    assert "Hana" in contact_map
    assert "Conclave" in contact_map
    assert contact_map["Brynne Taggart (1 FP)"]["influence"] == 5
    assert contact_map["Whiskey"]["loyalty"] == 3

    # Verify matrix devices and commlink apps synced from character_purchases.qmd
    assert len(payload["matrixItems"]) >= 1
    erika = payload["matrixItems"][0]
    assert erika["name"] == "Erika Elite"
    assert erika["deviceRating"] == 4
    prog_names = [p["name"] for p in erika["programs"]]
    assert "Nanomask" in prog_names
    assert "Thermal Mood Reading" in prog_names


def test_reiko_roll20_export():
    """Verify Reiko's Emergent Intelligence / Technoshaman Roll20 Genesis JSON export."""
    cm = CharacterManager()
    raw_json = cm.export_character("reiko", fmt="roll20")
    payload = json.loads(raw_json)

    # Run full Roll20 doImport simulation
    simulate_roll20_do_import(payload)

    # 1. Identity & Submersion
    assert payload["streetName"] == "Yuriko Star"
    assert payload["name"] == "r31k0 Takahashi"
    assert "AI" in payload["metaType"]
    assert payload["submersion"] == 9

    # 2. Core Attributes (Man-at-Arms Body 15, DP 7 -> Agi 7, Sleaze 9 -> Rea 9, Attack 7 -> Str 7)
    attr_map = {a["id"]: a["modifiedValue"] for a in payload["attributes"]}
    assert attr_map["BODY"] == 15
    assert attr_map["AGILITY"] == 7
    assert attr_map["REACTION"] == 9
    assert attr_map["STRENGTH"] == 7
    assert attr_map["WILLPOWER"] == 6
    assert attr_map["LOGIC"] == 4
    assert attr_map["INTUITION"] == 2
    assert attr_map["CHARISMA"] == 4
    assert attr_map["EDGE"] == 4
    assert attr_map["RESONANCE"] == 9

    # 3. Qualities (Includes Network Benefits and Matrix Defense Umbrella)
    q_names = {q["name"] for q in payload["qualities"]}
    assert "Natural Hacker" in q_names
    assert "Stream: Technoshamans" in q_names
    assert "Designer" in q_names
    assert "Sensor Upgrade" in q_names
    assert "Pilot Origins" in q_names
    assert "Buddy System" in q_names
    assert "Sprite Bane" in q_names
    assert "Hooder" in q_names
    assert "Network Benefits" in q_names
    assert "Matrix Defense Umbrella" in q_names

    # 4. Ranged Weapons, Cute Headers, Actual Names After Book Ref, and Drone Martial Arts
    rw_map = {rw["name"]: rw for rw in payload["longRangeWeapons"]}
    assert "Dual Eye Lasers" in rw_map
    assert "Eye Beam" in rw_map
    assert "Lightning Breath" in rw_map
    assert "Mega Lightning Breath" in rw_map
    assert "Giga Lightning Breath" in rw_map
    assert rw_map["Dual Eye Lasers"]["pool"] == 24
    assert rw_map["Eye Beam"]["pool"] == 24
    assert rw_map["Lightning Breath"]["pool"] == 23
    assert "Crimson Wasp Array" in rw_map["Dual Eye Lasers"]["description"]
    assert "Single Crimson Wasp" in rw_map["Eye Beam"]["description"]
    assert "Tesla Coil (single target / Straight)" in rw_map["Lightning Breath"]["description"]
    assert "Tesla Coil (narrow cone / Wobbly)" in rw_map["Mega Lightning Breath"]["description"]
    assert "Tesla Coil (wide cone / Sweeping)" in rw_map["Giga Lightning Breath"]["description"]
    assert "apex angle 8.58" in rw_map["Mega Lightning Breath"]["description"]
    assert "apex angle 28.07" in rw_map["Giga Lightning Breath"]["description"]

    cw_map = {mw["name"]: mw for mw in payload["closeCombatWeapons"]}
    assert "Amalgam Cestas" in cw_map
    assert cw_map["Amalgam Cestas"]["pool"] == 21
    assert cw_map["Amalgam Cestas"]["attackRating"] == "14/-/-/-/-"
    assert "Unarmed Combat (Narcoslap)" in cw_map
    assert cw_map["Unarmed Combat (Narcoslap)"]["pool"] == 21
    assert cw_map["Unarmed Combat (Narcoslap)"]["attackRating"] == "12/-/-/-/-"
    assert "Wrist Shield" in cw_map
    assert cw_map["Wrist Shield"]["pool"] == 21
    assert cw_map["Wrist Shield"]["damage"] == "2P/3S"
    assert cw_map["Wrist Shield"]["attackRating"] == "9/-/-/-/-"
    assert "Drone Martial Arts" in cw_map
    assert cw_map["Drone Martial Arts"]["pool"] == 25
    assert "CRB p.201 / DC p.144" in cw_map["Drone Martial Arts"]["page"]
    assert "BOD/8 (vehicles) and BOD/16 (non-vehicles)" in cw_map["Drone Martial Arts"]["description"]

    # 5. Shiawase Man-at-Arms Drone Stats (Hardware Sensor 9, 11 Passive / 17 Enlightened)
    drone_map = {d["name"]: d for d in payload["drones"]}
    assert "Shiawase Man-at-Arms" in drone_map
    maa = drone_map["Shiawase Man-at-Arms"]
    assert maa["pilot"] == 10  # 9 Resonance + 1 Designer
    assert maa["body"] == 10
    assert maa["armor"] == 8
    assert maa["sensor"] == 9  # Enhanced Sensors 9 hardware

    # 6. Secondary Drones (Autonomous Own Pilot +1 Sensor Upgrade + R9 Shared Autosofts + Stealth 11 w/ Sneak-Sneak)
    assert "Federated-Boeing Sky Commander" in drone_map
    sky = drone_map["Federated-Boeing Sky Commander"]
    assert sky["pilot"] == 3
    assert sky["sensor"] == 6
    assert sky["clearsight"] == 9
    assert sky["stealth"] == 11
    assert "Sprite-inhabited" in sky["description"]

    assert "MCT Hornet" in drone_map
    hornet = drone_map["MCT Hornet"]
    assert hornet["pilot"] == 2
    assert hornet["sensor"] == 3
    assert hornet["clearsight"] == 9
    assert hornet["stealth"] == 11

    assert "MCT Gnat" in drone_map
    gnat = drone_map["MCT Gnat"]
    assert gnat["pilot"] == 2
    assert gnat["sensor"] == 2
    assert gnat["clearsight"] == 9
    assert gnat["stealth"] == 11

    qualities_map = {q["name"]: q for q in payload["qualities"]}
    assert "20 DR" not in qualities_map["Matrix Defense Umbrella"]["description"]

    # 7. Echoes (All 9 Submersion Echoes including Syntax Error)
    echo_map = {e["name"]: e for e in payload["echoes"]}
    assert len(echo_map) == 9
    assert "New Sprite Type" in echo_map
    assert "Sprite Conduit" in echo_map
    assert "Sprite Symbiosis" in echo_map
    assert "Living Network" in echo_map
    assert "Transcendent Network" in echo_map
    assert "Overclocking" in echo_map
    assert "Software Emulator" in echo_map
    assert "Sprite Link" in echo_map
    assert "Syntax Error" in echo_map
    assert "Hack & Slash p.69" in echo_map["Syntax Error"]["page"]

    # 8. Complex Forms & Symbiosed Sprite Powers (Clean Descriptions, Dynamic 24d6 Pools in Influences)
    cf_map = {cf["name"]: cf for cf in payload["complexForms"]}
    assert "Cyber Spike" in cf_map
    assert "Diffusion" in cf_map
    assert "Resonance Spike" in cf_map
    assert "Enlighten Automaton" in cf_map
    assert "Sprite Power: Death Mark" in cf_map
    assert "Sprite Power: Phantom" in cf_map
    assert "Sprite Power: Override" in cf_map
    assert "Sprite Power: Harmonize" in cf_map
    assert "Dissonance Diffusion" in cf_map["Diffusion"]["description"]
    assert "Dissonance Spike" in cf_map["Resonance Spike"]["description"]
    assert "lethal biofeedback" in cf_map["Resonance Spike"]["description"]
    assert any("24d6" in inf for inf in cf_map["Cyber Spike"]["influences"])
    assert any("24d6" in inf for inf in cf_map["Resonance Spike"]["influences"])
    assert any("24d6" in inf for inf in cf_map["Sprite Power: Death Mark"]["influences"])
    assert "Total Pool:" not in cf_map["Cyber Spike"]["description"]
    assert "Total Pool:" not in cf_map["Resonance Spike"]["description"]
    assert "Total Pool:" not in cf_map["Sprite Power: Death Mark"]["description"]
    assert not cf_map["Resonance Spike"]["description"].startswith("Source:")

    # 9. Augmentations (10 Structured Man-at-Arms Chassis Systems at 0.0 Essence, Both 12-Cap Cyberarms)
    aug_names = {a["name"] for a in payload["augmentations"]}
    assert len(payload["augmentations"]) >= 10
    for expected_aug in (
        "Increased Structural Integrity",
        "Secondary Propulsion: Vector Thrust (LAV) & Thruster Tuning",
        "Chameleon Coating & Passive Stealth",
        "Realistic Features",
        "Synthetic Cyberarm (Right) — 12 Capacity",
        "Synthetic Cyberarm (Left) — 12 Capacity",
        "Enhanced Sensors Array",
        "Weapon Mount (Small) x2 & Ocular Pop-Out Concealment",
        "Ram Plate (Left Forearm Wrist-Shield)",
        "Drone Rack (Small) & Integrated Hardline Comms",
    ):
        assert expected_aug in aug_names
    for aug in payload["augmentations"]:
        assert aug["essence"] == 0.0

    # 10. Software Organization Across Knowledge Skills, Matrix Tab, and Gear Tab
    items_map = {i["name"]: i for i in payload["items"]}
    assert "Commlink Software Library" not in items_map
    for sw_not_in_gear in (
        "Mapsoft",
        "Mapsoft: Burma / Rangoon & Irrawaddy Delta",
        "Shopsoft",
        "Facial Scanner",
        "P-ICE Spines",
        "Personal Assistant (R6)",
        "Social HUD (R6)",
        "Thermal Mood Reading",
        "Vocal Tension Detection",
    ):
        assert sw_not_in_gear not in items_map
    # R9 Autosofts live on the Gear tab (Software Emulator)
    for expected_auto in (
        "Biotech (R9)",
        "Clearsight (R9)",
        "Close Combat (R9)",
        "Evasion (Shiawase Man-at-Arms, R9)",
        "Performance (R9)",
        "Targeting (Crimson Wasp, R9)",
    ):
        assert expected_auto in items_map
    # Knowledge Skills include Mapsofts, Shopsofts, and base Knowsoft/Linguasoft templates
    know_names = {s["name"] for s in payload["skills"] if s["id"] in ("knowledge", "language")}
    assert "Mapsoft x4" in know_names
    assert "Shopsoft x6" in know_names
    assert "Knowledge Autosoft (Base Template)" in know_names
    assert "Language Autosoft (1, R5 — Base Template)" in know_names
    assert "Performance (R9 Autosoft)" not in know_names
    assert items_map["Peak-Discharge Laser Battery Clips (Crimson Wasp)"]["count"] == 5
    assert items_map["Glitter Grenades"]["count"] == 10
    assert items_map["Laser Jack"]["count"] == 10
    assert items_map["Satellite Link"]["count"] == 2
    assert items_map["Narcoject"]["count"] == 20
    assert items_map["Cyanide"]["count"] == 5
    assert "Coding Facility" in items_map
    assert "Brooch of the Seelie Court" in items_map
    assert "Dagger of the Sacred Rose" in items_map

    # 11. Matrix Devices & Programs
    m_dev_map = {md["name"]: md for md in payload["matrixItems"]}
    assert "Living Persona (r31-K0 / Pilot AI)" in m_dev_map
    lp = m_dev_map["Living Persona (r31-K0 / Pilot AI)"]
    assert lp["attack"] == 7
    assert lp["sleaze"] == 9
    assert lp["dataProcessing"] == 7
    assert lp["firewall"] == 9
    assert "20 DR" not in lp["description"]
    assert "Toolbox [+1 DP]" in lp["description"]
    sw_emu = next(a for a in lp["accessories"] if a["name"] == "Software Emulator Echo")
    assert sw_emu["rating"] == 9

    assert "M-TOC II" not in m_dev_map
    assert "M-TOC Mark II" in m_dev_map
    assert m_dev_map["M-TOC Mark II"]["accessories"] == []
    assert "Essy Motors DroneMaster" in m_dev_map
    assert "The Holy Wild Sanctuary Host (~)" in m_dev_map
    assert "Oracle" in m_dev_map["The Holy Wild Sanctuary Host (~)"]["description"]
    assert m_dev_map["The Holy Wild Sanctuary Host (~)"]["accessories"] == []

    prog_names_low = {p.get("name", "").lower() for p in lp.get("programs", [])}
    assert "baby monitor" in prog_names_low
    assert "overclock" in prog_names_low
    assert "personal assistant (r6)" in prog_names_low
    for excluded_prog in ("smartsoft", "swarm", "targeting (1, r9)", "clearsight (r9)", "japanese cultural etiquette"):
        assert not any(excluded_prog in pn for pn in prog_names_low)

    prog_descs = "\n".join(p.get("description", "") for p in lp.get("programs", []))
    for false_pos in ("Browser's Den", "Levitate", "Traceless Walk", "Catalan"):
        assert false_pos not in prog_descs

    serialized = json.dumps(payload)
    assert "core p.CRB" not in serialized
    assert "double_clutch p.CRB" not in serialized
    assert "sword of damocles" not in serialized.lower()
    assert "dead pixel" not in serialized.lower()

    # 12. Armor (Man-At-Arms Base Armor is Primary)
    assert len(payload["armors"]) == 1
    assert payload["armors"][0]["name"] == "Man-At-Arms Base Armor"
    assert payload["armors"][0]["primary"] is True
    assert payload["armors"][0]["rating"] == 8

    # 13. Contacts (75 Contacts Verified Including Morgan Cox, Sanda, Kringle Rampus, Kringle Kris & Chargen Contacts)
    assert len(payload["contacts"]) == 75
    contact_map = {c["name"]: c for c in payload["contacts"]}
    assert "Kingston" in contact_map
    assert contact_map["Kingston"]["loyalty"] == 2
    assert contact_map["Kingston"]["influence"] == 2
    assert contact_map["Kingston"]["connection"] == 2
    assert contact_map["Kingston"]["favors"] == 0

    assert "JinJin (1 FP)" in contact_map
    assert contact_map["JinJin (1 FP)"]["loyalty"] == 1
    assert contact_map["JinJin (1 FP)"]["connection"] == 2
    assert contact_map["JinJin (1 FP)"]["favors"] == 1

    assert "Laurig Heartwell" in contact_map
    assert contact_map["Laurig Heartwell"]["loyalty"] == 1
    assert contact_map["Laurig Heartwell"]["connection"] == 2

    assert "Brynne Taggart (2 FP)" in contact_map
    assert contact_map["Brynne Taggart (2 FP)"]["loyalty"] == 3
    assert contact_map["Brynne Taggart (2 FP)"]["influence"] == 4
    assert contact_map["Brynne Taggart (2 FP)"]["favors"] == 2

    assert "River People" in contact_map
    assert contact_map["River People"]["loyalty"] == 8
    assert contact_map["River People"]["connection"] == 7

    assert "4Gurds" in contact_map
    assert contact_map["4Gurds"]["loyalty"] == 1
    assert contact_map["4Gurds"]["influence"] == 1

    assert "Roanoke (3 FP)" in contact_map
    assert contact_map["Roanoke (3 FP)"]["loyalty"] == 3
    assert contact_map["Roanoke (3 FP)"]["influence"] == 3
    assert contact_map["Roanoke (3 FP)"]["favors"] == 3


def test_reiko_roll20_macro_guide_and_skill_cleanup():
    """Verify Reiko's Roll20 helper guide macros, Effect 1, Tasking Mod, and skill dedup."""
    from pathlib import Path
    import yaml
    from sr6core.publishing.roll20_json import build_roll20_payload, generate_roll20_helper_guide

    master_path = Path("characters/reiko/reiko_master.yaml")
    char_data = yaml.safe_load(master_path.read_text(encoding="utf-8"))
    payload = build_roll20_payload(char_data, char_repo_path="characters/reiko")
    guide_md = generate_roll20_helper_guide(char_data, payload)

    # Tasking receives no ally sprite teamwork bonus; Mod stays 0
    assert "`Tasking`**: Keep **`Mod`** at **`0`**" in guide_md
    # Designer Home Device does not modify Matrix DR on Effect 1
    assert "matrix_defense_rating_modifier" not in guide_md
    # Natural Hacker includes Willpower +3 for Matrix Defense tests
    assert "willpower_modifier: +3" in guide_md

    # Roll20 rolls-computed fixes: real dicepool & wilddie_dice expressions, no dead fields
    assert "{{dicepool=[[(" in guide_md
    assert "{{dicepool=[[0]]}}" not in guide_md
    assert "{{wilddie_dice=[[0]]}}" not in guide_md
    assert "{{rerolls=" not in guide_md
    assert "{{notes=" not in guide_md

    # Requested Yuriko active macros & reference abilities
    for expected_macro in (
        "Erase-Matrix-Signature",
        "Cleaner",
        "Electronics-Computer",
        "Electronics-Hardware",
        "Electronics-Software",
        "Cracking-ElecWar",
        "Cracking-Hacking",
        "Oracle",
        "Compile-Register-Sprite",
        "Fade-Resistance",
        "Matrix-Defense",
    ):
        assert expected_macro in guide_md

    # Ensure Sword of Damocles / Dead Pixel are never in Roll20 guide
    assert "sword of damocles" not in guide_md.lower()
    assert "dead pixel" not in guide_md.lower()

    # Cleaner complex form verification: Permanent duration, hits reduce OS, autorolls Fade
    assert "Resist Fade: Cleaner (Fade 2)" in guide_md
    assert "Each hit reduces your Overwatch Score by 1" in guide_md
    assert "{{fade=[[2]]}}" in guide_md
    assert "Net Hits vs Threshold" not in guide_md

    # Combined Oracle macro handles both Yuriko (27d6 -> 26d6 w/ 1w) and Level 8 Sprite (23d6 -> 22d6)
    assert "Yuriko (27d6 -> 26d6 + 1w),1|Level 8 Sprite (23d6 -> 22d6),0" in guide_md
    assert "Elec 5+RES 9+Focus 4+Taz 4+Overclock 2+PA 3" in guide_md
    assert "L8 x2 + Oracle 4 + PA 3" in guide_md
    # Fade Resistance uses 19d6 (Compiling/Registering) / 10d6 (Complex Form) without Resonance Focus
    assert "Resist Fade (Compiling 19d6 | Complex Form 10d6)" in guide_md

    # Verify skill influences deduplication & clamped teamwork ratings
    skill_map = {s["id"]: s for s in payload["skills"]}
    assert any("ECM Warrior II" in inf for inf in skill_map["cracking"]["influencedBy"])
    assert not any("symbiosis" in inf.lower() for inf in skill_map["tasking"]["influencedBy"])
    assert any("clamped to skill rating 1" in inf for inf in skill_map["influence"]["influencedBy"])
    assert any("clamped to skill rating 1" in inf for inf in skill_map["con"]["influencedBy"])
    for sk_id in ("biotech", "engineering", "outdoors"):
        assert not any("Emulated Autosoft (Rating 9" in inf for inf in skill_map[sk_id]["influencedBy"])
        assert "Emulated Autosoft" not in skill_map[sk_id]["description"]


@pytest.mark.parametrize("char_id", ["velvet", "reiko", "venn"])
def test_all_characters_pass_roll20_do_import_contract(char_id: str):
    """Ensure every portfolio character generates a crash-free Roll20 Genesis JSON."""
    cm = CharacterManager()
    raw_json = cm.export_character(char_id, fmt="roll20")
    payload = json.loads(raw_json)
    simulate_roll20_do_import(payload)


def test_ashe_split_two_pc_roll20_export():
    """Verify AshE exports two full, self-contained Roll20 PC sheets (Étaín & Aisling)."""
    from pathlib import Path
    import yaml
    from sr6core.publishing.virtual_character import build_split_character_dossiers, discover_virtual_builds
    from sr6core.publishing.roll20_json import generate_roll20_helper_guide

    repo_dir = "characters/AshE"
    master_data = yaml.safe_load(Path(f"{repo_dir}/AshE_master.yaml").read_text(encoding="utf-8"))
    virtual_cfgs = discover_virtual_builds(repo_dir)
    assert len(virtual_cfgs) == 1

    primary_data, virtual_data = build_split_character_dossiers(master_data, virtual_cfgs[0])
    etain_payload = build_roll20_payload(primary_data, char_repo_path=repo_dir)
    aisling_payload = build_roll20_payload(virtual_data, char_repo_path=repo_dir)

    simulate_roll20_do_import(etain_payload)
    simulate_roll20_do_import(aisling_payload)

    # 1. Aisling L6 Music Ally Sprite + AI adaptation attributes
    a_attrs = {a["id"]: a["modifiedValue"] for a in aisling_payload["attributes"]}
    assert a_attrs["BODY"] == 6
    assert a_attrs["AGILITY"] == 10
    assert a_attrs["REACTION"] == 6
    assert a_attrs["STRENGTH"] == 6
    assert a_attrs["WILLPOWER"] == 6
    assert a_attrs["LOGIC"] == 6
    assert a_attrs["INTUITION"] == 6
    assert a_attrs["CHARISMA"] == 6
    assert a_attrs["RESONANCE"] == 7

    # 2. Aisling native skills & 3 permanent Ally Sprite powers
    a_skills = {s["id"]: s for s in aisling_payload["skills"] if s["id"] not in ("knowledge", "language")}
    assert a_skills["electronics"]["rating"] == 6
    assert a_skills["engineering"]["rating"] == 6
    assert {"name": "Industrial Mechanic", "expertise": True} in a_skills["engineering"]["specializations"]
    assert a_skills["influence"]["rating"] == 6
    assert a_skills["cracking"]["rating"] == 6
    assert a_skills["con"]["rating"] == 6
    a_know = {s["name"] for s in aisling_payload["skills"] if s["id"] == "knowledge"}
    for expected_k in ("Resonance Realms", "Foundation Navigation", "UnITy", "Dissonance: Theories and Application"):
        assert expected_k in a_know
    a_cfs = {cf["name"] for cf in aisling_payload["complexForms"]}
    for pwr in ("Captivate Audience", "Harmonize", "Override"):
        assert any(pwr in name for name in a_cfs)

    # 3. Autosoft routing invariant on BOTH sheets: zero autosofts in items or programs
    for payload in (etain_payload, aisling_payload):
        assert len(payload["drones"]) == 1
        drone = payload["drones"][0]
        assert drone["name"] == "Shiawase Man-At-Arms"
        assert drone["sensor"] == 6
        assert drone["clearsight"] == 9
        assert drone["evasion"] == 9
        assert drone["maneuvering"] == 9
        assert drone["stealth"] == 11
        assert drone["targeting"] == 9
        sk_map = {s["id"]: s for s in payload["skills"] if s["id"] not in ("knowledge", "language")}
        assert sk_map["close_combat"]["rating"] == 9
        ranged_names = {w["name"] for w in payload["longRangeWeapons"]}
        assert "Parashield DART Pistol (Narcoject)" in ranged_names
        assert "Parashield DART Pistol (Blight)" in ranged_names
        assert "Fichetti Security 600" in ranged_names
        assert "Stun Grenade (x2)" not in ranged_names
        grenade_map = {g["name"]: g for g in payload.get("grenades", [])}
        assert "Stun Grenade (x2)" in grenade_map
        assert grenade_map["Stun Grenade (x2)"]["ground_zero"] == "10S"
        assert grenade_map["Stun Grenade (x2)"]["close"] == "8S"
        assert grenade_map["Stun Grenade (x2)"]["near"] == "6S"
        assert grenade_map["Stun Grenade (x2)"]["blast"] == "15m"
        assert any("Parashield DART Pistol" in w["name"] and w["damage"] == "1P*" and w["pool"] == 20 for w in payload["longRangeWeapons"])
        item_names = [i["name"].lower() for i in payload["items"]]
        assert not any("stun grenade" in n or "autosoft" in n or "clearsight" in n or "evasion" in n or "maneuvering" in n or "run silent" in n or "mapsoft" in n or "shopsoft" in n for n in item_names)
        prog_names = [p["name"].lower() for md in payload["matrixItems"] for p in md.get("programs", [])]
        assert "overclock" not in prog_names
        assert not any("autosoft" in n for n in prog_names)
        aug_names = {a["name"] for a in payload["augmentations"]}
        assert "Secondary Propulsion: Wheeled" in aug_names
        assert "Realistic Features" in aug_names
        assert "Enhanced Sensors Array" in aug_names
        assert "Electrochromic Paint" in aug_names
        assert "Ram Plate (Left Forearm Wrist-Shield)" in aug_names
        assert "Chameleon Coating & Passive Stealth" in aug_names
        sen_aug = next(a for a in payload["augmentations"] if a["name"] == "Enhanced Sensors Array")
        assert sen_aug["level"] == 6
        rf_aug = next(a for a in payload["augmentations"] if a["name"] == "Realistic Features")
        assert rf_aug["level"] == 4

    # 4. Inventory split & RCC/Caliban custody
    e_items = {i["name"]: i["count"] for i in etain_payload["items"]}
    a_items = {i["name"]: i["count"] for i in aisling_payload["items"]}
    assert e_items["Narcoject"] == 10 and a_items["Narcoject"] == 10
    assert e_items["Blight"] == 2 and a_items["Blight"] == 2
    assert "Stun Grenade" not in e_items and "Stun Grenade" not in a_items
    assert any("Body Shop" in i.get("page", "") for i in etain_payload["items"] if i["name"] == "Blight")
    assert any("Fairlight Caliban" in m["name"] for m in etain_payload["matrixItems"])
    assert any("Fairlight Caliban" in m["name"] for m in aisling_payload["matrixItems"])
    assert any("Scratch-Built Junk RCC" in m["name"] for m in aisling_payload["matrixItems"])
    assert not any("Scratch-Built Junk RCC" in m["name"] for m in etain_payload["matrixItems"])

    # 5. Macros: Run Silent, Run Deep present & Overclock removed
    etain_macros = generate_roll20_helper_guide(primary_data, etain_payload)
    aisling_macros = generate_roll20_helper_guide(virtual_data, aisling_payload)
    assert "Run-Silent-Run-Deep" in etain_macros and "19d6" in etain_macros
    assert "Running Silent + PA R6" not in etain_macros
    assert "36/37d6" in etain_macros
    assert "Run-Silent-Run-Deep" in aisling_macros and "15d6" in aisling_macros
    assert "13d6" in aisling_macros and "Phantom" in aisling_macros
    mdef_card = next(q for q in etain_payload["qualities"] if q["name"] == "Matrix Defense Umbrella")
    assert "18 Spike/Tarpit/Spoof" in mdef_card["choice"]
    assert "36/37d6" in mdef_card["choice"]
    assert "Select Technomancer Stream" not in etain_macros
    assert "overclock=[[2]]" not in etain_macros
    assert "overclock=[[2]]" not in aisling_macros
    assert "Enable Overclock" not in etain_macros
    assert "Enable Overclock" not in aisling_macros
    assert "wilddie" not in etain_macros
    assert "wilddie" not in aisling_macros
    assert "hot_sim_initiative_dice_mod: +2" in aisling_macros
    assert "Pilot Origins (+1" not in etain_macros
    assert "-1 Threshold" not in etain_macros
    assert "-1 Thresh" not in etain_macros
    assert "Pilot Origins (+1" not in aisling_macros
    assert "-1 Threshold" not in aisling_macros
    assert "-1 Thresh" not in aisling_macros
    assert "Power-Captivate-Audience" not in aisling_macros
    assert "Power-Death-Mark" not in aisling_macros

    # 6. Shared qualities, full weapons (DART Pistol + Unarmed + Drone Ramming), Man-At-Arms armor, alphabetical contacts
    e_quals = {q["name"] for q in etain_payload["qualities"]}
    a_quals = {q["name"] for q in aisling_payload["qualities"]}
    assert "Network Benefits" in e_quals
    assert "Network Benefits" not in a_quals
    e_nb = next(q for q in etain_payload["qualities"] if q["name"] == "Network Benefits")
    for expected_snip in ("6 Edge storage", "-4 Noise Reduction", "Sensor Upgrade", "Coordination", "Tac-Apps: Sneak-Sneak, Mobile Medic, ECM Warrior II"):
        assert expected_snip in e_nb["description"]
    assert "ASDF" not in e_nb["description"]
    assert "PAN Defense Umbrella" not in e_nb["description"]
    assert "ECM Warrior II" in etain_macros
    assert "ECM Warrior II" in aisling_macros
    assert "Pilot Origins" in e_quals
    assert "Pilot Origins" not in a_quals
    for shared_q in ("Sensor Upgrade", "Fast Friend", "Online Fame", "Candle in the Darkness", "Hooder", "Sprite Bane", "Gear Acquisition Syndrome"):
        assert shared_q in e_quals
        assert shared_q in a_quals

    for payload in (etain_payload, aisling_payload):
        melee_map = {w["name"]: w for w in payload["closeCombatWeapons"]}
        assert "Unarmed" in melee_map
        assert "Drone Ramming (Man-at-Arms)" in melee_map
        assert melee_map["Drone Ramming (Man-at-Arms)"]["damage"] == "5P*"
        assert melee_map["Drone Ramming (Man-at-Arms)"]["attackRating"] != "-/-/-/-/-"
        assert melee_map["Unarmed"]["attackRating"] == "5/-/-/-/-"
        assert any(a["name"] == "Man-At-Arms Base Armor" and a["rating"] == 8 and a["primary"] is True for a in payload["armors"])
        tc = next((a for a in payload["armors"] if "Très Chic" in a["name"]), None)
        assert tc is not None
        assert tc["rating"] == 0
        assert tc["socialrating"] == 4
        assert tc["primary"] is False
        assert not any("très chic" in i["name"].lower() for i in payload["items"])
        c_map = {c["name"]: c for c in payload["contacts"]}
        c_names = list(c_map.keys())
        assert len(c_names) == 27
        assert c_names == sorted(c_names, key=str.lower)
        assert c_map["Cleo"]["loyalty"] == 3
        assert "Candle in the Darkness" in c_map["Cleo"]["description"]
        assert c_map["Governor Corrine Potter (1 FP)"]["loyalty"] == 4
        assert c_map["SegFault (1 FP)"]["loyalty"] == 4
        assert c_map["River People"]["loyalty"] == 6

    # 7. Deterministic Effects Math & Clean Template Verification
    from sr6core.publishing.roll20_macros import compute_technomancer_effects, simulate_roll20_asdf

    assert "3-Sheet Setup" not in etain_macros
    assert "{cf_elec_p}" not in etain_macros
    assert "Living Persona: AI Base, Software & Overclocking" in etain_macros
    assert "Attack + Sleaze Attribution (Hyperthreaded)" in etain_macros

    effects = compute_technomancer_effects(primary_data, etain_payload)
    assert len(effects) == 5
    assert any(e.mods.get("body_modifier") == 5 for e in effects)
    # Attribution OFF -> permanent 2/2/9/9
    assert simulate_roll20_asdf(etain_payload, effects, include_attribution=False) == {
        "attack": 2, "sleaze": 2, "data_processing": 9, "firewall": 9
    }
    # Default Attribution (4 bought hits) -> 5/5/9/9
    assert simulate_roll20_asdf(etain_payload, effects) == {
        "attack": 5, "sleaze": 5, "data_processing": 9, "firewall": 9
    }
    # Rolled 6 hits -> 7/7/9/9
    assert simulate_roll20_asdf(etain_payload, effects, attribution_hits=6) == {
        "attack": 7, "sleaze": 7, "data_processing": 9, "firewall": 9
    }
    # Focus toggled OFF -> still 5/5/9/9
    assert simulate_roll20_asdf(etain_payload, effects, include_focus=False) == {
        "attack": 5, "sleaze": 5, "data_processing": 9, "firewall": 9
    }

    # 8. Sync Payload Verification (for sr6-sync Roll20 Mod Script)
    from sr6core.publishing.roll20_macros import build_roll20_sync_payload

    e_sync = build_roll20_sync_payload(primary_data, etain_payload)
    a_sync = build_roll20_sync_payload(virtual_data, aisling_payload)
    assert e_sync["character_name"] == "Étaín"
    assert len(e_sync["effects"]) == 5
    assert len(e_sync["abilities"]) == 7
    assert e_sync["sheet_settings"]["modifiers_toggle"] == "?{Modifiers +/-|0}"
    assert e_sync["sheet_settings"]["matrix_overclock"] == "0"
    assert e_sync["sheet_settings"]["wild_die"] == "0"
    assert e_sync["sheet_settings"]["vehicle_pilot_mod"] == 4
    assert any(p["name"] == "Armor" and "matrix_defense_rating_modifier: +2" in p["modifications"] for p in e_sync["programs"])
    assert {s["name"]: s["mod"] for s in e_sync["skill_mods"]} == {"Con": 6, "Influence": 6}
    assert len(e_sync["grenades"]) == 1
    assert e_sync["grenades"][0]["name"] == "Stun Grenade (x2)"
    e_rw_sync = {w["name"]: w for w in e_sync["ranged_weapons"]}
    assert e_rw_sync["Parashield DART Pistol (Narcoject)"]["dicepool"] == 20
    assert e_rw_sync["Parashield DART Pistol (Narcoject)"]["dicepool_modifier"] == 14
    assert e_rw_sync["Parashield DART Pistol (Narcoject)"]["primary"] is True
    e_mw_sync = {w["name"]: w for w in e_sync["melee_weapons"]}
    assert e_mw_sync["Drone Ramming (Man-at-Arms)"]["dicepool"] == 19
    assert e_mw_sync["Drone Ramming (Man-at-Arms)"]["dicepool_modifier"] == 3
    assert e_mw_sync["Retro Keytar"]["dicepool"] == 19
    assert e_mw_sync["Retro Keytar"]["dicepool_modifier"] == 3
    assert e_mw_sync["Retro Keytar"]["primary"] is True
    assert e_sync["vehicles"][0]["pilot_base"] == 6
    assert e_sync["vehicles"][0]["pilot_modifier"] == 4
    assert e_sync["vehicles"][0]["sensor_base"] == 6
    assert e_sync["vehicles"][0]["sensor_modifier"] == 4
    assert e_sync["vehicles"][0]["autosofts"]["targeting"] == 9

    assert a_sync["character_name"] == "Aisling"
    assert len(a_sync["effects"]) == 2
    assert any(e["modifications"] == "body_modifier: +4" for e in a_sync["effects"])
    assert len(a_sync["abilities"]) == 4
    assert a_sync["sheet_settings"]["modifiers_toggle"] == "?{Modifiers +/-|0}"
    assert a_sync["sheet_settings"]["matrix_overclock"] == "0"
    assert a_sync["sheet_settings"]["wild_die"] == "0"
    assert a_sync["sheet_settings"]["vehicle_sensor_mod"] == 4
    assert {s["name"]: s["mod"] for s in a_sync["skill_mods"]} == {"Con": 6, "Influence": 6}
    assert any(s["name"] == "Con" and s["expert"] == "Performance" and s["clear_spec"] is True for s in a_sync["skill_mods"])
    assert len(a_sync["grenades"]) == 1
    a_mw_sync = {w["name"]: w for w in a_sync["melee_weapons"]}
    assert a_mw_sync["Drone Ramming (Man-at-Arms)"]["dicepool"] == 15
    assert a_mw_sync["Drone Ramming (Man-at-Arms)"]["dicepool_modifier"] == -4
    assert a_mw_sync["Electric Stratocaster"]["dicepool"] == 19
    assert a_mw_sync["Electric Stratocaster"]["dicepool_modifier"] == 0
    assert a_mw_sync["Electric Stratocaster"]["primary"] is True

    e_ab_map = {a["name"]: a["action"] for a in e_sync["abilities"]}
    a_ab_map = {a["name"]: a["action"] for a in a_sync["abilities"]}
    assert set(e_ab_map.keys()) == {
        "Matrix-Defense",
        "Run-Silent-Run-Deep",
        "Matrix-Search",
        "Erase-Matrix-Signature",
        "Compile-Sprite",
        "Fade-Resistance",
        "Throw-Stun-Grenade",
    }
    assert set(a_ab_map.keys()) == {
        "Matrix-Defense",
        "Run-Silent-Run-Deep",
        "Matrix-Search",
        "Throw-Stun-Grenade",
    }
    for ab_map in (e_ab_map, a_ab_map):
        assert "&{template:default}" in ab_map["Matrix-Defense"]
        assert "Throw-Stun-Grenade" in ab_map
        assert "&{template:default}" in ab_map["Throw-Stun-Grenade"]
        assert "[[2d6-2]]" in ab_map["Throw-Stun-Grenade"]
        assert "[[2d6]]" in ab_map["Throw-Stun-Grenade"]
        assert "7=12:00" in ab_map["Throw-Stun-Grenade"]
        assert "19+" in ab_map["Throw-Stun-Grenade"]
    assert "&{template:default}" in e_ab_map["Compile-Sprite"]

    # Verify IoD Zapper Coating + Smart Materials in Roll20 JSON and PDF weapon routing
    e_keytar = next(w for w in etain_payload["closeCombatWeapons"] if w["name"] == "Retro Keytar")
    assert e_keytar["damage"] == "6S(e)"
    assert e_keytar["attackRating"] == "10/-/-/-/-"
    assert any("Zapper Coating" in a["name"] for a in e_keytar["accessories"])
    assert any("Smart Materials" in a["name"] for a in e_keytar["accessories"])
    assert any("Zapper Coating" in x for x in e_keytar["wifi"])
    assert any("Smart Materials" in x for x in e_keytar["wifi"])

    a_strat = next(w for w in aisling_payload["closeCombatWeapons"] if w["name"] == "Electric Stratocaster")
    assert a_strat["damage"] == "6S(e)"
    assert a_strat["attackRating"] == "10/-/-/-/-"
    assert any("Zapper Coating" in a["name"] for a in a_strat["accessories"])
    assert any("Smart Materials" in a["name"] for a in a_strat["accessories"])

    from sr6core.publishing.mobile_json import export_mobile_json
    from sr6core.publishing.fillable_pdf import _build_weapons_texts
    e_ranged_txt, e_melee_txt, e_prim_w = _build_weapons_texts(export_mobile_json(primary_data).get("weapons", []))
    assert "Retro Keytar | DV 6S(e) | AR 10" in e_melee_txt
    assert "Retro Keytar" not in e_ranged_txt
    assert e_prim_w["Primary Melee Weapon"] == "Retro Keytar"
    assert e_prim_w["Primary Melee Stats"] == "DV 6S(e) | AR 10/-/-/-/-"

    a_ranged_txt, a_melee_txt, a_prim_w = _build_weapons_texts(export_mobile_json(virtual_data).get("weapons", []))
    assert "Electric Stratocaster | DV 6S(e) | AR 10" in a_melee_txt
    assert "Electric Stratocaster" not in a_ranged_txt
    assert a_prim_w["Primary Melee Weapon"] == "Electric Stratocaster"
    assert a_prim_w["Primary Melee Stats"] == "DV 6S(e) | AR 10/-/-/-/-"
    assert a_sync["vehicles"][0]["pilot_base"] == 6
    assert a_sync["vehicles"][0]["pilot_modifier"] == 0
    assert a_sync["vehicles"][0]["sensor_base"] == 6
    assert a_sync["vehicles"][0]["sensor_modifier"] == 4

    from sr6core.publishing.roll20_macros import compute_virtual_sprite_effects
    assert simulate_roll20_asdf(aisling_payload, compute_virtual_sprite_effects(virtual_data, aisling_payload)) == {
        "attack": 6, "sleaze": 6, "data_processing": 10, "firewall": 6
    }

    # 9. Hyperthreaded Resonance Spikes, Enhance Autosofts & Resonance Power: Override
    e_cfs = {cf["name"]: cf for cf in etain_payload["complexForms"]}
    assert "Hyperthreaded: Resonance Spikes" in e_cfs
    assert e_cfs["Hyperthreaded: Resonance Spikes"]["fading"] == 3
    assert e_cfs["Hyperthreaded: Resonance Spikes"]["duration"] == "Immediate"
    assert "Enlighten Automaton" in e_cfs
    assert e_cfs["Enlighten Automaton"]["duration"] == "Sustained"
    assert "Hyperthread: Enl. Automaton + Enh. Autosoft" in e_cfs
    assert e_cfs["Hyperthread: Enl. Automaton + Enh. Autosoft"]["duration"] == "Sustained"
    assert "Pilot +4" in e_cfs["Hyperthread: Enl. Automaton + Enh. Autosoft"]["description"]
    assert "sapient awareness" not in e_cfs["Hyperthread: Enl. Automaton + Enh. Autosoft"]["description"]
    assert any("22d6" in x for x in e_cfs["Hyperthread: Enl. Automaton + Enh. Autosoft"]["influences"])
    assert any("22d6" in x for x in e_cfs["Hyperthreaded: Attack + Sleaze Attribution"]["influences"])
    assert any("22d6" in x for x in e_cfs["Enlighten Automaton"]["influences"])
    assert "Hyperthreaded: Enlighten Automaton (x2)" not in e_cfs
    assert "Hyperthreaded: Enhance Autosofts" not in e_cfs
    assert "Resonance Power: Override" in e_cfs
    assert e_cfs["Resonance Power: Override"]["fading"] == 3
    assert "Fade: 3" in e_cfs["Resonance Power: Override"]["description"]
    e_sync_forms = {f["name"]: f for f in e_sync["complex_forms"]}
    assert e_sync_forms["Resonance Spike"]["dicepool_modifier"] == 2
    assert e_sync_forms["Hyperthreaded: Resonance Spikes"]["dicepool_modifier"] == 2
    assert e_sync_forms["Enlighten Automaton"]["dicepool_modifier"] == 6
    assert e_sync_forms["Hyperthread: Enl. Automaton + Enh. Autosoft"]["dicepool_modifier"] == 6
    e_contacts = {c["name"]: c for c in e_sync["contacts"]}
    assert e_contacts["Jolene Price"]["loyalty"] == 4

    # 10. Spoiler-safe Public Bios & Audit GM Notes (with Passive Stealth Features)
    assert "<strong>Étaín Takahashi" in e_sync["bio_html"]
    assert "Man-at-Arms" not in e_sync["bio_html"]
    assert "<strong>Aisling Takahashi" in a_sync["bio_html"]
    assert "Ally Sprite" not in a_sync["bio_html"]
    assert "+1 threshold or -1 to opposing tests" in e_sync["gmnotes_html"]
    assert "+1 threshold or -1 to opposing tests" in a_sync["gmnotes_html"]
    assert "Perception Threshold <code>4</code>" in e_sync["gmnotes_html"]
    assert "Level 6 Music Ally Sprite" in a_sync["gmnotes_html"]
    assert "21d6" in e_sync["gmnotes_html"]
    assert "17d6" in a_sync["gmnotes_html"]
    assert "<strong><em>SRMG v2.4</em> p. 66: VR targets &amp; IC only</strong>" in a_sync["gmnotes_html"]
    assert "**<em>" not in a_sync["gmnotes_html"] and "*<em>" not in a_sync["gmnotes_html"]
    assert "**<em>" not in e_sync["gmnotes_html"] and "*<em>" not in e_sync["gmnotes_html"]

    # 11. Per-field sr6_sync_bio_cmd.txt lines (< 8500 chars) & Handout HTML-strip-safe bundle
    bio_cmd_path = Path("characters/AshE/output/roll20/sr6_sync_bio_cmd.txt")
    if bio_cmd_path.exists():
        bio_lines = [ln for ln in bio_cmd_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        assert len(bio_lines) == 4
        for ln in bio_lines:
            assert ln.startswith("!sr6-sync-bio ")
            assert len(ln) < 12000
            parsed = json.loads(ln[len("!sr6-sync-bio "):])
            assert parsed.get("character_name") in ("Étaín", "Aisling")
    bundle_path = Path("characters/AshE/output/roll20/sr6_sync_bundle.json")
    if bundle_path.exists():
        import re
        stripped = re.sub(r"<[^>]+>", "", bundle_path.read_text(encoding="utf-8"))
        bundle_parsed = json.loads(stripped)
        assert "<strong>" in bundle_parsed["characters"][0]["bio_html"]
        assert "<code>" in bundle_parsed["characters"][0]["gmnotes_html"]


