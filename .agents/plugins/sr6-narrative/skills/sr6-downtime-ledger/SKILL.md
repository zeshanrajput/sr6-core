---
name: sr6-downtime-ledger
description: Manage SR6 downtime advancement, purchases, session recaps, and ledgers.
version: 1.3.0
author: Zeshan Rajput (zeshanrajput), Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [shadowrun, sr6, downtime, karma, nuyen, purchases, ledger, srm, contacts, writers-room]
    related_skills: [sr6-rules, continuity-tracker, narrative-director, literary-analysis]
---

# SR6 Downtime & Financial Ledger Skill (`sr6-downtime-ledger`)

Manage downtime progression, Karma advancements, nuyen transactions, contact favor point trading, and gear purchases within the `sr6-core` ecosystem, ensuring 100% compliance with the Markdown Trio architecture.

## When to Use

- Ingesting post-session recaps from varied GM styles into `character_log.qmd`.
- Executing official **Shadowrun Missions (SRM / SRMG v2.4)** Major and Minor downtime actions.
- Spending Karma on attributes, skills, specializations, qualities, or complex forms/spells.
- Purchasing weapons, cyberware, bioware, drones, vehicles, or lifestyle upkeep.
- Generating drop-in `{python} ...` snippets for `character_purchases.qmd` or `character_log.qmd`.
- Validating ecosystem compilation after tabletop advancement.

## Sourcebook & Reference Exploration (`converted_md/`)

Whenever exact wording, quality descriptions, or campaign rules are needed, leverage the local `converted_md/` directory:

```bash
# Search verbatim sourcebooks using book codes (crb, 6wc, hns, dc, fs, sw, bs)
uv run sr6 source <book_code> "<query>" [--context 12]

# Look up SRM campaign rules directly from the Missions Guidebook (v2.4)
uv run sr6 source 391504 "<query>"

# Search local 20,082-chunk FTS5 rules vault
uv run sr6 rag search "<topic>" --compact
```

## The Single Source of Truth Architecture

- **Core Markdown Trio**:
  1. `character_build.qmd`: Baseline attributes, permanent qualities, cyberware, and active foci declared via `{python} modifier(...)`.
  2. `character_purchases.qmd`: Downtime purchases, attribute/skill increments, and gear acquisitions using `sr6core.log_engine` helpers.
  3. `character_log.qmd`: Mission-by-mission Karma/Nuyen awards, contact favor adjustments, downtime actions, and physical/stun state.
- **NEVER edit `*_master.yaml` directly.** Master YAML is compiled from scratch via `uv run sr6 sync-all`.
- **Chargen Contact Preservation (`compiler.py`):** If baseline chargen contacts were only listed as prose in `character_build.qmd` / `character_log.qmd` (not via `{python} contact(...)`), declare those chargen contacts with `{python} contact("Name", connection=C, loyalty=L, ...)` in `character_log.qmd` *before* adding new mission contacts—otherwise `compiler.py` overwrites `*_master.yaml` contacts with only the newly logged ones.
- **Live `Ledger Totals` Placement:** Keep `## Ledger Totals` at the **bottom** of `character_log.qmd` (below all `mission(...)` and downtime calls), using `sum(state.get('Reputation', {}).values())` for Total Reputation and `state.get('Heat', 0)` for Heat so Quarto renders final post-session balances.
- **Exporter & Telemetry Sync:** When session play reveals missing Echo/Sprite Power descriptions in the Roll20 exporter, update `sr6core/publishing/roll20_json.py` alongside `reference/mechanical_plan.md` before running `uv run sr6 sync-all`, `uv run sr6 characters audit <char_id>`, and `uv run sr6 char pressure <char_id>`.
- **Deliver drop-in snippets in chat**: Provide ready-to-paste Python blocks for the user to inspect and commit.
- **Evergreen Reference Coupling**:
  * *Hardware-Visual Coupling*: When recording physical gear/chassis modifications in `character_purchases.qmd` (weapons, propulsion, cyberlimbs, sensors, drone bays), immediately verify and update `reference/visual_anchors.md` to reflect new active hardware and purge obsolete equipment prompts.
  * *Mechanical Plan Hygiene*: Once an upgrade in `reference/mechanical_plan.md` is purchased and logged, remove or collapse its derivation math into a concise active stat. Forward plans must only track pending/future targets.

