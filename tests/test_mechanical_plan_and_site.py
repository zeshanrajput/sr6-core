"""
Tests for Mechanical Plan Progress & Performance Delta Engine,
Upgraded Campaign Roadmap, Roll20 Chat Spam Purge & Log Auditor,
and Astro Portfolio Data Compiler (`site_compiler.py`).
"""

import json
from pathlib import Path

from sr6core.character.manager import CharacterManager
from sr6core.character.mechanical_plan import evaluate_mechanical_plan
from sr6core.publishing.campaign_roadmap import build_campaign_roadmap_data
from sr6core.publishing.roll_auditor import audit_roll20_chat_log
from sr6core.publishing.site_compiler import _transform_quarto_syntax, compile_astro_site_data
from sr6core.publishing.virtual_character import build_split_character_dossiers, discover_virtual_builds
from sr6core.publishing.roll20_json import build_roll20_payload, generate_roll20_helper_guide


def test_ashe_mechanical_plan_progress_and_deltas():
    plan = evaluate_mechanical_plan("AshE")
    assert plan["has_plan"] is True
    assert plan["mug_contact"] == "River People"
    assert plan["mug_loyalty"] == 6

    core = plan["summary"]["core"]
    full = plan["summary"]["full"]
    assert 40.0 <= core["overall_pct"] <= 95.0
    assert core["karma_completed"] >= 73
    assert core["karma_remaining"] > 0
    assert core["credits_applied"] == 10000
    assert full["karma_total"] > core["karma_total"]
    assert full["nuyen_total"] > core["nuyen_total"]

    # Slot budgets: 10/10/10/3 gauges
    cats = {c["id"]: c for c in plan["slot_budgets"]["categories"]}
    assert cats["electronics"]["used"] == 7
    assert cats["electronics"]["capacity"] == 10
    assert cats["chassis"]["used"] == 5
    assert cats["powertrain"]["used"] == 2
    assert cats["hardpoints"]["used"] == 2
    assert cats["hardpoints"]["capacity"] == 3

    # Performance deltas & Buy Next
    assert len(plan["performance_deltas"]) >= 7
    dart_delta = next(d for d in plan["performance_deltas"] if "DART" in d["metric"])
    assert "20d6 (Sen 10)" in dart_delta["current"]
    assert "22d6 (Sensors R8 -> Sen 12)" in dart_delta["milestone"]
    assert len(plan["buy_next"]) == 3


def test_velvet_fallback_mechanical_plan():
    plan = evaluate_mechanical_plan("velvet")
    assert plan["has_plan"] is True
    assert plan["summary"]["full"]["karma_remaining"] > 0
    assert len(plan["performance_deltas"]) >= 2


def test_ashe_campaign_roadmap_gm_credits_and_artifacts():
    data = build_campaign_roadmap_data("AshE")
    assert data["played_count"] >= 8
    assert data["gm_credit_count"] >= 2
    assert data["table_played_count"] == data["played_count"] - data["gm_credit_count"]

    all_missions = [m for sec in data["sections"] for arc in sec["arcs"] for m in arc["missions"]]
    srm22 = next(m for m in all_missions if m["id"] == "SRM.2081.22")
    assert srm22["played"] is True
    assert srm22["is_gm_credit"] is False
    assert srm22["artifacts"] == []

    cmp13 = next(m for m in all_missions if m["id"] == "CMP.2083.13")
    assert cmp13["played"] is True
    assert cmp13["is_gm_credit"] is True

    unplayed = next(m for m in all_missions if not m["played"])
    assert isinstance(unplayed["also_open_peers"], list)


