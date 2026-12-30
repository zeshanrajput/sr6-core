"""
Unit tests for the Build Efficiency, 20-Point OBS, and Session 4 Checkpoint engine.

Exact-math regression assertions run against frozen synthetic `.qmd` fixtures so
intentional character redesigns do not create stale-snapshot CI noise. Live roster
tests assert internal accounting consistency, structural OBS/S4 bounds, and
table-legality invariants across `characters.yaml`.
"""

from sr6core.config import get_character_configs
from sr6core.creation.efficiency import (
    calculate_attribute_delta_karma,
    calculate_build_efficiency,
    calculate_triangular_attribute,
    calculate_triangular_skill,
    generate_lab_scorecard_markdown,
    score_theater_pool,
)


def _write_fixture(tmp_path, name: str, content: str):
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def test_triangular_cost_formulas():
    assert calculate_triangular_attribute(1) == 0
    assert calculate_triangular_attribute(2) == 10
    assert calculate_triangular_attribute(5) == 70
    assert calculate_triangular_attribute(6) == 100
    assert calculate_triangular_attribute(10) == 270

    # Attribute delta
    assert calculate_attribute_delta_karma(1, 7) == 135
    assert calculate_attribute_delta_karma(6, 9) == 120

    # Skills
    assert calculate_triangular_skill(1) == 5
    assert calculate_triangular_skill(6) == 105
    assert calculate_triangular_skill(6, specs=1) == 110
    assert calculate_triangular_skill(7) == 140

    # Theater pool tier boundaries
    assert score_theater_pool(0) == (0, "Inert")
    assert score_theater_pool(5) == (0, "Inert")
    assert score_theater_pool(6) == (1, "Tertiary")
    assert score_theater_pool(7) == (1, "Tertiary")
    assert score_theater_pool(8) == (2, "Secondary")
    assert score_theater_pool(13) == (2, "Secondary")
    assert score_theater_pool(14) == (3, "Primary")
    assert score_theater_pool(20) == (3, "Primary")


def test_synthetic_cyber_skillwire_build(tmp_path):
    qmd = _write_fixture(
        tmp_path,
        "synth_cyber.qmd",
        """---
identity:
  id: synth_cyber
  name: Synth Cyber
  metatype: Human
---

```{python}
def inc(name, amount=1):
    globals()[name] = globals().get(name, 0) + amount
    return globals()[name]

def assign(name, value):
    globals()[name] = value
    return value
```

```{python}
Body = 3
Agility = 2
Reaction = 3
Strength = 2
Willpower = 4
Logic = 3
Intuition = 4
Charisma = 2
Edge = 2

Firearms = 6
Stealth = 4

inc("Nuyen", 100000)
assign("Nuyen", 2000)
Karma = 2
Character_Points = 0
Contact_Points = 0

operational_pools(
    astral=0,
    matrix=8,
    physical=18,
    social=6,
    defense=10,
    initiative_dice=3,
    edge_engine=True,
)
session4_pools(
    astral=0,
    matrix=10,
    physical=20,
    social=8,
    defense=10,
    initiative_dice=3,
    edge_engine=True,
    bonus_tek=120,
    summary="Synthetic S4",
)
```

## Build Notes

- **Redliner**: cyberlimb attribute boost
- **Cyber Singularity Seeker**: 4 full cyberlimbs willpower boost
- Two full synthetic cyberarms (Agility +4)
- Two full synthetic cyberlegs (Agility +4)
- Skillwires (Rating 5)
- Bone Density Augmentation
""",
    )

    res = calculate_build_efficiency(str(qmd))
    b = res["breakdown"]

    expected_base_attrs = sum(
        calculate_triangular_attribute(v)
        for v in [3, 2, 3, 2, 4, 3, 4, 2, 2]
    )
    expected_ware_delta = (
        calculate_attribute_delta_karma(2, 8)
        + calculate_attribute_delta_karma(2, 4)
        + calculate_attribute_delta_karma(4, 6)
    )
    expected_skills = calculate_triangular_skill(6) + calculate_triangular_skill(4)
    expected_skillwires = 5 * 75 - (5 * 5 * 5000) // 2000
    expected_gear = round((100000 - 2000) / 2000)
    expected_qualities = 20

    assert b["base_attributes"] == expected_base_attrs
    assert b["ware_attr_delta"] == expected_ware_delta
    assert b["natural_skills"] == expected_skills
    assert b["pilot_origins_dividend"] == 0
    assert b["skillwires_dividend"] == expected_skillwires
    assert b["magic_resonance"] == 0
    assert b["sustained_spells_dividend"] == 0
    assert b["gear_karma"] == expected_gear
    assert b["qualities_net"] == expected_qualities

    expected_tek = (
        b["base_attributes"]
        + b["ware_attr_delta"]
        + b["natural_skills"]
        + b["pilot_origins_dividend"]
        + b["skillwires_dividend"]
        + b["magic_resonance"]
        + b["sustained_spells_dividend"]
        + b["gear_karma"]
        + b["qualities_net"]
    )
    assert res["tek"] == expected_tek
    assert res["ker"] == round(expected_tek / 100.0, 2)
    assert res["obs"]["active_planes"] == 3
    # Matrix (2) + Physical (3) + Social (1) + Def/Act/Edge/Soak/Burst (5) = 11
    assert res["obs"]["total"] == 11
    assert res["session4"]["tek"] == expected_tek + 120
    assert res["is_complete"] is True
    assert res["violations"] == []


