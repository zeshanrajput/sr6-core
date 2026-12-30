"""
Unit Tests for Narrative Tools: Clean-Room Story Packet & TTS Audio Narration Pre-Flight.
"""

import os
import sqlite3
import pytest
from pathlib import Path

from sr6core.narrative.packet import build_story_packet
from sr6core.narrative.prep_audio import scan_audio_prep, print_audio_prep_report


def _has_compiled_mission_scenes() -> bool:
    db_path = os.environ.get("SR6_RULES_DB_PATH") or os.path.expanduser("~/.sr6/rules_index.db")
    if not os.path.exists(db_path):
        return False
    conn = None
    try:
        conn = sqlite3.connect(db_path)
        cnt = conn.execute(
            "SELECT COUNT(*) FROM ref_missions WHERE full_text IS NOT NULL AND length(full_text) > 100"
        ).fetchone()[0]
        return cnt > 0
    except sqlite3.Error:
        return False
    finally:
        if conn is not None:
            conn.close()


def test_build_story_packet_reiko():
    """Verifies clean-room story packet generation firewalls rubrics and includes voice essence & callbacks."""
    packet_md, err = build_story_packet(
        "reiko",
        "characters/reiko/narrative/37 dev-null.md",
        beat=1,
        callbacks=["33"],
    )

    assert err is None
    assert packet_md is not None
    assert len(packet_md) > 500

    # Verify Character Voice Essence is present
    packet_lower = packet_md.lower()
    assert "digital intelligence" in packet_lower or "yuriko" in packet_lower or "mindspeech" in packet_lower

    # Verify Evaluation Rubric is cleanly firewalled OUT
    assert "passing_threshold" not in packet_lower
    assert "tier_1_keystones" not in packet_lower
    assert "tiered chapter architecture" not in packet_lower
    assert "evaluation benchmarks" not in packet_lower

    # Verify Callback Chapter 33 is included
    assert "33 code freeze" in packet_lower or "code freeze" in packet_lower
    assert "gazebo" in packet_lower or "mississippi renovation society" in packet_lower

    # Verify Target Chapter 37 is included
    assert "dev-null" in packet_lower or "/dev/null" in packet_lower


def test_build_story_packet_with_items():
    """Verifies item rules lookups via RulesDB / RAGEngine are formatted as compact excerpts."""
    packet_md, err = build_story_packet(
        "reiko",
        "characters/reiko/narrative/37 dev-null.md",
        beat=1,
        items=["Ares Predator VI"],
    )

    assert err is None
    assert packet_md is not None
    assert "ares predator vi" in packet_md.lower()


def test_build_story_packet_velvet_with_mission_and_auto_detect(tmp_path):
    """Verifies Velvet's pianissimo voice principle and ref_missions backdrop injection (explicit & auto-detected)."""
    packet_md, err = build_story_packet(
        "velvet",
        "characters/velvet/narrative/13_Illusion.md",
        mission="CMP 2083-02",
    )

    assert err is None
    assert packet_md is not None
    packet_lower = packet_md.lower()

    # Velvet's updated voice_spec essence passes through the Context Firewall
    assert "pianissimo climax" in packet_lower
    assert "mono no aware" in packet_lower

    # Evaluation rubrics remain firewalled out
    assert "passing_threshold" not in packet_lower
    assert "tier_1_keystones" not in packet_lower

    # Mission backdrop from ref_missions is injected
    assert "tabletop mission backdrop" in packet_lower
    assert "royal road" in packet_lower
    if _has_compiled_mission_scenes():
        assert "scene 0: a free ride" in packet_lower

    # Auto-detection from chapter outline Mission: header
    draft = tmp_path / "draft_14.md"
    draft.write_text(
        "**Mission**: CMP 2083-02\n\n---\n\n### Beat 1: Friction\nQuiet entry.\n",
        encoding="utf-8",
    )
    auto_packet, auto_err = build_story_packet("velvet", str(draft), beat=1)
    assert auto_err is None
    assert "royal road" in auto_packet.lower()


def test_build_story_packet_invalid_character():
    """Verifies graceful handling of non-existent characters."""
    packet_md, err = build_story_packet(
        "nonexistent_runner_xyz_123",
        "some_file.md",
    )
    assert packet_md == ""
    assert err is not None
    assert "Could not resolve character" in err


