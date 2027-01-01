"""
Unit tests for Catalyst's official fillable 2-page PDF character sheet exporter.
Verifies template repair (unlinked collided fields + multiline flags) and
populated data fidelity across Reiko, Velvet, and Venn.
"""

import os
import pymupdf
import pytest

from sr6core.character.manager import CharacterManager
from sr6core.publishing.fillable_pdf import export_fillable_pdf


MULTILINE_FIELDS = {
    "Skills",
    "Qualities",
    "Contacts",
    "Ranged Weapons",
    "Melee Weapons",
    "Armor",
    "Augmentations",
    "Gear",
    "Spells/Preparations/Rituals/Complex Forms",
    "Adept Powers or Other Abilities",
}


def _read_pdf_widgets(pdf_path: str):
    doc = pymupdf.open(pdf_path)
    try:
        page_count = len(doc)
        values = {}
        flags = {}
        for page in doc:
            for w in page.widgets():
                if w.field_type_string == "Text":
                    values[w.field_name] = w.field_value
                    flags[w.field_name] = w.field_flags
        return page_count, values, flags
    finally:
        doc.close()


@pytest.fixture
def char_manager():
    return CharacterManager()


def test_fillable_pdf_template_repairs_and_reiko_fields(char_manager, tmp_path):
    data = char_manager.get_character_data("reiko")
    repo_dir = char_manager.get_character_repo_dir("reiko")
    out_pdf = tmp_path / "reiko_sheet.pdf"

    result_path = export_fillable_pdf(data, char_repo_path=repo_dir, output_path=str(out_pdf))
    assert os.path.exists(result_path)
    assert out_pdf.stat().st_size > 100_000

    page_count, values, flags = _read_pdf_widgets(result_path)
    assert page_count == 2

    # Unlinked collided pairs must store independent values
    assert values["Body"] == "FW: 9"
    assert values["Agility"] == "DP: 7"
    assert values["Reaction"] == "SLZ: 9"
    assert values["Strength"] == "ATT: 7"
    assert values["Vehicle Body"] == "10(15)"
    assert values["Age"] == "~ 10"
    assert values["Height"] == "-"
    assert values["Primary Ranged Stats"] != values["Primary Melee Stats"]
    assert "DV 7P*" in values["Primary Ranged Stats"]
    assert "22/20/17/12" in values["Primary Ranged Stats"]
    assert "DV 3P" in values["Primary Melee Stats"]
    assert values["Armor"] != values["Vehicle Armor"]
    assert values["Vehicle Armor"] == "8 (+4 Shd)"
    assert "Chassis Armor (DR +8)" in values["Armor"]
    assert "Wrist Shield" in values["Armor"]
    assert "Matrix CM 13" in values["Misc"]
    assert "CM 13" in values["Devices/DR"]
    assert "M-TOC II (Edge/+1 Smartgun AR)" in values["Devices/DR"]
    assert "Personal Assistant (R6)" in (
        values.get("Programs 1", "") + values.get("Programs 2", "") +
        values.get("Programs 3", "") + values.get("Programs 4", "")
    )
    skills_flat = " ".join(values["Skills"].split())
    assert "Autosofts (R9):" in skills_flat
    assert "Biotech" in skills_flat
    assert "Evasion (Man-at-Arms, Bat)" in skills_flat
    assert "Maneuvering (Man-at-Arms, Bat)" in skills_flat
    assert "Language Autosofts:" in skills_flat
    assert "Knowledge Autosofts:" in skills_flat
    assert "Base Template" not in skills_flat
    assert "Biotech (R9)" not in values["Gear"]
    assert "Personal Assistant (R6)" not in values["Gear"]
    assert "Realistic Features 4" in values["Augmentations"]
    assert "Hydrocarbon Fuel Converter (RP)" in values["Augmentations"]
    assert "Drone Martial Arts | DV 8P | AR 36(42)/-/-/-/-" in values["Melee Weapons"]
    assert "Emergent Group" in values["Contacts"]
    assert "NOLA:" not in values["Reputation"]

    # All 10 multi-row boxes must have PDF_TX_FIELD_IS_MULTILINE enabled
    for field_name in MULTILINE_FIELDS:
        assert field_name in flags, f"Missing multiline widget '{field_name}'"
        assert flags[field_name] & pymupdf.PDF_TX_FIELD_IS_MULTILINE

    # Reiko dossier accuracy
    assert values["MagicResonance"] == "9(13)"
    assert int(values["Karma"]) == int(data["identity"]["karma"])
    assert int(values["Total Karma"]) == int(data["identity"]["lifetime_karma"])
    assert "Cleaner [Persona]" in values["Spells/Preparations/Rituals/Complex Forms"]
    assert "Diffusion [Device/Persona/Host] | FV 4 | Sustained" in values["Spells/Preparations/Rituals/Complex Forms"]
    assert "Cyber Spike [Persona (Cyberware)] | FV Hits | Instant" in values["Spells/Preparations/Rituals/Complex Forms"]
    assert values["Vehicle"] == "Shiawase Man-at-Arms"
    assert values["Pilot"] == "2(10)"
    assert "Syntax Error" in values["Adept Powers or Other Abilities"]
    assert "Harmonize" in values["Adept Powers or Other Abilities"]
    assert "Chameleon Coating 4" in values["Augmentations"]
    assert "Secondary Propulsion (Vector Thrust / LAV)" in values["Augmentations"]
    assert "5x [Drone] MCT Gnat" in values["Gear"]
    assert "2x [Drone] MCT Hornet" in values["Gear"]
    assert "[Commlink] Software Library" not in values["Gear"]