def test_synthetic_mystic_adept_spells_and_violations(tmp_path):
    qmd = _write_fixture(
        tmp_path,
        "synth_mage.qmd",
        """---
identity:
  id: synth_mage
  name: Synth Mage
  metatype: Elf
  tradition: Hermetic
---

```{python}
def inc(name, amount=1):
    globals()[name] = globals().get(name, 0) + amount
    return globals()[name]

def adept_power(name, cost_pp=0):
    return name

def spell(name):
    return name

def metamagic(name):
    return name
```

```{python}
Magic = 6
Reaction = 2
Logic = 6
Intuition = 5
Willpower = 4
Charisma = 3

Sorcery = 6
Conjuring = 6

Nuyen = 9000
Karma = 8
Character_Points = 2
Contact_Points = 1

adept_power("Improved Reflexes", cost_pp=2.0)
spell("Increase Reflexes")
spell("Increase Attribute")
metamagic("Quickening")
```

## Build Notes

- Cyberdeck / Cracking backup
- **Quickening**: sustains Increase Reflexes and Increase Attribute
""",
    )

    res = calculate_build_efficiency(str(qmd))
    expected_sustained = (
        calculate_attribute_delta_karma(2, 5)
        + 40
        + calculate_attribute_delta_karma(6, 10)
        + calculate_attribute_delta_karma(5, 9)
        + (6 * 25)
    )
    assert expected_sustained == 570
    assert res["breakdown"]["sustained_spells_dividend"] == expected_sustained
    assert res["is_complete"] is False
    assert len(res["violations"]) == 4