def test_roll20_chat_spam_purged_and_living_network_active():
    repo_dir = "characters/AshE"
    cm = CharacterManager()
    master = cm.get_character_data("AshE")
    vcfgs = discover_virtual_builds(repo_dir)
    primary, virtual = build_split_character_dossiers(master, vcfgs[0])
    etain = build_roll20_payload(primary, char_repo_path=repo_dir)
    aisling = build_roll20_payload(virtual, char_repo_path=repo_dir)

    # Instrument of Death must have empty description/page and concise accessories
    keytar = next(w for w in etain["closeCombatWeapons"] if w["name"] == "Retro Keytar")
    assert keytar["description"] == ""
    assert keytar["page"] == ""
    assert len(keytar["accessories"]) == 2
    assert len(keytar["wifi"]) == 2

    # Weapons must have concise descriptions (< 50 chars)
    for w in etain["longRangeWeapons"] + etain["closeCombatWeapons"]:
        assert len(w["description"]) < 50

    # Drone accessories deduplicated (no simultaneous R3 and R6 Enhanced Sensors, no ¥ ledger prose)
    d_accs = [a["name"] for a in etain["drones"][0]["accessories"]]
    assert "Enhanced Sensors (R6)" in d_accs
    assert any("Pop-Out Concealment" in a for a in d_accs)
    assert not any("Enhanced Sensors (R3" in a or "Enhanced Sensors (Rating 3" in a or "DIY/hull" in a for a in d_accs)
    assert etain["drones"][0]["accelOn"] == 15
    assert etain["drones"][0]["speedIntOn"] == 25

    # Macros have Living Network PAN, Enlightened DART (20d6), and zero away-table `!attrib` dependency
    e_guide = generate_roll20_helper_guide(primary, etain)
    a_guide = generate_roll20_helper_guide(virtual, aisling)
    assert "Living Network" in e_guide
    assert "Matrix-Defense" in e_guide
    assert "Session Phantom Threshold" in a_guide
    assert "!attrib" not in e_guide
    assert "{{tip=" not in e_guide


def test_roll20_chat_log_auditor():
    log_path = Path("characters/AshE/sessions/SRM_2081-22/roll20_chat_log.md")
    if not log_path.exists():
        return
    res = audit_roll20_chat_log("AshE", str(log_path))
    assert res["total_rolls"] >= 25
    assert res["exact_matches"] >= 6
    assert "Étaín" in res["sheets_detected"]


def test_astro_site_compiler_and_rendered_html_hygiene(tmp_path):
    gen_dir = tmp_path / "generated"
    pub_dir = tmp_path / "public"
    compile_astro_site_data(
        generated_dir=str(gen_dir),
        public_dir=str(pub_dir),
        copy_public_assets=False,
    )
    assert (gen_dir / "portfolios.json").is_file()
    assert (gen_dir / "pages.json").is_file()
    assert (gen_dir / "plans.json").is_file()
    assert (gen_dir / "roadmaps.json").is_file()
    assert (gen_dir / "contacts.json").is_file()
    assert (gen_dir / "mefeed.json").is_file()
    assert (gen_dir / "reuse_policy.json").is_file()

    reuse_policy = json.loads((gen_dir / "reuse_policy.json").read_text(encoding="utf-8"))
    assert reuse_policy["route"] == "/reference/creative_reuse_and_ai_policy.html"
    assert "CC BY 4.0" in reuse_policy["html"]

    mefeed = json.loads((gen_dir / "mefeed.json").read_text(encoding="utf-8"))
    assert len(mefeed["AshE"]["tracks"]) >= 8
    assert len(mefeed["AshE"]["posts"]) >= 8

    # Session transcripts and chat logs must NOT be published on roadmaps or pages
    roadmaps = json.loads((gen_dir / "roadmaps.json").read_text(encoding="utf-8"))
    artifact_count = 0
    for rm in roadmaps.values():
        for sec in rm.get("sections", []):
            for arc in sec.get("arcs", []):
                for m in arc.get("missions", []):
                    artifact_count += len(m.get("artifacts", []))
    assert artifact_count == 0

    # LaTeX math spans must survive markdown-it without mangling
    pages = json.loads((gen_dir / "pages.json").read_text(encoding="utf-8"))
    assert not any("/sessions/" in p["route"] for p in pages)
    ashe_build = next(p for p in pages if p["slug"] == "characters/AshE/core/character_build")
    assert "$\\rightarrow$" in ashe_build["html"]
    assert "$\\text{Resonance} \\times 2 = 12$" in ashe_build["html"]

    # Ensure zero leaked Quarto `{=html}` markers across all compiled pages
    for page in pages:
        assert "{=html}" not in page["html"], f"Leaked {{=html}} in {page['slug']}"

    ashe_visual = next(p for p in pages if p["slug"] == "characters/AshE/chapters/visual_spec")
    assert 'class="sr6-swatch"' in ashe_visual["html"]
    assert 'download="ref_aisling.webp"' in ashe_visual["html"]
    assert 'href="../../../reference/creative_reuse_and_ai_policy.html"' in ashe_visual["html"]
    assert 'creative_reuse_and_ai_policy.md"' not in ashe_visual["html"]
    assert "max-width:220px;" in ashe_visual["html"]
    assert 'style="text-align: center;"' in ashe_visual["html"]

    assert Path("web/public/favicon.svg").is_file()
    assert Path("web/public/favicon.ico").is_file()

    site_dir = Path("_site")
    if site_dir.is_dir():
        for must_exist in (
            "_site/index.html",
            "_site/characters/AshE/index.html",
            "_site/characters/AshE/chapters/mechanical_plan.html",
            "_site/characters/AshE/chapters/campaign_roadmap.html",
            "_site/characters/AshE/chapters/contacts.html",
            "_site/characters/AshE/chapters/mefeed.html",
            "_site/characters/AshE/output/pdf/etain_sheet.pdf",
            "_site/characters/AshE/output/pdf/aisling_sheet.pdf",
            "_site/characters/velvet/index.html",
            "_site/characters/velvet/chapters/mechanical_plan.html",
            "_site/characters/reiko/index.html",
            "_site/characters/reiko/narrative/38 chroot.html",
            "_site/reference/anthrodrone_chassis_guide.html",
            "_site/reference/creative_reuse_and_ai_policy.html",
        ):
            assert Path(must_exist).exists(), f"Missing expected built file: {must_exist}"

        # Ensure zero unexpanded `{python}` tags or Quarto `:::` fences leaked into built HTML
        # and all root-relative URLs include the `/sr6-core` GitHub Pages base path
        hub_html = (site_dir / "index.html").read_text(encoding="utf-8")
        assert "/sr6-core/_astro/" in hub_html
        assert "/sr6-core/characters/AshE/index.html" in hub_html
        bad_prefixes = (
            'href="/characters/',
            'href="/index.html"',
            'href="/_astro/',
            'src="/_astro/',
            'href="/favicon',
            'href="/reference/',
        )
        for html_file in site_dir.rglob("*.html"):
            if "roll20_chat_log" in html_file.name:
                continue
            txt = html_file.read_text(encoding="utf-8")
            assert "`{python}" not in txt, f"Leaked inline python in {html_file}"
            assert "```{python}" not in txt, f"Leaked python block in {html_file}"
            assert "```{=html}" not in txt, f"Leaked raw html fence in {html_file}"
            assert "`{=html}" not in txt, f"Leaked inline raw html marker in {html_file}"
            for bp in bad_prefixes:
                assert bp not in txt, f"Unprefixed root-relative URL ({bp}) in {html_file}"


