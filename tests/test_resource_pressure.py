"""Tests for data-driven resource pressure telemetry derivation."""

from sr6core.character.resource_pressure import calculate_resource_pressure


def test_real_characters_derive_pressures_from_dossier_fields():
    ashe = calculate_resource_pressure("AshE")
    assert any("Chassis & Sensory Upgrade Drive (GAS)" in p for p in ashe["pressure_indicators"])
    assert ashe["karma"]["spiritual_ontological"]["karma"] > 0

    venn = calculate_resource_pressure("venn")
    assert any("Chassis & Sensory Upgrade Drive (GAS)" in p for p in venn["pressure_indicators"])
    assert venn["nuyen"]["allocations"]["body_chassis"]["nuyen"] >= 4500.0

    reiko = calculate_resource_pressure("reiko")
    assert any("Homeostatic Chassis Metabolism" in p for p in reiko["pressure_indicators"])

    velvet = calculate_resource_pressure("velvet")
    assert any("Somatic Recovery: Sustained Cosmetic Control (R2)" in p for p in velvet["pressure_indicators"])

    cyber_monad = calculate_resource_pressure("cyber_monad")
    assert any("Homeostatic Maintenance: Low Essence (0.49)" in p for p in cyber_monad["pressure_indicators"])
    assert any("Nanite Volume 6" in p for p in cyber_monad["pressure_indicators"])
    assert cyber_monad["nuyen"]["allocations"]["body_chassis"]["nuyen"] == 275500.0


def test_unknown_character_ids_use_same_data_driven_logic(monkeypatch, tmp_path):
    synthetic_chars = {
        "synth_pilot": {
            "repo_dir": str(tmp_path),
            "data": {
                "identity": {
                    "id": "synth_pilot",
                    "name": "Synth Pilot",
                    "metatype": "AI-Pilot AI",
                    "lifetime_nuyen": 10000,
                    "nuyen": 500,
                    "lifetime_karma": 20,
                    "karma": 4,
                    "submersion": 2,
                },
                "attributes": {"essence": 6.0, "resonance": 6},
                "qualities": {"negative": [{"name": "Gear Acquisition Syndrome"}]},
                "drones": [{"name": "Test Frame", "cost": 6000}],
            },
        },
        "synth_cyborg": {
            "repo_dir": str(tmp_path),
            "data": {
                "identity": {
                    "id": "synth_cyborg",
                    "name": "Synth Cyborg",
                    "metatype": "Human",
                    "lifetime_nuyen": 50000,
                    "nuyen": 1000,
                    "lifetime_karma": 10,
                    "karma": 2,
                    "nanite_volume": 4,
                },
                "attributes": {"essence": 1.0},
                "cyberware": [{"name": "Used Cyberarm"}],
            },
        },
    }

    monkeypatch.setattr(
        "sr6core.character.resource_pressure.CharacterManager.discover_characters",
        lambda self: synthetic_chars,
    )

    pilot = calculate_resource_pressure("synth_pilot")
    assert pilot["nuyen"]["allocations"]["body_chassis"]["nuyen"] == 6000.0
    assert any("Chassis & Sensory Upgrade Drive (GAS)" in p for p in pilot["pressure_indicators"])

    cyborg = calculate_resource_pressure("synth_cyborg")
    assert cyborg["nuyen"]["allocations"]["body_chassis"]["nuyen"] == 250000.0
    assert any("Homeostatic Maintenance: Low Essence (1.00)" in p for p in cyborg["pressure_indicators"])
    assert any("Nanite Volume 4" in p for p in cyborg["pressure_indicators"])
