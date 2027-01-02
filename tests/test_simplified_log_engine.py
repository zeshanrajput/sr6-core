"""
Test suite for the simplified SR6 Quarto Character Log Engine.
Validates mission registry lookups, master contact resolution, dynamic mission rewards,
convenience tabletop helpers (lifestyle, work_for_the_people, bribe), database-driven
advancements (learn_complex_form, learn_spell), and character portfolio totals.
"""

import pytest
from sr6core.character.contacts import (
    get_contact,
    is_canonical_contact,
    parse_contact_types,
    infer_contact_types,
    search_contacts,
    format_contacts_table,
)
from sr6core.character.missions import get_mission, normalize_mission_code
from sr6core.character.ledger import (
    reset_log_state,
    init_character,
    mission,
    contact,
    work_for_the_people,
    work_for_the_man,
    bribe,
    lifestyle,
    learn_complex_form,
    learn_spell,
    add_sprite,
    add_spirit,
    deregister_sprite,
    disrupt_sprite,
    expend_sprite_tasks,
    deregister_spirit,
    disrupt_spirit,
    expend_spirit_tasks,
    get_active_sprites,
    get_active_spirits,
    get_log_totals,
    _GLOBAL_LOG_STATE,
)


def test_mission_registry_and_normalization():
    assert normalize_mission_code("SRM 2081-01") == "SRM.2081.01"
    assert normalize_mission_code("SRM.2081.01") == "SRM.2081.01"
    assert normalize_mission_code("CMP 2083-02") == "CMP.2083.02"
    assert normalize_mission_code("SMH 2083-01") == "SMH.2083.01"

    m = get_mission("SRM.2081.01")
    assert m is not None
    assert m["title"] == "Death of a Fixer"
    assert m["season"] == "2081"
    assert m["region"] == "SEA"
    assert m["type"] == "SRM"

    m2 = get_mission("SRM 2083-14")
    assert m2 is not None
    assert m2["title"] == "Deepest Roots"
    assert m2["region"] == "NOLA"


def test_contact_master_registry():
    c = get_contact("Brynne Taggart")
    assert c is not None
    assert c["connection"] == 4
    assert c["canonical"] is True
    assert c["region"] == "SEA"
    assert "Fixer" in c["job"]

    c2 = get_contact("Roanoke")
    assert c2 is not None
    assert c2["connection"] == 3
    assert c2["canonical"] is True
    assert c2["region"] == "NOLA"

    assert is_canonical_contact("Brynne Taggart") is True
    assert is_canonical_contact("Nonexistent NPC") is False

    # Check contact types
    assert "Criminal" in c["types"]
    assert "Street" in c["types"]
    assert c["types_str"] == "Criminal, Street"
    assert "Criminal" in c2["types"]
    assert "Matrix" in c2["types"]


def test_mission_helper_evaluation():
    reset_log_state()
    out = mission(
        "SRM.2081.01",
        karma=6,
        nuyen=8000,
        rep={"Seattle": 1},
        bribe=1000,
        expenses=500,
        difficulty="Normal",
        gm="Kira Capalu",
    )

    assert "SRM.2081.01" in out
    assert "Death of a Fixer" in out
    assert _GLOBAL_LOG_STATE["Karma"] == 6
    assert _GLOBAL_LOG_STATE["Lifetime_Karma"] == 6
    # Liquid nuyen: 8000 - 1000 - 500 = 6500
    assert _GLOBAL_LOG_STATE["Nuyen"] == 6500
    # Gross lifetime nuyen: 8000
    assert _GLOBAL_LOG_STATE["Lifetime_Nuyen"] == 8000
    assert _GLOBAL_LOG_STATE["Reputation"]["Seattle"] == 1
    assert len(_GLOBAL_LOG_STATE["Session_Logs"]) == 1
    assert "SRM.2081.01 | Death of a Fixer" in _GLOBAL_LOG_STATE["Session_Logs"][0]["title"]