def test_transform_quarto_syntax_inline_html_links_width_and_styles():
    src = "\n".join(
        [
            '| `<span class="sr6-swatch" style="background:#FDFBF7;"></span>`{=html} Skin |',
            "```markdown",
            '`<b>keep literal</b>`{=html}',
            "```",
            "```{=html}",
            '<div class="custom">ok</div>',
            "```",
            "[Policy](../../../reference/creative_reuse_and_ai_policy.md){.btn .btn-outline-primary}",
            "[Guide](other.qmd#sec){.btn}",
            "[Macros](../output/roll20/etain_roll20_macros.md){.btn download=\"etain_roll20_macros.md\"}",
            "[Ext](https://example.com/doc.md){.btn}",
            '![Token](../images/token_etain.webp){fig-align="center" width="220"}',
            '![Banner](../images/hero.webp){width="100%"}',
            '::: {.g-col-12 .g-col-md-6 .cyber-card style="text-align: center;"}',
            "Inside",
            ":::",
            "::: {.cyber-card style='padding: 1.5rem;'}",
            "Quoted",
            ":::",
        ]
    )
    out = _transform_quarto_syntax(src)

    assert '<span class="sr6-swatch" style="background:#FDFBF7;"></span> Skin' in out
    assert '`<b>keep literal</b>`{=html}' in out
    assert '<div class="custom">ok</div>' in out
    assert 'href="../../../reference/creative_reuse_and_ai_policy.html" class="sr6-btn sr6-btn-secondary"' in out
    assert 'href="other.html#sec" class="sr6-btn"' in out
    assert 'href="../output/roll20/etain_roll20_macros.md" class="sr6-btn" download="etain_roll20_macros.md"' in out
    assert 'href="https://example.com/doc.md" class="sr6-btn"' in out
    assert 'style="max-width:220px;width:100%;"' in out
    assert 'style="max-width:100%;width:100%;"' in out
    assert '<div class="sr6-block sr6-cyber-card sr6-g-col-12 sr6-g-col-md-6" style="text-align: center;">' in out
    assert '<div class="sr6-block sr6-cyber-card" style="padding: 1.5rem;">' in out
    assert "sr6-5rem" not in out