---

## SRM Guide v2.4 Downtime Activity Taxonomy (p. 17–19)

Between any two standard SRMs, a runner can perform **one Major and one Minor Downtime Activity**, OR **three Minor Downtime Activities**. After a CMP mission, they gain an additional **two Minor Downtime Activities**.

### Major Downtime Activities
| Major Action | Mechanics & Formulas | Python Helper Function |
| :--- | :--- | :--- |
| **Strengthen Connection** | **Non-canonical contacts only.** Target Connection $\times$ Major Actions at Target Rating $\times$ 1,000¥ each. Upon reaching target rating, grants Target Rating in Favor Points, allowing immediate Loyalty elevation. | `{python} strengthen_connection(name, target_connection=N, step=X)` |
| **Strengthen Loyalty (4+)** | Elevating Loyalty to 4 or higher requires a Major Action and spending FP equal to the next level of Loyalty. | `{python} strengthen_loyalty(name, target_loyalty=N)` |
| **Initiate / Submerge** | Increases Initiation or Submersion grade. Karma cost = $10 + (\text{Grade} \times 3)$ (or $10 + (\text{Grade} \times 2)$ with ordeal/task). | `{python} initiate(grade)` / `{python} submerge(grade)` |
| **Cybersurgery** | Surgical implantation or replacement of one or more cyberware/bioware items. | `{python} cybersurgery("Items")` |
| **Initial Geneware Treatment** | First application of a geneware therapy. | `{python} initial_geneware("Treatment")` |
| **Repair ALL Drones & Vehicles** | Full maintenance overhaul across all damaged vehicles and drones in the runner's inventory. | `{python} repair_all_drones()` |
| **Lay Low** | Reduces accumulated Heat. | `{python} lay_low(heat_reduction=1)` |
| **Transhumanist Training** | Advanced body/mind conditioning per *6WC* p. 146. | `{python} transhumanist_training()` |
| **Work a Contact** | Networking to acquire obscure data or favors per *SR6 CRB* p. 236. | `{python} work_contact(name)` |
| **Work for the Streetdoc** | (Shadow Healthcare Community): Convert unlimited Karma to nuyen for personal augmentations at 1 Karma $\rightarrow$ 7,000¥. | `{python} work_for_the_streetdoc(karma=N, target_item="...")` |
| **Buying Favor Points** | Purchase contact Favor Points per *6WC* p. 173. | `{python} buy_favor_points(name, nuyen=N, fp=N)` |
| **Conclave / Coven Task (5–8)** | Complete a high-tier magical group obligation (*Street Wyrd*). | `{python} conclave_task(level=N)` |