def test_fillable_pdf_velvet_and_venn(char_manager, tmp_path):
    velvet_pdf = tmp_path / "velvet_sheet.pdf"
    char_manager.export_character("velvet", fmt="pdf", output_path=str(velvet_pdf))
    v_pages, v_vals, _ = _read_pdf_widgets(str(velvet_pdf))
    assert v_pages == 2
    assert v_vals["MagicResonance"] == "6(9)"
    assert "Increase Attribute" in v_vals["Spells/Preparations/Rituals/Complex Forms"]
    assert "[Adept]" in v_vals["Adept Powers or Other Abilities"] or "Channeling" in v_vals["Adept Powers or Other Abilities"]

    venn_pdf = tmp_path / "venn_sheet.pdf"
    char_manager.export_character("venn", fmt="pdf", output_path=str(venn_pdf))
    n_pages, n_vals, _ = _read_pdf_widgets(str(venn_pdf))
    assert n_pages == 2
    assert n_vals["Essence"] == "6.0"
    assert "18" in n_vals["Defense Rating"]
    assert "Resonance Wires" in n_vals["Spells/Preparations/Rituals/Complex Forms"] or "Attack Attribution" in n_vals["Spells/Preparations/Rituals/Complex Forms"]


def test_fillable_pdf_ashe_sheet(char_manager, tmp_path):
    ashe_pdf = tmp_path / "AshE_sheet.pdf"
    char_manager.export_character("AshE", fmt="pdf", output_path=str(ashe_pdf))
    a_pages, a_vals, _ = _read_pdf_widgets(str(ashe_pdf))
    assert a_pages == 2
    assert a_vals["Agility"] == "DP: 9"
    assert a_vals["Body"] == "FW: 9"
    assert a_vals["Reaction"] == "SLZ: 5"
    assert a_vals["Strength"] == "ATT: 5"
    assert a_vals["Initiative"] == "14 + 4D6 (VR)"
    assert a_vals["Matrix Initiative"] == "14 + 4D6 (VR)"
    assert a_vals["Unarmed"] == "AR 8 (Aisling 9) / 2S"
    assert a_vals["Primary Melee Weapon"] == "Drone Ramming (Man-at-Arms)"
    assert a_vals["Primary Melee Stats"] == "DV 5P | AR 18 (Aisling 9)"
    assert "Unarmed (Anthro Cyberlimbs STR 3) | DV 2S | AR 8 (Aisling 9)" in a_vals["Melee Weapons"]
    assert "Drone Ramming (BOD/2) | DV 5P | AR 18 (Aisling 9)" in a_vals["Melee Weapons"]
    assert "Scratch-Built Junk RCC (DR1, DP3/FW2, 3+10 Slots)" in a_vals["Devices/DR"]
    progs_all = " ".join(a_vals.get(f"Programs {i}", "") for i in range(1, 5))
    assert "Encryption" in progs_all and "CRB" not in progs_all
    assert "Nexus Protocol" in progs_all and "000" not in progs_all
    assert "Secondary Propulsion (Wheeled)" in a_vals["Augmentations"]
    assert "Realistic Features (Rating 4)" in a_vals["Augmentations"]

    # Verify split PDF export produces both etain_sheet.pdf and aisling_sheet.pdf
    from pathlib import Path
    char_manager.export_character("AshE", fmt="pdf")
    assert Path("characters/AshE/output/pdf/etain_sheet.pdf").stat().st_size > 100_000
    assert Path("characters/AshE/output/pdf/aisling_sheet.pdf").stat().st_size > 100_000
    assert "20x Narcoject" in a_vals["Gear"]
    assert "4x Stun Grenade" in a_vals["Gear"]
    assert "Coding Shop" in a_vals["Gear"]
    assert "PLT:20d6" in a_vals["Notes"]
    assert "Taz" not in a_vals["Notes"]
    assert "Sneak" not in a_vals["Notes"]