def test_tabletop_helpers():
    reset_log_state()
    _GLOBAL_LOG_STATE["Karma"] = 10
    _GLOBAL_LOG_STATE["Lifetime_Karma"] = 10
    _GLOBAL_LOG_STATE["Nuyen"] = 10000
    _GLOBAL_LOG_STATE["Lifetime_Nuyen"] = 10000
    _GLOBAL_LOG_STATE["Heat"] = 2

    # Work for the people (unfunded: 2,000 Nuyen -> 1 Karma)
    wftp = work_for_the_people()
    assert "+1 Karma" in wftp
    assert _GLOBAL_LOG_STATE["Karma"] == 11
    assert _GLOBAL_LOG_STATE["Lifetime_Karma"] == 11
    assert _GLOBAL_LOG_STATE["Nuyen"] == 8000

    # Work for the people (funded / Hooder edge)
    wftp_funded = work_for_the_people(funded=True)
    assert "Funded" in wftp_funded
    assert _GLOBAL_LOG_STATE["Karma"] == 12
    assert _GLOBAL_LOG_STATE["Nuyen"] == 8000

    # Work for the man (1 Karma -> 2,000 Nuyen)
    wftm = work_for_the_man()
    assert "+2,000" in wftm
    assert _GLOBAL_LOG_STATE["Karma"] == 11
    assert _GLOBAL_LOG_STATE["Nuyen"] == 10000

    # Bribe to reduce heat
    b_out = bribe(amount=2000, heat_reduced=1)
    assert "Bribe" in b_out
    assert _GLOBAL_LOG_STATE["Nuyen"] == 8000
    assert _GLOBAL_LOG_STATE["Heat"] == 1

    # Lifestyle payment (Middle default is 5,000¥: 8,000 - 5,000 = 3,000¥)
    ls_out = lifestyle("Middle")
    assert "Middle" in ls_out
    assert _GLOBAL_LOG_STATE["Nuyen"] == 3000


def test_database_driven_advancement():
    reset_log_state()
    _GLOBAL_LOG_STATE["Karma"] = 20

    # Learn complex form from ref_complex_forms
    cf_out = learn_complex_form("Resonance Wires")
    assert "Resonance Wires" in cf_out
    assert _GLOBAL_LOG_STATE["Karma"] == 15
    assert any(cf["name"] == "Resonance Wires" for cf in _GLOBAL_LOG_STATE["Complex_Forms"])

    # Learn spell from ref_spells
    sp_out = learn_spell("Heal")
    assert "Heal" in sp_out
    assert _GLOBAL_LOG_STATE["Karma"] == 10
    assert any(sp["name"] == "Heal" for sp in _GLOBAL_LOG_STATE["Spells"])


def test_simplified_sprites_and_spirits():
    reset_log_state()
    sp_out = add_sprite("Modular", level=7, count=2)
    assert "Modular" in sp_out
    assert "Rating 7" in sp_out
    assert len(_GLOBAL_LOG_STATE["Sprites"]) == 2

    spirit_out = add_spirit("Fire", force=6, tasks=3, count=1)
    assert "Spirit of Fire" in spirit_out
    assert "Force 6" in spirit_out
    assert len(_GLOBAL_LOG_STATE["Spirits"]) == 1

    # Test task expenditure and automatic deregistration when tasks reach zero
    add_sprite("Machine", level=8, name="Ouro", tasks=3)
    active_sp = get_active_sprites()
    assert any(s["name"] == "Ouro" for s in active_sp)

    exp_msg = expend_sprite_tasks("Ouro", 1, reason="Test task")
    assert "2/3 tasks remaining" in exp_msg
    active_sp = get_active_sprites()
    assert any(s["name"] == "Ouro" for s in active_sp)

    # Expend remaining 2 tasks -> reaches zero, automatically de-registers
    exp_msg2 = expend_sprite_tasks("Ouro", 2, reason="Finished tasks")
    assert "De-registered" in exp_msg2
    active_sp = get_active_sprites()
    assert not any(s["name"] == "Ouro" for s in active_sp)

    # Test disruption in combat
    add_sprite("Modular", level=8, name="Cleo", tasks=3)
    assert any(s["name"] == "Cleo" for s in get_active_sprites())
    dis_msg = disrupt_sprite("Cleo", reason="Knocked offline by combat drones")
    assert "Disrupted" in dis_msg
    assert not any(s["name"] == "Cleo" for s in get_active_sprites())

    # Re-registering Cleo adds fresh active sprite
    add_sprite("Modular", level=8, name="Cleo", tasks=3)
    active_cleos = [s for s in get_active_sprites() if s["name"] == "Cleo"]
    assert len(active_cleos) == 1
    assert active_cleos[0]["status"] == "Active"

    # Test spirit disruption
    dis_spirit = disrupt_spirit("Spirit of Fire", reason="Banished in astral clash")
    assert "Disrupted" in dis_spirit
    assert len(get_active_spirits()) == 0