### Minor Downtime Activities
| Minor Action | Mechanics & Formulas | Python Helper Function |
| :--- | :--- | :--- |
| **Register Sprites\*** | Register up to 8 levels of sprites (buying hits: 4 dice = 1 hit). | `{python} register_sprite("Modular", 8)` |
| **Bind Spirits\*** | Bind an summoned spirit (buying hits). | `{python} bind_spirit("Fire", 5)` |
| **Learn Complex Form / Spell**| Expand known spells or complex forms (5 Karma flat). | `{python} learn_complex_form("Name")` / `{python} learn_spell("Name")` |
| **Repair or Modify ONE Drone\*** | Repair or install modifications on a single drone or vehicle. | `{python} repair_drone("Name")` |
| **Strengthen Loyalty (Up to 3)**| Spend Favor Points equal to next level of Loyalty (1, 2, or 3). | `{python} strengthen_loyalty(name, target_loyalty=N)` |
| **Work for the People** | Donate to charity / community: trade 2,000¥ for 1 Karma (limit 1/mission). | `{python} work_for_the_people()` |
| **Work for the Man** | Corporate / street sellout: trade 1 Karma for 2,000¥ (limit 1/mission). | `{python} work_for_the_man()` |
| **Bond a Focus** | Pay bonding Karma cost (Rating $\times$ multiplier) and bind focus. | `{python} bond_focus(name, rating=N, category="...")` |
| **Subsequent Geneware** | Follow-up booster therapy session. | `{python} subsequent_geneware("Treatment")` |
| **Shadow Healthcare Task** | Volunteer at Seattle community clinics (1/month for SHC members). | `{python} shadow_healthcare_task()` |
| **Matrix Search Bonus** | Gain +4 dice to any single downtime Matrix Search. | `{python} matrix_search_bonus()` |
| **Boost Contact Availability** | Increase effective Connection of a single contact for purchasing gear. | `{python} boost_contact_connection(name, bonus=1)` |
| **Build / Take Down Lodge** | Construct or dismantle a hermetic/shamanic lodge. | `{python} build_lodge(rating=N)` / `{python} take_down_lodge(rating=N)` |
| **Prepare a Vessel\*** | Prepare a physical body or object for spirit possession/inhabitation. | `{python} prepare_vessel("Type")` |

> [!NOTE]
> **The In-Session Downtime Asterisk (\*)**: Activities marked with an asterisk can be conducted **during active game sessions** if there is sufficient in-fiction downtime (e.g. 1–2 days between mission legs), provided they are resolved by **buying hits**.

---

## Lifestyle Costs vs. The Hooder Quality

It is essential not to conflate living expenses with community obligations:

1. **Lifestyle Maintenance Costs**:
   - Defined in *SR6 Core Rulebook* p. 238 (Squatter 500¥, Low 2,000¥, Middle 5,000¥, High 10,000¥, Luxury 100,000¥).
   - In SRM, rent is typically paid every two missions for active lifestyles, unless subsidized or waived by mission rewards.
2. **The Hooder Quality (*Sixth World Companion*, p. 137)**:
   - Negative quality (5 Karma/level, max 3).
   - **Obligation**: The runner must donate at least **1,000¥ per level** each month to support their neighborhood/community.
   - **Intersection with Downtime**: Funds paid to fulfill the Hooder obligation **may be used to "Work for the People"** (converting 2,000¥ into 1 Karma) or to purchase contact favors.
   - **Rule**: Normal lifestyle rent does **not** count toward fulfilling Hooder or Working for the People.

---

## The Quad-Source Session Ingestion Pipeline (Ideal State)

When recording and ingesting tabletop sessions into character logs, character purchases, VTT sheets, and narrative chapters, triangulate across all four sources:

