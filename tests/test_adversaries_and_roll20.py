"""Tests for unified Adversary/Contact schema (migration 006), subset queries, and NPC Roll20 export."""

import sqlite3
from sr6core.character.model import AttributeBlock, NPCStatBlock, NPCWeaponEntry
from sr6core.migrations.runner import run_migrations
from sr6core.publishing.roll20_json import build_npc_roll20_payload, export_npc_roll20_json
from sr6core.rules.adversaries import (
    export_subset_to_roll20,
    query_adversaries,
    query_contacts,
    upsert_adversary,
    upsert_contact,
)
from sr6core.rules.adversary_audit import (
    SpotAuditDiscrepancy,
    SpotAuditReport,
    audit_batch,
    audit_npc_statblock,
    audit_roll20_overrides,
    select_spot_audit_sample,
    spot_audit_with_llm,
)


def _make_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    version = run_migrations(conn)
    assert version >= 6
    return conn


def test_migration_006_creates_ref_adversaries_and_enriches_contacts():
    conn = _make_db()
    tables = {
        r[0]
        for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }
    assert "ref_adversaries" in tables
    assert "ref_contacts" in tables

    contact_cols = {r[1] for r in conn.execute("PRAGMA table_info(ref_contacts)").fetchall()}
    for col in ("metatype", "bio", "gm_notes", "tags", "folder_path", "adversary_id", "statblock_json"):
        assert col in contact_cols