def test_character_portfolio_consistency():
    """
    Verifies that dynamic Markdown Trio evaluations match compiled master dossiers
    across all character portfolios, ensuring single-source-of-truth invariants.
    """
    from sr6core.character.manager import CharacterManager

    cm = CharacterManager()
    for char_id in ["reiko", "velvet", "venn"]:
        repo_dir = cm.get_character_repo_dir(char_id)
        totals = get_log_totals(repo_dir)
        master = cm.get_character_data(char_id)
        assert master is not None, f"Character data for {char_id} not found"

        identity = master.get("identity", {})
        # Verify master YAML matches dynamic Markdown Trio evaluation
        assert totals["Karma"] == identity.get("karma"), f"Karma mismatch for {char_id}: {totals['Karma']} != {identity.get('karma')}"
        assert totals["Lifetime_Karma"] == identity.get("lifetime_karma"), f"Lifetime Karma mismatch for {char_id}"
        assert totals["Nuyen"] == identity.get("nuyen"), f"Nuyen mismatch for {char_id}: {totals['Nuyen']} != {identity.get('nuyen')}"
        assert totals["Lifetime_Nuyen"] == identity.get("lifetime_nuyen"), f"Lifetime Nuyen mismatch for {char_id}"

        # Core physical tabletop invariants
        assert totals["Karma"] >= 0, f"Negative Karma detected on {char_id}"
        assert totals["Lifetime_Karma"] >= totals["Karma"], f"Lifetime Karma < Current Karma on {char_id}"
        assert totals["Nuyen"] >= 0, f"Negative Nuyen detected on {char_id}"
        assert totals["Lifetime_Nuyen"] >= totals["Nuyen"], f"Lifetime Nuyen < Current Nuyen on {char_id}"



def test_contact_types_and_search():
    # 1. Test parse_contact_types
    assert parse_contact_types("Criminal, Street") == ["Criminal", "Street"]
    assert parse_contact_types(["Corporate", "Magic"]) == ["Corporate", "Magic"]
    assert parse_contact_types("Types: Matrix, Criminal.") == ["Matrix", "Criminal"]
    assert parse_contact_types(None) == []

    # 2. Test infer_contact_types
    assert "Criminal" in infer_contact_types(job="Vory Borjevik")
    assert "Matrix" in infer_contact_types(job="Penose Spider")
    assert "Corporate" in infer_contact_types(job="Saeder-Krupp Johnson")

    # 3. Test global registry search by region & type
    sea_matrix = search_contacts(contact_type="Matrix", region="SEA")
    assert len(sea_matrix) >= 2
    names = [c["name"] for c in sea_matrix]
    assert "MacCallister" in names
    assert "Eddie Wei" in names

    # 4. Test character scoped search
    reiko_matrix = search_contacts(char_id="reiko", contact_type="Matrix")
    assert len(reiko_matrix) >= 5
    reiko_matrix_names = [c["name"] for c in reiko_matrix]
    assert "Claudette Laurier" in reiko_matrix_names
    assert "Roanoke" in reiko_matrix_names
    assert "Eddie Wei" in reiko_matrix_names

    # 5. Test character scoped search with region filter
    reiko_nola_matrix = search_contacts(char_id="reiko", region="NOLA", contact_type="Matrix")
    assert len(reiko_nola_matrix) >= 3
    assert all(c["region"] == "NOLA" for c in reiko_nola_matrix)

    # 6. Test markdown table formatting
    table = format_contacts_table(reiko_nola_matrix, title="Reiko NOLA Matrix Contacts")
    assert "### Reiko NOLA Matrix Contacts" in table
    assert "| Contact Name | Conn |" in table
    assert "Claudette Laurier" in table


