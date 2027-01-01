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
    assert "---\n\n## Older Post" in content
    assert "---\n\n\n## Older Post" not in content


def test_mefeed_add_image_still_byline_and_body_file(tmp_path: Path):
    mf = tmp_path / "mefeed.qmd"
    body_path = tmp_path / "post_body.md"
    original = (
        "# @AshE_Official\n\n"
        "## 📌 Pinned: Indigo & Gold\n\nTracklist table\n\n---\n\n"
        "## Older Post\n\nOld body\n"
    )
    mf.write_text(original, encoding="utf-8")
    body_path.write_text(
        '```{=html}\n<div class="replies"><strong>@Fan</strong> Great take!</div>\n```\n',
        encoding="utf-8",
    )

    dry = add_mefeed_post(
        "AshE",
        "2:00 AM Behind the Glass",
        posted_by="`@AshE_Official`",
        meta_line="Seattle Local Grid\n#StudioHours",
        image_src="../images/bare_hands_studio_still.webp",
        image_alt="Aisling singing\n[vocal booth]",
        image_width="85%",
        body_file=body_path,
        dry_run=True,
        mefeed_path_override=mf,
    )
    assert dry["dry_run"] is True
    assert mf.read_text(encoding="utf-8") == original

    res = add_mefeed_post(
        "AshE",
        "2:00 AM Behind the Glass",
        posted_by="`@AshE_Official`",
        meta_line="Seattle Local Grid\n#StudioHours",
        image_src="../images/bare_hands_studio_still.webp",
        image_alt="Aisling singing\n[vocal booth]",
        image_width="85%",
        body_file=body_path,
        mefeed_path_override=mf,
    )
    assert res["image_src"] == "../images/bare_hands_studio_still.webp"
    content = mf.read_text(encoding="utf-8")
    assert "> **Posted by `@AshE_Official`** · *Seattle Local Grid #StudioHours*" in content
    assert '![Aisling singing (vocal booth)](../images/bare_hands_studio_still.webp){width="85%"}' in content
    assert '<div class="replies"><strong>@Fan</strong> Great take!</div>' in content
    assert "---\n\n## Older Post" in content
    assert "---\n\n\n## Older Post" not in content


def test_mefeed_add_validates_inputs_and_escapes_html(tmp_path: Path):
    mf = tmp_path / "mefeed.qmd"
    body_path = tmp_path / "body.md"
    mf.write_text("# Feed\n\n## Older\n\nText\n", encoding="utf-8")
    body_path.write_text("From file", encoding="utf-8")

    with pytest.raises(ValueError, match="not both"):
        add_mefeed_post("AshE", "Conflict", body="Inline", body_file=body_path, mefeed_path_override=mf)

    with pytest.raises(ValueError, match="require image_src"):
        add_mefeed_post("AshE", "Orphan Alt", image_alt="Some alt", mefeed_path_override=mf)

    with pytest.raises(ValueError, match=r"\.webp"):
        add_mefeed_post("AshE", "Bad Img", image_src="../images/raw.png", mefeed_path_override=mf)

    with pytest.raises(ValueError, match=r"\.webp"):
        add_mefeed_post(
            "AshE", "Bad Poster", video_src="../media/mv.mp4", poster_src="../images/p.jpg",
            mefeed_path_override=mf,
        )

    with pytest.raises(ValueError, match="Invalid image width"):
        add_mefeed_post(
            "AshE", "Bad Width", image_src="../images/ok.webp", image_width='85%" onclick="x',
            mefeed_path_override=mf,
        )

    res = add_mefeed_post(
        "AshE",
        "Escaped Media",
        image_src="https://example.com/still.png?w=800&h=450",
        video_src='../media/a"b&c.mp4',
        poster_src="https://example.com/poster.jpg?v=1&x=2",
        audio_src="../media/track.m4a?dl=1&raw=1",
        mefeed_path_override=mf,
    )
    block = res["post_block"]
    assert "![Escaped Media](https://example.com/still.png?w=800&h=450)" in block
    assert 'src="../media/a&quot;b&amp;c.mp4"' in block
    assert 'poster="https://example.com/poster.jpg?v=1&amp;x=2"' in block
    assert 'src="../media/track.m4a?dl=1&amp;raw=1"' in block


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


def test_mefeed_album_syntax_and_tagging(tmp_path: Path):
    from sr6core.publishing.site_compiler import _compile_mefeed_data, _transform_quarto_syntax

    chapters_dir = tmp_path / "chapters"
    chapters_dir.mkdir(parents=True)
    mf = chapters_dir / "mefeed.qmd"
    mf.write_text(
        "# @AshE_Official\n\n"
        "## 📸 NYE Album\n\n"
        "::: {.mefeed-album}\n\n"
        "### 🥂 22:47 — Roll-In\n\n"
        "![Arrival](../images/a.webp){width=\"88%\"}\n\n"
        "### 🎆 00:00:04 — Midnight\n\n"
        "![Kiss](../images/b.webp){width=\"88%\"}\n\n"
        ":::\n\n---\n",
        encoding="utf-8",
    )
    assert "sr6-mefeed-album" in _transform_quarto_syntax("::: {.mefeed-album}\nHello\n:::")
    data = _compile_mefeed_data(tmp_path, {"__name__": "__qmd__"})
    assert len(data["posts"]) == 1
    post = data["posts"][0]
    assert "sr6-mefeed-album" in post["html"]
    assert "Photo Album" in post["tags"]