def test_subset_tagging_and_roll20_export():
    conn = _make_db()

    htr_heavy = NPCStatBlock(
        name="HTR Heavy (PR 7) - Troll",
        entity_kind="adversary",
        source_type="bestiary",
        season="2083",
        category="Corporate",
        location="New Orleans",
        folder_path=["Bestiary", "Corporate"],
        tags=["htr", "corporate"],
        metatype="Troll",
        professional_rating=7,
        attributes=AttributeBlock(body=7, agility=4, reaction=4, strength=6, willpower=4, logic=3, intuition=4, charisma=2),
        augmented_attributes={"agility": 6, "reaction": 6},
        essence=1.2,
        initiative="10 + 3D6",
        actions="A1,I4",
        defense_rating=17,
        skills={"Firearms": 9, "Close Combat": 7},
        specializations={"Firearms": "Automatics"},
        augmentations=["Wired Reflexes 2", "Dermal Plating 3"],
        gear=["Full body armor w/ helmet (+7)", "Commlink (Rating 4)"],
        weapons=[
            NPCWeaponEntry(
                name="Ares Alpha",
                skill="Firearms",
                dv="4P",
                modes="SA/BF/FA",
                attack_ratings="4/10/9/7/2",
            ),
            "Unarmed [Close Combat, DV 4P, AR 8/-/-/-/-]",
        ],
        source_ref="Bestiary 2083 p. 2",
    )

    corp_sec_2081 = NPCStatBlock(
        name="AA Corp Sec (PR3)",
        entity_kind="grunt",
        source_type="bestiary",
        season="2081",
        category="Corporate",
        location="Seattle",
        folder_path=["Bestiary", "Corporate"],
        metatype="Human",
        professional_rating=3,
        attributes=AttributeBlock(body=3, agility=3, reaction=3, strength=3, willpower=3, logic=2, intuition=3, charisma=2),
        defense_rating=6,
        skills={"Firearms": 3, "Close Combat": 5},
        gear=["Armor vest (+3, Social -1)"],
        weapons=["Defiance Super Shock [Firearms, DV 6S(e), SS, AR 10/6/-/-/-]"],
        source_ref="Bestiary 2081 p. 1",
    )

    mission_boss = NPCStatBlock(
        name="Jean-Luc Gantillon",
        entity_kind="mission_npc",
        source_type="cast_of_shadows",
        season="2083",
        mission_code="SRM 2083-04",
        location="New Orleans",
        folder_path=["Missions", "SRM 2083-04"],
        metatype="Elf",
        professional_rating=5,
        attributes=AttributeBlock(body=3, agility=5, reaction=4, strength=3, willpower=4, logic=4, intuition=5, charisma=6),
        magic=5,
        spells=["Stunbolt", "Improved Invisibility"],
        source_ref="SRM 2083-04",
    )

    crb_grunt = NPCStatBlock(
        name="Street Thug (PR1)",
        entity_kind="grunt",
        source_type="core_rulebook",
        season="CRB",
        category="Street",
        metatype="Human",
        professional_rating=1,
        source_ref="CRB p. 204",
    )

    for npc in (htr_heavy, corp_sec_2081, mission_boss, crb_grunt):
        upsert_adversary(conn, npc)

    upsert_contact(
        conn,
        {
            "id": "brynne_taggart_2081",
            "name": "Brynne Taggart",
            "connection": 4,
            "archetype": "Fixer",
            "region": "Seattle",
            "city": "Seattle",
            "season": "2081",
            "types": "Criminal, Street",
            "uses": "Getting jobs, fencing gear",
            "source": "SRMG v2.4",
            "metatype": "Human",
        },
    )

    # Subset 1: Only 2083 Bestiary
    res_2083_bestiary = query_adversaries(conn, source_types=["bestiary"], seasons=["2083"])
    assert [r.name for r in res_2083_bestiary] == ["HTR Heavy (PR 7) - Troll"]

    # Subset 2: Only Cast of Shadows
    res_cos = query_adversaries(conn, source_types=["cast_of_shadows"])
    assert [r.name for r in res_cos] == ["Jean-Luc Gantillon"]

    # Subset 3: Only Core Rulebook
    res_crb = query_adversaries(conn, source_types=["core_rulebook"])
    assert [r.name for r in res_crb] == ["Street Thug (PR1)"]

    # Subset 4: Roll20 bundle for 2083 table (2083 Bestiary + 2081 Contacts)
    bundle = export_subset_to_roll20(
        conn,
        source_types=["bestiary"],
        seasons=["2083"],
        include_contacts=True,
        contact_seasons=["2081"],
    )
    names = {item["name"] for item in bundle}
    assert "HTR Heavy (PR 7) - Troll" in names
    assert "Brynne Taggart" in names
    assert "AA Corp Sec (PR3)" not in names
    assert "Street Thug (PR1)" not in names

    # Verify Roll20 Genesis JSON structure on HTR Heavy
    payload = build_npc_roll20_payload(htr_heavy)
    assert payload["metaType"] == "Troll"
    agi = next(a for a in payload["attributes"] if a["id"] == "AGILITY")
    assert agi["points"] == 4 and agi["modifiedValue"] == 6
    assert len(payload["longRangeWeapons"]) == 1
    assert payload["longRangeWeapons"][0]["name"] == "Ares Alpha"
    assert len(payload["closeCombatWeapons"]) == 1
    assert len(payload["armors"]) == 1 and payload["armors"][0]["rating"] == 7
    assert "PR 7" in payload["notes"]
    assert '"metaType": "Troll"' in export_npc_roll20_json(htr_heavy)


def test_tier1_deterministic_audit_clean_and_buggy_npcs():
    clean_npc = NPCStatBlock(
        name="AA Corp Sec (PR3)",
        entity_kind="grunt",
        source_type="bestiary",
        season="2081",
        category="Corporate",
        folder_path=["Bestiary", "Corporate"],
        metatype="Human",
        professional_rating=3,
        attributes=AttributeBlock(body=3, agility=3, reaction=3, strength=3, willpower=3, logic=2, intuition=3, charisma=2),
        essence=6.0,
        initiative="6 + 1D6",
        defense_rating=6,
        condition_monitor={"physical": 10, "stun": 10},
        skills={"Firearms": 3, "Close Combat": 5, "Perception": 4},
        weapons=["Defiance Super Shock [Firearms, DV 6S(e), SS, AR 10/6/-/-/-]"],
    )
    res_clean = audit_npc_statblock(clean_npc)
    assert res_clean.passed is True
    assert res_clean.issues == []

    buggy_npc = NPCStatBlock(
        name="Corrupted Mage",
        entity_kind="adversary",
        source_type="bestiary",
        season="2083",
        folder_path=["Bestiary", "Magic"],
        attributes=AttributeBlock(body=5, agility=3, reaction=4, strength=3, willpower=5, logic=4, intuition=4, charisma=3),
        essence=6.0,  # Bug: has augmentations below
        magic=0,  # Error: has spells below
        initiative="6 + 1D6",  # Warning: REA 4 + INT 4 = 8 != 6
        defense_rating=3,  # Warning: DR 3 < Body 5
        condition_monitor={"physical": 9, "stun": 11},  # Warning: 8 + ceil(5/2) = 11 > 9
        skills={"Fireams": 4},  # Warning: OCR typo
        augmentations=["Datajack"],
        spells=["Manabolt"],
    )
    res_buggy = audit_npc_statblock(buggy_npc)
    assert res_buggy.passed is False
    fields = {i.field for i in res_buggy.issues}
    assert "magic" in fields
    assert "essence" in fields
    assert "initiative" in fields
    assert "defense_rating" in fields
    assert "condition_monitor.physical" in fields
    assert "skills.Fireams" in fields