def test_unified_contacts_registry_and_nondestructive_sqlite_upsert(tmp_path):
    import sqlite3
    from sr6core.character.contacts import CANONICAL_CONTACTS
    from sr6core.srm_contacts import (
        OFFICIAL_SRM_CONTACTS,
        get_official_srm_contact,
        populate_srm_contacts_table,
    )

    assert len(OFFICIAL_SRM_CONTACTS) == 36
    assert len(CANONICAL_CONTACTS) >= 42

    for name in (
        "Julian Müntefering",
        "Julian Muntefering",
        "Vincent Grisome",
        "Becky 99",
        "Kenji Sato",
    ):
        resolved = get_contact(name)
        assert resolved is not None, f"Expected contact '{name}' to resolve"
        assert resolved.get("canonical") is True

    offline = get_official_srm_contact("Brynne Taggart", db_path=str(tmp_path / "nonexistent.db"))
    assert offline is not None
    assert offline["connection"] == 4

    tmp_db = tmp_path / "contacts_test.db"
    assert populate_srm_contacts_table(str(tmp_db)) == 36
    conn = sqlite3.connect(str(tmp_db))
    conn.execute("ALTER TABLE ref_contacts ADD COLUMN bio TEXT")
    conn.execute("UPDATE ref_contacts SET bio = 'Enriched Cast Bio' WHERE id = 'brynne_taggart'")
    conn.commit()
    conn.close()

    assert populate_srm_contacts_table(str(tmp_db)) == 36
    conn = sqlite3.connect(str(tmp_db))
    row = conn.execute("SELECT bio FROM ref_contacts WHERE id = 'brynne_taggart'").fetchone()
    conn.close()
    assert row is not None and row[0] == "Enriched Cast Bio"


def test_three_tier_npc_schema_and_connection_locking():
    from sr6core.character.contacts import is_connection_locked

    # Tier 1: SRMG Canon (connection locked)
    piper = get_contact("Piper")
    assert piper is not None
    assert piper["tier"] == "srmg_canon"
    assert piper["ip_owner"] == "publisher"
    assert is_connection_locked("Piper") is True
    assert is_connection_locked("Brynne Taggart") is True

    # Tier 2: Mission-Briefing Canon (canonical=True, connection raisable)
    teddy = get_contact("Teddy Chin")
    assert teddy is not None
    assert teddy["canonical"] is True
    assert teddy["tier"] == "mission_canon"
    assert teddy["ip_owner"] == "publisher"
    assert is_connection_locked("Teddy Chin") is False
    assert is_connection_locked("Alexander Sloane") is False

    # Tier 3: Non-Canon / GM-Gifted printed module NPCs (connection raisable, publisher IP)
    for npc_name in ("SegFault", "M0dem & Rout3r"):
        npc = get_contact(npc_name)
        assert npc is not None
        assert npc["canonical"] is False
        assert npc["tier"] == "non_canon"
        assert npc["ip_owner"] == "publisher"
        assert is_connection_locked(npc_name) is False

    # Narrative-only original NPC is not a mechanical contact
    assert get_contact("Janie") is None

    # Double-quoted nickname resolution, Shiko Tier 2 canon, and River People publisher IP
    ayanda = get_contact('Ayanda "Shieldbearer" Mahlangu')
    assert ayanda is not None
    assert ayanda["ip_owner"] == "publisher"

    shiko = get_contact("Shiko")
    assert shiko is not None
    assert shiko["tier"] == "mission_canon"
    assert shiko["canonical"] is True
    assert shiko["ip_owner"] == "publisher"
    assert is_connection_locked("Shiko") is False

    river_people = get_contact("River People")
    assert river_people is not None
    assert river_people["ip_owner"] == "publisher"
    assert river_people["connection"] == 7

    # Ledger enforcement: Tier 1 stays locked; Tier 2 and Tier 3 can raise Connection
    reset_log_state()
    contact("Piper", connection=2, loyalty=1)
    contact("Piper", connection=5)
    assert _GLOBAL_LOG_STATE["Contacts"]["Piper"]["connection"] == 2

    contact("Teddy Chin", connection=4, loyalty=1)
    contact("Teddy Chin", connection=5)
    assert _GLOBAL_LOG_STATE["Contacts"]["Teddy Chin"]["connection"] == 5

    contact("SegFault", connection=2, loyalty=2)
    contact("SegFault", connection=3)
    assert _GLOBAL_LOG_STATE["Contacts"]["SegFault"]["connection"] == 3