1. **Session Video/Audio & Verbatim Transcript:**
   - Store/extract session audio in `characters/<char_id>/sessions/<session_id>/stream_speech.mp3` (e.g. from `.mkv`/`.mp4` recordings in `C:\Users\zesha\Videos\`). Audio and video binaries are gitignored.
   - Run the one-step ingestion wrapper (or `ffmpeg` + `uv run sr6 transcribe` manually):
     ```bash
     uv run sr6 session ingest "<video_or_audio_path>" --char <char_id> --mission <session_id> --title "<title>"
     ```
   - Outputs `transcript.md` and `transcript.json` (tracked in Git). Use the transcript to capture verbatim dialogue, authentic roleplay moments, player improvisation, and table divergence from the written module.
2. **Official Mission Document (Module / Ebook / Docx):**
   - Run `uv run sr6 missions get "<code_or_title>"` (and inspect the source `.docx` when exact NPC/location spellings are needed).
   - Supplies canonical scene backdrops, NPC motivations, original job parameters, paydata, and intended plot branches.
3. **Roll20 Chat Archive (`roll20_chat_log.md`):**
   - Delegate to the `browser` subagent (`https://app.roll20.net/campaigns/chatarchive/<campaign_id>`) to extract the complete chronological session chat log (timestamps, speakers, emotes, roll templates/hits, and GM notes; flag any hidden GM rolls).
   - Save to `characters/<char_id>/sessions/<session_id>/roll20_chat_log.md` and link it alongside `transcript.md` in `character_log.qmd`.
4. **GM Reward Log & Chat Recap:**
   - Post-game chat messages (Discord / Roll20). Serves as the authoritative single source of truth for actual tabletop payout: base Karma, difficulty modifiers, net nuyen, split loot/gear, contact Favor Points (FP), Reputation, and Heat.

*Note: Runners may not always have every component available for every session, but triangulation across all four sources represents the ideal state for generating grounded session logs, VTT audits, and inter-session narrative prose.*

---

## Flexible Session Recap Ingestion Playbook

Game Masters format recaps differently (bullet points, news broadcasts, inline pings, narrative summaries). Follow this modular checklist to ingest any recap:

1. **Mission Header & Rewards**:
   - Extract: Mission Code, Date, GM, Runner Team, Base Karma, Nuyen Payout.
   - **Veteran Difficulty**: Awards +1 bonus Karma (e.g. 7 base + 1 Veteran = 8 Karma total).
   - **Reputation**: Update regional/faction standing (`rep={'SEA': 2}`).
2. **Contact Audit**:
   - Cross-reference mentioned contacts against `reference/contacts.yaml` and `sr6core/character/contacts.py`.
   - **Canonical Contacts**: Apply earned Favor Points (`{python} contact("Name", fp=N)`). Loyalty raises are free if funded by freshly earned FP.
   - **Non-Canonical Contacts**: Check whether they are newly met or existing. If newly met, establish baseline C/L ratings and generate a reference dossier (`characters/<id>/reference/<name>.md`).
3. **Loot & Exploit Software**:
   - Record unique mission loot, vehicle modifications, or exploit programs in `character_purchases.qmd` or `character_log.qmd`.
4. **Downtime Accounting**:
   - Clarify the player's chosen Major/Minor downtime actions.
   - Emit standardized `{python} ...` helper blocks.
5. **Post-Session Writers' Room Pitch**:
   - Run `uv run sr6 char pressure <char_id>` to measure updated financial and spiritual pressure.
   - Synthesize 1–2 concrete `storyboard.md` Story Queue pitches sparked by:
     - *Session Transcript Divergences*: Unscripted table moments, player improvisation, or near-death close calls from `transcript.md`.
     - *Contact Dynamics*: Relational friction or newly earned Favor Points with Tier B bespoke foils or Tier A campaign figures.
     - *Hardware & Karmic Mortgages*: Fresh bioware installations, cyberware lease rent, or initiation/submersion spiritual reckonings.
   - Deliver the story pitches formatted for direct insertion into `characters/<char_id>/reference/storyboard.md` (Story Queue table: Story ID, Central Premise, Thematic Vertical, Tier B Foil, Tabletop Mechanical Anchor).
6. **Post-Session Performance Feedback & Automated Roll20 Pool-Mismatch Audit:**
   - Cross-reference `transcript.md` and `roll20_chat_log.md` against `rules/rules_and_downtime.qmd` and `*_master.yaml` (including newly unlocked Echoes/Qualities such as *Sprite Conduit* for Compiling/Registering Fade) and write the complete debrief to **`characters/<char_id>/sessions/<session_id>/coaching_report.md`** (linked in `character_log.qmd`):
     - **Scorecard:** Overall rating (`/10`) plus Tactical & Creative Play, Roleplay & Table Teamwork, and Mechanical & VTT Hygiene sub-scores.
     - **Areas of Strength:** Cite specific high-impact table plays, teamwork loops, and character-voice moments from the transcript and chat log.
     - **Automated VTT Roll & Rules Audit:** Compare every PC roll in `roll20_chat_log.md` against expected pools in `rules_and_downtime.qmd` to flag dice-pool anomalies (e.g., Fade/Drain inflation from Roll20 Effects, accidental Wild Dice, wrong Initiative button, or missing power descriptions), alongside post-session fixes and next-session priorities from `reference/mechanical_plan.md`.

---

## Roll20 VTT Sync Protocol (Hybrid Learn-First)

When updating active Roll20 character sheets or tokens via remote debugging:

1. **Delegate Exclusively to `browser` Subagent:**
   - Never probe localhost debugging ports or run shell/curl scripts against Chrome. Use `invoke_subagent(TypeName="browser", ...)` to open the campaign table/VTT, and reuse the same `conversationId` via `send_message` for follow-up actions (such as retrieving the Chat Archive).
2. **Learn-First (`doImport` vs. Targeted In-Place Edits):**
   - Inspect the live Roll20 sheet first to capture any custom tweaks, macros, or fields not yet reflected in `*_roll20.json` / `roll20_json.py`.
   - For **small deltas** (1–5 fields like Karma, Nuyen, Heat, Reputation, Submersion Grade, or 1–2 contacts/echoes), make targeted, in-place UI edits.
   - For **larger updates** (new gear, drones, spells, complex forms, or multiple contacts) once `*_roll20.json` is verified clean and up to date, running Genesis `doImport` / `clean()` is faster and less token-intensive because `repeating_effects` and `Attributes & Abilities` survive `clean()`, requiring only a quick post-flight toggle check (`Enable Modifiers`, `Stream`, `Overclock`).
3. **Sheet-Type Awareness (PC vs. Vehicle/Drone Token Sheets):**
   - Vehicle/Drone sheets (`sheet_type: "vehicle"`) lack Echoes, Sprite Powers, and Qualities repeating sections. Add powers, macros, or reference abilities under `Attributes & Abilities → Abilities` with **Show as Token Action** checked (matching the main sheet's `&{template:rolls-computed}` format if present), or pause and confirm placement with the user when sections are empty.
4. **Persist & Verify:**
   - Blur/commit every edited field, verify values persist in Roll20's character state, leave unrequested sibling sheets untouched, and report exact field diffs back to the user.

---

## Multiple Skill Specializations

In long-running campaigns, runners can acquire multiple specializations across skills (e.g., Tasking with both `Registering` and `Compiling`; Electronics with both `Software` and `Complex Forms`):

1. **Logging in Purchases (`character_purchases.qmd`)**:
   ```markdown
   * **Tasking Specialization (Compiling):** `{python} inc('Karma', -5)`
   * **Electronics Specialization (Complex Forms):** `{python} inc('Karma', -5)`
   ```
2. **Storage in Master YAML**:
   - `specialization`: Retains primary specialization for legacy backward compatibility.
   - `specializations`: Stores full list of all active specializations (`["Registering", "Compiling"]`).
3. **Sheet Display**:
   - ASCII quick sheets and mobile PWA exports automatically iterate all specializations and render their specialized dice pools.

---

## Post-Update Verification Checklist

- [ ] Audio extracted & transcribed to `sessions/<session_id>/transcript.md` (via `sr6 session ingest` or `ffmpeg` + `sr6 transcribe`); Roll20 chat archived to `sessions/<session_id>/roll20_chat_log.md`.
- [ ] All downtime actions adhere to 1 Major + 1 Minor (or 3 Minors) budget and baseline chargen contacts are preserved.
- [ ] `reference/mechanical_plan.md` (and `reference/visual_anchors.md` if hardware changed) updated.
- [ ] Run `uv run sr6 sync-all`, `uv run sr6 characters audit <char_id>` (PASS), `uv run sr6 char pressure <char_id>`, and `uv run pytest`.
- [ ] Roll20 VTT sheets/tokens updated (via Learn-First in-place edits or verified `doImport`) and verified persisted (if requested).
- [ ] Deliver Writers' Room `storyboard.md` pitches and write the Post-Session Performance Feedback + VTT Roll Audit to `sessions/<session_id>/coaching_report.md`.