def test_tier2_batch_audit_and_tier3_llm_spot_audit_mock():
    base_attrs = AttributeBlock(body=3, agility=3, reaction=3, strength=3, willpower=3, logic=3, intuition=3, charisma=3)
    npc_a = NPCStatBlock(name="Corp Guard", source_type="bestiary", season="2081", folder_path=["Bestiary", "Corp"], attributes=base_attrs)
    npc_dup = NPCStatBlock(name="Corp Guard", source_type="bestiary", season="2081", folder_path=["Bestiary", "Corp"], attributes=base_attrs)
    npc_flagged = NPCStatBlock(
        name="Broken Adept",
        source_type="bestiary",
        season="2083",
        folder_path=["Bestiary", "Magic"],
        magic=0,
        adept_powers=["Improved Reflexes 2"],
    )

    batch = audit_batch([npc_a, npc_dup, npc_flagged], expected_min_count=5)
    assert batch["passed"] is False
    batch_fields = {i.field for i in batch["batch_issues"]}
    assert "batch.count" in batch_fields
    assert "batch.duplicates" in batch_fields

    # Smart sampler always includes flagged entries first
    sample = select_spot_audit_sample([npc_a, npc_dup, npc_flagged], sample_rate=0.1, min_sample=2, seed=1)
    assert sample[0].name == "Broken Adept"
    assert len(sample) == 2

    # Mock Gemini client for offline deterministic Tier 3 verification
    class _FakeResp:
        text = SpotAuditReport(
            name="Broken Adept",
            passed=False,
            confidence=0.98,
            discrepancies=[
                SpotAuditDiscrepancy(
                    field="magic",
                    severity="error",
                    expected_from_source="6",
                    extracted_value="0",
                    explanation="Source table lists Magic 6.",
                )
            ],
        ).model_dump_json()

    class _FakeModels:
        def generate_content(self, **kwargs):
            return _FakeResp()

    class _FakeClient:
        models = _FakeModels()

    report = spot_audit_with_llm(npc_flagged, "Broken Adept | B 3 A 5 ... M 6 | Powers: Improved Reflexes 2", client=_FakeClient())
    assert report.passed is False
    assert report.discrepancies[0].field == "magic"
    assert report.discrepancies[0].expected_from_source == "6"


def test_roll20_overrides_ci_bounds_catches_concatenation_and_mismatches():
    # Clean HTR Heavy overrides pass with 0 issues
    clean = {
        "sheet_type": "grunt",
        "stats_toggle": "0",
        "defense_rating": "20",
        "initiative_dice": "3",
        "initiative_dice_mod": "2",
        "weapon_pools": {"stun baton": "14", "ares antioch-2": "14"},
    }
    assert audit_roll20_overrides("HTR Heavy [PR 7] - Troll", clean) == []

    # Catch JS string concat DR='107', ')' in name, initiative_dice_mod mismatch, doubled weapon pool
    broken = {
        "sheet_type": "grunt",
        "defense_rating": "107",
        "initiative_dice": "3",
        "initiative_dice_mod": "0",
        "weapon_pools": {"stun baton": "42"},
    }
    issues = audit_roll20_overrides("HTR Heavy (PR 7) - Troll", broken)
    fields = {i.field for i in issues}
    assert "name" in fields
    assert "defense_rating" in fields
    assert "initiative_dice_mod" in fields
    assert "weapon_pools.stun baton" in fields