def test_init_character_data_driven_baselines(tmp_path):
    """Verify init_character and get_log_totals rely solely on CHARGEN_BASELINES/state."""
    # Standalone cyber_monad loads baseline Nuyen, Karma, and Nanite_Volume
    reset_log_state()
    init_character("cyber_monad")
    assert _GLOBAL_LOG_STATE["Nuyen"] == 570
    assert _GLOBAL_LOG_STATE["Lifetime_Nuyen"] == 570
    assert _GLOBAL_LOG_STATE["Karma"] == 3
    assert _GLOBAL_LOG_STATE["Lifetime_Karma"] == 3
    assert _GLOBAL_LOG_STATE["Nanite_Volume"] == 6

    # Trio evaluation preserves pre-existing non-zero balances for cyber_monad too
    reset_log_state()
    _GLOBAL_LOG_STATE["Nuyen"] = 2500
    _GLOBAL_LOG_STATE["Lifetime_Nuyen"] = 2500
    _GLOBAL_LOG_STATE["Karma"] = 7
    _GLOBAL_LOG_STATE["Lifetime_Karma"] = 7
    init_character("cyber_monad")
    assert _GLOBAL_LOG_STATE["Nuyen"] == 2500
    assert _GLOBAL_LOG_STATE["Lifetime_Nuyen"] == 2500
    assert _GLOBAL_LOG_STATE["Karma"] == 7
    assert _GLOBAL_LOG_STATE["Lifetime_Karma"] == 7
    assert _GLOBAL_LOG_STATE["Nanite_Volume"] == 6

    # Pilot-AI venn loads updated 2760¥ baseline and stays isolated from Nanite_Volume
    reset_log_state()
    init_character("venn")
    assert _GLOBAL_LOG_STATE["Nuyen"] == 2760
    assert _GLOBAL_LOG_STATE["Karma"] == 4
    assert _GLOBAL_LOG_STATE["Resonance"] == 6
    assert _GLOBAL_LOG_STATE["Submersion_Grade"] == 2
    assert _GLOBAL_LOG_STATE["Nanite_Volume"] == 0

    # Unknown character ID defaults cleanly to zeroes
    reset_log_state()
    init_character("unknown_proto")
    assert _GLOBAL_LOG_STATE["Nuyen"] == 0
    assert _GLOBAL_LOG_STATE["Karma"] == 0
    assert _GLOBAL_LOG_STATE["Nanite_Volume"] == 0

    # get_log_totals populates Nanite_Volume via init_character(CHARGEN_BASELINES), not fallback
    monad_log = tmp_path / "character_log.qmd"
    monad_log.write_text(
        "```{python}\ninit_character('cyber_monad')\n```\n",
        encoding="utf-8",
    )
    totals = get_log_totals(str(monad_log))
    assert totals["Nanite_Volume"] == 6
    assert totals["Nuyen"] == 570
    assert totals["Karma"] == 3

    no_nv_log = tmp_path / "no_nv_log.qmd"
    no_nv_log.write_text(
        "```{python}\nstate['Character'] = 'cyber_monad'\nstate.pop('Nanite_Volume', None)\n```\n",
        encoding="utf-8",
    )
    totals_no_nv = get_log_totals(str(no_nv_log))
    assert totals_no_nv["Nanite_Volume"] == 0