def test_scan_audio_prep_heteronyms_and_unmapped():
    """Verifies TTS heteronym detection and unmapped proper noun / lore term extraction."""
    sample_prose = (
        "Reiko bowed before the shrine, brushing away her tears.\n"
        "At his boot heel, needles of *Charybdis* frost clung to the frame.\n"
        "The silver entity inclined his head. *I am Xylothrope.*\n"
    )

    report, err = scan_audio_prep(sample_prose)
    assert err is None
    assert report is not None

    # 1. Verify Heteronym Detection
    het_words = [h["word"].lower() for h in report["heteronyms"]]
    assert "bowed" in het_words
    assert "tears" in het_words

    # 'bowed' is mapped in pronunciations.yaml (to 'boughed')
    bowed_item = next(h for h in report["heteronyms"] if h["word"].lower() == "bowed")
    assert bowed_item["mapped_to"] is not None

    # 'tears' is an unmapped heteronym
    tears_item = next(h for h in report["heteronyms"] if h["word"].lower() == "tears")
    assert tears_item["mapped_to"] is None

    # 2. Verify Unmapped Term Detection
    unmapped_names = [u["term"] for u in report["unmapped_terms"]]
    assert "Xylothrope" in unmapped_names

    # 3. Charybdis is already mapped in pronunciations.yaml -> must NOT be in unmapped_terms
    assert "Charybdis" not in unmapped_names

    # 4. Charybdis should be tracked in mapped_lore_terms
    mapped_terms = [m["term"] for m in report["mapped_lore_terms"]]
    assert "Charybdis" in mapped_terms


def test_print_audio_prep_report():
    """Verifies that report printing executes without throwing exceptions."""
    sample_prose = (
        "Reiko bowed before the shrine, brushing away her tears.\n"
        "The entity inclined his head. *I am Apophenian.*\n"
    )
    report, _ = scan_audio_prep(sample_prose)
    assert report is not None
    print_audio_prep_report(report)


def test_audio_prep_unicode_stoplist_and_italic_span():
    """Verifies Unicode capitalized matching, mapped stoplist override, and italic span deduplication."""
    sample_prose = (
        "Reiko spoke quietly with Ouro and Étaín beside the shrine.\n"
        "Wait, she whispered. Okay. Tomorrow they would cross *Human Malice* together.\n"
    )
    report, err = scan_audio_prep(sample_prose)
    assert err is None
    assert report is not None

    mapped_terms = [m["term"] for m in report["mapped_lore_terms"]]
    unmapped_terms = [u["term"] for u in report["unmapped_terms"]]

    # Mapped names even at sentence start or inside linter stoplist appear in mapped_lore_terms
    assert "Reiko" in mapped_terms
    assert "Ouro" in mapped_terms
    assert "Étaín" in mapped_terms
    assert "Étaín" not in unmapped_terms

    # Multi-word italic phrase is kept intact rather than split into unmapped single words
    assert "Human" not in unmapped_terms
    assert "Malice" not in unmapped_terms

    # Extra stop words at sentence/quote boundaries are filtered out
    assert "Wait" not in unmapped_terms
    assert "Okay" not in unmapped_terms


def test_continuity_resolve_character_dir():
    """Verifies build_continuity_report resolves character IDs and reads narrative/ in numeric order."""
    from sr6core.narrative.continuity import build_continuity_report
    report, err = build_continuity_report("reiko")
    assert err is None
    assert report["chapter_count"] >= 37
    first_file = report["chapters"][0]["filename"]
    assert first_file.startswith("01")


def test_audio_prep_strips_pandoc_image_attributes():
    """Verifies Pandoc/Quarto image attribute blocks do not leak tokens into audio prep scans."""
    sample_prose = (
        '![Tea in Tacoma](../images/tea_in_tacoma.webp){fig-align="center" width="100%" fig-cap="Zylos tears"}\n'
        "Ni Ni set the clay teapot down with a quiet click.\n"
    )
    report, err = scan_audio_prep(sample_prose)
    assert err is None
    assert report is not None

    het_words = [h["word"].lower() for h in report["heteronyms"]]
    unmapped_names = [u["term"] for u in report["unmapped_terms"]]
    assert "tears" not in het_words
    assert "Zylos" not in unmapped_names
    assert "Tea" not in unmapped_names

