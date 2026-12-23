"""Unit tests for Phase 4 deterministic session, plan-promotion, finalize, and MeFeed ops."""

from __future__ import annotations

from pathlib import Path

import pytest

from sr6core.character.plan_promoter import promote_plan_item
from sr6core.character.session_logger import log_session_entry
from sr6core.narrative.finalize import finalize_chapter
from sr6core.narrative.mefeed import add_mefeed_post


def test_session_logger_duplicate_guard_and_2srm_rent(tmp_path: Path):
    log = tmp_path / "character_log.qmd"
    log.write_text(
        '# Career Log\n\n`{python} mission("SRM.2081.01", date="2026-08-01", karma=7, nuyen=9000)`\n',
        encoding="utf-8",
    )

    # Duplicate mission must be rejected
    with pytest.raises(ValueError, match="already logged"):
        log_session_entry("test", "SRM 2081-01", karma=7, nuyen=9000, log_path_override=log)

    # 2nd SRM triggers bi-monthly lifestyle rent payment
    res = log_session_entry(
        "test", "SRM 2081-02", karma=8, nuyen=10000, gm="GM Test", favors="Brynne Taggart:+2",
        log_path_override=log,
    )
    assert res["rent_due"] is True
    assert res["srm_number"] == 2
    txt = log.read_text(encoding="utf-8")
    assert 'mission("SRM.2081.02"' in txt
    assert 'lifestyle("Low", cost=2000)' in txt
    assert 'contact("Brynne Taggart", fp=2)' in txt


def test_plan_promoter_moves_item_and_flags_hardware(tmp_path: Path):
    plan = tmp_path / "mechanical_plan.md"
    purchases = tmp_path / "character_purchases.qmd"
    plan.write_text(
        "| Priority | Target Upgrade | Cost |\n"
        "| :---: | :--- | :---: |\n"
        "| **N1** | **Smart Tires (2x)** | ¥1,200 |\n"
        "| **K1** | **Spell: Stunball** | 5 Karma |\n",
        encoding="utf-8",
    )
    purchases.write_text("# Purchases\n\n", encoding="utf-8")

    res = promote_plan_item(
        "test", "Smart Tires", plan_path_override=plan, purchases_path_override=purchases
    )
    assert res["visual_anchor_check"] is True
    assert res["cost"] == 1200
    assert res["resource"] == "Nuyen"
    assert "Smart Tires" not in plan.read_text(encoding="utf-8")
    assert "inc('Nuyen', -1200)" in purchases.read_text(encoding="utf-8")


def test_mefeed_add_inserts_reverse_chronologically_after_pinned(tmp_path: Path):
    mf = tmp_path / "mefeed.qmd"
    mf.write_text(
        "# @AshE_Official\n\n"
        "## 📌 Pinned: Indigo & Gold\n\nTracklist table\n\n---\n\n"
        "## Older Post\n\nOld body\n",
        encoding="utf-8",
    )
    add_mefeed_post(
        "AshE", "Newest Single Drop", date_label="2081-12-23", mission="Post-SRM 2081-10",
        audio_src="../media/newest.m4a", body="Live from Seattle.", mefeed_path_override=mf,
    )
    content = mf.read_text(encoding="utf-8")
    assert content.index("📌 Pinned") < content.index("Newest Single Drop") < content.index("Older Post")
    assert '<audio controls preload="metadata" src="../media/newest.m4a"></audio>' in content


def test_story_finalize_dry_run(tmp_path: Path):
    ch = tmp_path / "01_test.md"
    ch.write_text(
        "The rain tapped across the metal awning outside the noodle stall. "
        "She checked the latch on the courier case and slid it beneath the counter. "
        "Steam drifted past the ceramic bowl while the streetcar bell echoed down the block.\n",
        encoding="utf-8",
    )
    res = finalize_chapter(ch, char_id="reiko", dry_run=True)
    assert res["dry_run"] is True
    assert res["word_count"] > 20