def test_fillable_pdf_ashe_split_sheets(char_manager):
    """Verify split AshE PDFs (Étaín & Aisling) render routed autosofts, IoD melee weapons, and concise fields."""
    from pathlib import Path

    if not (
        Path("characters/AshE/output/pdf/etain_sheet.pdf").exists()
        and Path("characters/AshE/output/pdf/aisling_sheet.pdf").exists()
    ):
        char_manager.export_character("AshE", fmt="pdf")

    for pdf_path, expected_iod in (
        ("characters/AshE/output/pdf/etain_sheet.pdf", "Retro Keytar"),
        ("characters/AshE/output/pdf/aisling_sheet.pdf", "Electric Stratocaster"),
    ):
        assert Path(pdf_path).exists()
        pages, vals, _ = _read_pdf_widgets(pdf_path)
        assert pages == 2

        skills_flat = " ".join(vals["Skills"].split())
        assert "Engineering (Industrial Mechanic) [Auto R9]" in skills_flat
        assert "Con (Performance) [Auto R9]" in skills_flat
        assert "Close Combat [Auto R9]" in skills_flat
        assert "Mapsoft" in skills_flat
        assert "Shopsoft" in skills_flat

        assert "Vehicle Autosofts (R9):" in vals["Gear"]
        assert "Clearsight" in vals["Gear"]
        assert "Targeting [DART]" in vals["Gear"]
        assert "E-Softs (R9): Run Silent Run Deep" in vals["Gear"]

        progs_all = " ".join(vals.get(f"Programs {i}", "") for i in range(1, 5))
        assert "Sim Module" not in progs_all
        assert "Trodes" not in progs_all
        assert "Software Tags" not in progs_all

        assert len(vals["Contacts"].splitlines()) <= 14
        assert "Double Clutch" not in vals["Augmentations"]
        assert "DIY/hull" not in vals["Augmentations"]
        assert all(len(line) <= 82 for line in vals["Augmentations"].splitlines())

        assert vals["Primary Melee Weapon"] == expected_iod
        assert vals["Primary Melee Stats"] == "DV 6S(e) | AR 10/-/-/-/-"
        assert f"{expected_iod} | DV 6S(e) | AR 10/-/-/-/-" in vals["Melee Weapons"]
        assert expected_iod not in vals["Ranged Weapons"]
        assert "Stun Grenade (x2) | DV 10S/8S/6S | Blast | AR - | 15m" in vals["Ranged Weapons"]
        if "etain_sheet.pdf" in pdf_path:
            other_flat = " ".join(vals["Adept Powers or Other Abilities"].split())
            assert "[MDef] MDef: 19d6 (18 Spike/Tarpit/Spoof" in other_flat
            assert "36/37d6" in other_flat
