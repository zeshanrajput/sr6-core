"""
Unit tests for metamagic cheatsheets, sourcebook acronym fixes, and card category disambiguation.
"""

import pytest
from sr6core.rules.source_explorer import resolve_book_file, BOOK_ACRONYMS
from sr6core.rules.cheatsheets import get_cheatsheet, list_cheatsheets
from sr6core.rules.cards import get_item_card


def test_sourcebook_acronyms_resolution():
    """Verify that all core acronyms resolve to valid files."""
    test_path, _ = resolve_book_file("sw")
    if test_path is None:
        pytest.skip("converted_md directory not present in test environment (skipping proprietary sourcebook resolution)")
    for code in ["sw", "dc", "fs", "cn", "pp", "crb", "hns", "bs", "6wc"]:
        path, label = resolve_book_file(code)
        assert path is not None, f"Failed to resolve code: {code}"
        assert path.exists(), f"Path does not exist: {path}"


def test_metamagic_cheatsheet_content():
    """Verify that metamagic cheatsheet is present, complete, and aliased."""
    meta = get_cheatsheet("metamagic")
    assert meta is not None
    assert "Initiation Karma Formula" in meta["content"]
    assert "Centering" in meta["content"]
    assert "Street Wyrd" in meta["content"]
    assert "Deadly Arts" in meta["content"]
    assert "Smooth Operations" in meta["content"]

    # Test aliases
    for alias in ["magic", "metamagics", "initiation", "initiations"]:
        sheet = get_cheatsheet(alias)
        assert sheet is not None
        assert sheet["title"] == meta["title"]


def test_card_metamagic_disambiguation():
    """Verify that card lookup properly distinguishes metamagic from qualities."""
    from sr6core.rules.db import RulesDB
    db = RulesDB()
    if db.conn.execute("SELECT COUNT(*) FROM rules").fetchone()[0] == 0:
        pytest.skip("Rules vault not compiled in SQLite (skipping card tests dependent on proprietary rules database)")

    # Charlatan metamagic from Smooth Operations
    meta_card = get_item_card("metamagic", "Charlatan")
    assert meta_card is not None
    assert "Smooth Operations" in meta_card["markdown"] or "prestidigitation" in meta_card["markdown"]

    # Charlatan quality from Sixth World Companion
    quality_card = get_item_card("quality", "Charlatan")
    assert quality_card is not None
    assert "Sixth World Companion" in quality_card["markdown"] or "Life Path" in quality_card["markdown"]


def test_card_street_wyrd_game_information_stitching():
    """Verify that Psychometry card contains both description and Game Information mechanics."""
    from sr6core.rules.db import RulesDB
    db = RulesDB()
    if db.conn.execute("SELECT COUNT(*) FROM rules").fetchone()[0] == 0:
        pytest.skip("Rules vault not compiled in SQLite (skipping card tests dependent on proprietary rules database)")

    card = get_item_card("metamagic", "Psychometry")
    assert card is not None
    assert "Game Information" in card["markdown"]
    assert "Astral + Intuition + Initiate Grade" in card["markdown"]


def test_srmg_acronym_resolution():
    """Verify that srmg and missionsguide resolve to Missions SR6 Guide."""
    test_path, _ = resolve_book_file("srmg")
    if test_path is None:
        pytest.skip("converted_md directory not present in test environment (skipping proprietary sourcebook resolution)")
    for code in ["srmg", "missionsguide", "srm", "missions"]:
        path, label = resolve_book_file(code)
        assert path is not None, f"Failed to resolve code: {code}"
        assert path.exists(), f"Path does not exist: {path}"
        assert "391504-Missions_SR6_Guide_v2_4.md" in str(path)


def test_rag_multi_rule_retrieval():
    """Verify that RAGEngine can retrieve multiple distinct rule chunks by ID."""
    from sr6core.rules.db import RulesDB
    db = RulesDB()
    if db.conn.execute("SELECT COUNT(*) FROM rules").fetchone()[0] == 0:
        pytest.skip("Rules vault not compiled in SQLite (skipping RAG tests dependent on proprietary rules database)")

    from sr6core.rag.engine import RAGEngine
    engine = RAGEngine()
    rule1 = engine.get_rule("SRMG-0138")
    rule2 = engine.get_rule("SW-0559")
    assert rule1 is not None
    assert "Why wouldn't I pay to have spells quickened on me?" in rule1["topic"]
    assert rule2 is not None
    assert "Immunity to Normal Weapons" in rule2["content"]


def test_book_acronyms_derived_from_file_map():
    """Every canonical FILE_MAP abbrev must exist in BOOK_ACRONYMS without drift."""
    from sr6core.sourcebooks import FILE_MAP, BOOK_ALIASES
    from sr6core.rules.source_explorer import BOOK_ACRONYM_CANDIDATES

    for filename, meta in FILE_MAP.items():
        code = meta["abbrev"].strip().lower().replace(" ", "").replace("_", "").replace("-", "")
        assert code in BOOK_ACRONYMS, f"Missing acronym '{code}' for {filename}"
        assert filename in BOOK_ACRONYM_CANDIDATES[code], f"{filename} missing from candidates for '{code}'"

    for spot_code in ("dea", "lasc", "ed", "sc", "dirt", "lacw", "qnl", "sota84", "crb", "srmg", "hns"):
        assert spot_code in BOOK_ACRONYMS

    for alias, filename in BOOK_ALIASES.items():
        assert filename in FILE_MAP, f"Alias '{alias}' points to unregistered file '{filename}'"


def test_resolve_book_file_supports_new_and_multi_variant_codes(tmp_path, monkeypatch):
    """Cloud-safe check that newly exposed and duplicate-abbrev codes resolve properly."""
    monkeypatch.setattr("sr6core.rules.source_explorer.get_converted_md_dir", lambda: tmp_path)

    dea_file = tmp_path / "Shadowrrun - Deus ex Arcana [Core Advanced Magical Rulebook].md"
    dea_file.write_text("# DEA\n", encoding="utf-8")
    qnl_ascii = tmp_path / "Shadowrun_CGL_Sixth_Edition_Quebec_The_Northern_Lily_OEF,_2026_06.md"
    qnl_ascii.write_text("# QNL\n", encoding="utf-8")
    sota_alt = tmp_path / "SR6E - State of the Art 2084.md"
    sota_alt.write_text("# SOTA84\n", encoding="utf-8")

    p_dea, label_dea = resolve_book_file("dea")
    assert p_dea == dea_file and label_dea == dea_file.name

    p_qnl, label_qnl = resolve_book_file("qnl")
    assert p_qnl == qnl_ascii and label_qnl == qnl_ascii.name

    p_sota, label_sota = resolve_book_file("sota84")
    assert p_sota == sota_alt and label_sota == sota_alt.name

    p_miss, err = resolve_book_file("nonexistent_book_xyz")
    assert p_miss is None and "Could not find book" in err