def test_synthetic_pilot_ai_sourceror_deduplication(tmp_path):
    qmd = _write_fixture(
        tmp_path,
        "synth_ai.qmd",
        """---
identity:
  id: synth_ai
  name: Synth AI
  metatype: AI-Pilot AI
---

```{python}
Firewall = 4
Data_Processing = 5
Sleaze = 2
Attack = 2
Willpower = 4
Logic = 4
Intuition = 4
Charisma = 3
Edge = 4
Resonance = 6

Electronics = 6
Tasking = 6

Nuyen = 500
Karma = 0
Character_Points = 0
Contact_Points = 0
```

## Build Notes

- **Sourceror**: Attack Attribution and Sleaze Attribution hyperthreading
- Pilot Origins (Rating 3)
- Rating 9 Autosofts
- Synthetic Skill Driver (Rating 6)
""",
    )

    res = calculate_build_efficiency(str(qmd))
    b = res["breakdown"]

    # effective_dp = 5 (base) + 2 (Resonance >= 5, no Sprite Symbiosis) = 7
    expected_pilot_origins = 53 + (
        4 * calculate_triangular_skill(7) - (4 * 7 * 500) // 2000
    )
    assert expected_pilot_origins == 606
    assert b["pilot_origins_dividend"] == expected_pilot_origins

    # Deduplicated to 2 social skills (not 5 universal domains)
    expected_ssd = 2 * calculate_triangular_skill(6) - (2 * 6 * 5000) // 2000
    assert expected_ssd == 180
    assert b["skillwires_dividend"] == expected_ssd

    # thread_pool = Electronics(6) + Resonance(6) = 12 -> bought_hits = 3
    # ATK 2->4 (+35), SLZ 2->4 (+35), engine (+39) = 109
    expected_sourceror = (
        calculate_attribute_delta_karma(2, 4)
        + calculate_attribute_delta_karma(2, 4)
        + 24
        + 15
    )
    assert expected_sourceror == 109
    assert b["sustained_spells_dividend"] == expected_sourceror
    assert res["is_complete"] is True


def test_live_roster_efficiency_invariants():
    configs = get_character_configs()
    assert len(configs) > 0

    for cid, cfg in configs.items():
        res = calculate_build_efficiency(cid)
        b = res["breakdown"]

        expected_tek = (
            b["base_attributes"]
            + b["ware_attr_delta"]
            + b["natural_skills"]
            + b["pilot_origins_dividend"]
            + b["skillwires_dividend"]
            + b["magic_resonance"]
            + b["sustained_spells_dividend"]
            + b["gear_karma"]
            + b["qualities_net"]
        )
        assert res["tek"] == expected_tek, f"{cid} TEK sum mismatch"
        assert res["tek"] > 0, f"{cid} TEK must be positive"
        assert res["ker"] == round(res["tek"] / 100.0, 2)

        assert res["obs"]["max"] == 20
        assert 0 <= res["obs"]["total"] <= 20
        assert 0 <= res["obs"]["active_planes"] <= 4
        assert res["session4"]["tek"] >= res["tek"]
        assert 0 <= res["session4"]["obs_total"] <= 20

        assert res["is_complete"] == (len(res["violations"]) == 0)

        if cfg.get("status") != "retired":
            assert res["is_complete"], f"{cid} has resource violations: {res['violations']}"
            assert res["unspent"]["cash"] <= 5000
            assert res["unspent"]["karma"] <= 5
            assert res["unspent"]["character_points"] == 0
            assert res["unspent"]["contact_points"] == 0


def test_character_id_aliases():
    ashe_tek = calculate_build_efficiency("AshE")["tek"]
    assert calculate_build_efficiency("etain")["tek"] == ashe_tek
    assert calculate_build_efficiency("ashe")["tek"] == ashe_tek
    assert calculate_build_efficiency("dalakitnon_adept")["tek"] == calculate_build_efficiency("mad_dalek")["tek"]
    assert calculate_build_efficiency("yuriko")["tek"] == calculate_build_efficiency("reiko")["tek"]
    assert calculate_build_efficiency("union")["tek"] == calculate_build_efficiency("venn")["tek"]


def test_generate_lab_scorecard_markdown(tmp_path):
    out_file = tmp_path / "scorecard.md"
    md = generate_lab_scorecard_markdown(output_path=out_file)
    assert out_file.exists()
    for cid in get_character_configs():
        assert f"`{cid}`" in md
    assert "Day-1 vs. Session 4 Mulligan Scorecard" in md
    assert "8-Dimension Capability Matrix" in md
    assert "Data-Driven TEK Karma Breakdown Ledger" in md
