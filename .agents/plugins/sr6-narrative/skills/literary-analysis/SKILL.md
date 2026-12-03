---
name: literary-analysis
description: Positive literary craft engine: 4 developmental craft axes, domain action choreography, and prose chisel refactoring.
version: 2.1.0
author: Zeshan Rajput (zeshanrajput), Antigravity Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [shadowrun, narrative, craft, audit, choreography, prose-chisel, refactoring, literary]
    related_skills: [no-ai-slop, sr6-rules, narrative-director, sr6-chapter-finalize, continuity-tracker]
---

# Literary Craft, Action Staging & Prose Chisel Skill (`literary-analysis`)

The central **Positive Literary Craft Engine** for the Shadowrun 6e Narrative Suite. This skill serves three core functions across the narrative lifecycle:
1. **Developmental Craft Audit & Telemetry**: Evaluates scene drafts across Voice, Pacing, Agency, and Worldbuilding using deterministic readiness gates and descriptive craft metrics.
2. **Domain Action Choreography**: Guides visceral staging for tactical firefights, astral perception/sorcery, and matrix decking/technomancy.
3. **Line Chisel Engine (`apply_prose_chisel`)**: Executes line-level refactoring to braid staccato lines, translate mechanics into consecrated debt/capital, prune negative non-actions, and preserve essential domain scaffolding.

---

## When to Use

- Conducting developmental craft audits on chapter drafts or scene beats.
- Staging action scenes involving smartlink ballistics, spellcasting drain, or matrix/resonance hacking.
- Executing line-level prose chisel refactoring (`apply_prose_chisel`) in Stage 4 and Stage 6.
- Resolving staccato paragraph stacking, exposition bloat, or passive protagonist syndrome.
- Measuring sentence-length burstiness, paragraph braiding ratios, and cross-chapter echo proximity.

---

## Command Triggers & Diagnostics

Invoke directly in chat:
```text
literary-analysis <target_file>
/literary-analysis <target_file>
```
*Example: `literary-analysis characters/velvet/narrative/02_faceless_mirror.md`*

Execute baseline diagnostics via CLI (running the unified linter + tier/character calibration in one pass):
```bash
# Single chapter (omit --tier to auto-resolve from character voice_spec.md)
uv run sr6 lint "characters/<char_id>/narrative/<file>.md" --window 3 --char <char_id> --compact

# Entire anthology directory (single batch markdownlint or --fast to skip Node spawn; skips I0*.md unless --include-interludes)
uv run sr6 lint "characters/<char_id>/narrative" --char <char_id> --fast --compact
```
*(Note: `sr6 evaluate` remains available as an alias for the same unified analyzer.)*

### Sub-Agent Delegation Protocol (Token & Speed Optimization)
- **Tool Diet (`EnableMCPTools: false`)**: When defining `arc_auditor`, `prose_chisel_worker`, or `diff_reviewer` subagents via `define_subagent`, always set `EnableMCPTools: false` so unused MCP schemas are never injected into worker context.
- **Arc-First Audit & Protected Callback Ledger (Stage 6)**: Run `uv run sr6 lint "characters/<char_id>/narrative" --char <char_id> --fast --compact` for anthology telemetry instead of ad-hoc Python scanners. Compile a Protected Callback Ledger of recurring verbatim/mirrored motifs across the anthology, then dispatch a read-only `flash` Arc Auditor (`EnableWriteTools: false, EnableMCPTools: false`) across a 4–8 chapter slice to flag cross-chapter redundancies, hardware/timeline anachronisms, developmental voice shifts, and `-ly` adverb triage (`DELETE`, `EXPAND_WITH_DETAIL`, `KEEP`)—trusting the reader instead of heavy-handed forward-seeding.
- **Series Bible & Continuity Cross-Checks (Stage 3 / Stage 6)**: Delegate multi-file audits across `storyboard.md`, `voice_spec.md`, `visual_anchors.md`, and `story_continuity.md` to a `research` (read-only) or `flash` sub-agent (`EnableMCPTools: false`) with explicit file paths and verification questions rather than polling them piecemeal in the parent context.
- **Disjoint 1-Shot Line Chisel Execution & Flash Diff Review (Stage 4 / Stage 6)**: Fan out surgical edits to small, disjoint `flash` Line Chisel Workers (`apply_prose_chisel`, `EnableMCPTools: false`) locked to the Protected Callback Ledger, targeting `>= 75%` braiding on **non-dialogue narrative paragraphs**. Instruct workers to plan all chapter edits after 1 read, apply **1 whole-file `write_file(Overwrite=true)` pass per chapter**, and verify with **1 `uv run sr6 lint "<file>" --char <id> --fast --compact`** check (targeting `6–10` worker steps instead of incremental `edit_file` loops). Finally, delegate `git diff` anomaly inspection (`-ly` introductions, callback drift, seams) to a read-only `flash` Diff Reviewer (`EnableMCPTools: false`) returning a `<15`-line summary rather than dumping raw multi-chapter diffs into the parent context.

---

## Chapter Tiers & Qualitative Craft Expectations

Prose expectations scale with the chapter's designated tier in `reference/voice_spec.md`:

- **Tier 1 (Keystones)**:
  - *Dramatic Scope*: Existential breakthroughs, foundational pivots, initiation/submersion milestones, profound moral tragedy.
  - *Craft Standards*: Zero gate tolerance; elevated sentence-length burstiness (CV $\ge 0.45$); deep somatic friction; irreversible protagonist agency. Target: 1,500 – 2,500+ words.
- **Tier 2 (Narrative Evolution)**:
  - *Dramatic Scope*: Mission runs, operational tradecraft, shadowrun negotiations, relationship deepening, regional sprawl texture, dark humor, tactical momentum.
  - *Craft Standards*: High kinetic rhythm; balanced dialogue and physical micro-action; crisp sensory staging. Target: 1,200 – 1,800+ words.
- **Tier 3 (Atmospheric Bridges)**:
  - *Dramatic Scope*: Meditative downtime, procedural maintenance, un-monetized tea/noodle sanctuaries, somatic healing truces, affectionately grounded banter.
  - *Craft Standards*: Warm tactile texture; domestic survival routines; comfortable conversational cadence. Target: 1,000 – 1,600+ words.

---

## Hard Editorial Readiness Gates & Descriptive Craft Telemetry

Rather than relying on arbitrary synthetic numeric scores (e.g. `X/10`), drafts are evaluated using deterministic gates and descriptive craft metrics:

### 1. Hard Editorial Readiness Gates (Must Pass Cleanly)
- **Zero Tier 0 Banned Buzzwords**: Absolute zero-tolerance for editorial clichés (*testament*, *tapestry*, *dance*, *palpable*, *labyrinthine*, *symphony*, *cacophony*).
- **Zero Multi-Speaker Paragraphs**: Strictly one speaker per paragraph, braiding each speaker turn with that character's own physical micro-actions and delivery.
- **The Ellipses Ceiling**: Trailing ellipses must not exceed $\le 0.60$ per 300 words to ensure natural Kokoro TTS cadence.
- **Zero Proximity Echoes**: No prominent nouns or idiosyncratic verbs repeated within 3 paragraphs intra-beat, and zero cross-chapter echo collisions across the `N-3` chapter window (`uv run sr6 lint <file> --window 3`).
- **Zero Unicode Artifacts**: Zero `\ufffd` replacement characters.

### 2. Descriptive Craft Telemetry (Developmental Health)
- **Braided Paragraph Cadence**: $\ge 75\%$ of non-dialogue paragraphs fall within 3 to 6 sentences, weaving sensory atmosphere, physical action, and immediate consequences. **Zero-Padding Rule**: Never invent filler stage business or ambient scenery to stretch 1–2 sentence beats into 3 sentences; fix genuinely choppy prose only by **merging** adjacent related beats.
- **Sequential Staccato Run Audit**: Isolated single-sentence narrative beats and punchy dialogue lines are valid dramatic rhythm and are **never** penalized by a per-1k ceiling. Only consecutive stacks (`>= 3` sequential 1-sentence non-dialogue paragraphs) trigger a staccato merge warning.
- **Sentence-Length Burstiness (Coefficient of Variation)**: Sentence-length CV should achieve $\ge 0.45$, confirming dynamic rhythmic variation between short punchy clauses and flowing compound sentences.
- **Cross-Chapter Echo Window (`N-3`)**: Scans previous 3 chapters for recurring signature phrases to prevent stylistic homogenization.

---

## The 4 Evaluation Axes

### Axis 1: Character Voice & Internality
- **Deep Limited Third-Person POV**: Stay anchored behind the protagonist’s eyes, sensors, and cognitive biases. Never float into omniscient narrator territory.
- **Active POV Dialogue & Recurring Cast Register Fidelity**: The focal protagonist must carry live spoken/mindspeech voice in their own spotlight scenes rather than surrendering emotional weight to passive narrator exposition. Supporting cast registers must match their developmental age, era, and background in `voice_spec.md` (`recurring_cast_voices`) rather than flattening into generic adult runner banter.
- **Distributed Cold-Reader Grounding**: Every scene must stand cleanly without prior-chapter recall. Ground callbacks in 1 concise clause immediately before they matter (e.g., anchoring a creditor or trade before quoting it) and distribute backstory across live tension points instead of front-loading lore dumps.
- **Sensory Palette & Vocabulary Matrix**: Ground metaphors in the character's lived professional reality (e.g., Reiko's dual Gold TacNet / Indigo Resonance telemetry; Velvet's transmutational body and aesthetic geomancy; Venn's monad bus clocks and ceramic stress).
- **Chronological Arc Calibration**: Calibrate to the chapter's active era from `voice_spec.md` (e.g. Arc 1 debt-collar vs. Arc 4 sovereign authority). Avoid retrospective flattening.
- **Asymmetric Dynamic Range (*Ma* & Pianissimo Climaxes)**: When `voice_spec.md` defines quiet subtraction as the protagonist's signature (e.g., Velvet), protect the contrast between loud external pressure (alarms, AR clutter, heavy ordnance) and a *pianissimo* internal/relational apex. Never inflate a quiet moral hinge into blockbuster rhetoric or strip away pauses of *Ma* during editing.

### Axis 2: Pacing & Structure
- **Dual 4-Part Architecture**: Default to **Kishōtenketsu** (*Ki* establish $\rightarrow$ *Shō* deepen $\rightarrow$ *Ten* unexpected turn/juxtaposition $\rightarrow$ *Ketsu* resonance/reconciliation) for ontological, meditative, and character-study scenes. Reserve **Conflict Escalation** (*Inciting Friction $\rightarrow$ Escalation $\rightarrow$ Climax $\rightarrow$ Aftermath*) for active shadowruns and solo off-table battles (e.g., Reiko vs. Omniswarm remnants in `35 ptrace.md`). Keep Tier 3 vignettes grounded in $\le 2$ physical spaces—return to an established space/motif for the *Ketsu* rather than wandering to a new stop. Arrive late, leave early.
- **Paragraph Braiding (3 to 6 Sentences)**: Group sensory atmosphere, physical micro-action, gear interaction, and immediate somatic consequences into cohesive braided non-dialogue paragraphs without padding crisp dialogue volleys.
- **Sequential Staccato Prevention**: Avoid stacking `3+` sequential 1-sentence non-dialogue lines; isolated 1-sentence pivots and dialogue beats require no filler or justification.
- **One Speaker Per Paragraph**: Every speaker turn is an independent paragraph; short dialogue exchanges may stay 1–2 sentences cleanly without invented stage business.

### Axis 3: Protagonist Agency & Stakes
- **Active Driver vs. Passive Passenger**: The protagonist must make deliberate tactical or moral decisions that dictate the outcome of the scene.
- **Two-Tier Dramatic Sphere**:
  - *Tier A Campaign Canon (`canonical: true`)*: Respects the Canon Ceiling. Read-only relational orbit; other PCs and campaign VIPs are inviolable.
  - *Tier B Bespoke Foils (`canonical: false`)*: Carry full sovereign agency, permanent moral reckoning, and mortal stakes.
- **Moral Friction**: Decisions must cost something tangible (nuyen, reputation, physical strain, emotional security).

### Axis 4: Worldbuilding & Dystopian Grit
- **Sensory Dystopian Texture**: Smells of ozone, synthetic soy, wet ferroconcrete, sulfurous drizzle, and industrial cooling hums.
- **Corporate Omnipresence**: Megacorps permeate daily existence through intrusive AR billboards, bioware licensing rent, and biometric checkpoints.
- **Zero Info-Dumping**: Never deliver encyclopedic lectures on safehouses or market economics. Embed world details naturally through character interaction and somatic friction.

---

## Domain Action Choreography

### 1. Tactical Combat & Firefights (`sr6-combat-choreography`)
- **Weapons & Gear Mechanics**: Query exact profiles via `uv run sr6 card weapon "<name>"` or simulate attacks via `uv run sr6 combat attack`.
- **Braided Action Paragraphs**: Weave three elements into active combat exchanges:
  1. *Physical Micro-Movement & Cover Geometry*: Squeezing behind concrete pillars, ducking beneath window sills, brass casing clatter.
  2. *Tactile Gear Telemetry*: Smartlink reticle jitter, suppressor hiss, recoil kick against dermal plating, barrel heat.
  3. *Immediate Somatic Consequence*: Impact shock, splintering plaster, ringing ears, adrenaline burn.

### 2. Astral Perception & Spellcasting (`sr6-magic-astral`)
- **Astral Emotional Gray**: Physical objects lose color into pale gray shadows; living things flare with vibrant chromatic emotional auras; cyberware appears as dark necrotic voids.
- **Somatic Drain & Backlash**: Magic demands a mortal price. Minor Drain = metallic copper taste, throbbing temples, cracked capillaries. Severe Drain = jaw cartilage locking, knees trembling, raw sternum agony.
- **Spirits as Alien Sentience**: Spirits are not video game pets; they hold elemental worldviews, distinct dignity, and strict transactional adherence to summoning agreements.

### 3. Matrix Decking & Technomancy (`sr6-matrix-narrative`)
- **Sensory Modes**:
  - *AR*: Translucent heads-up glyphs, icon clutter, flickering corporate advertising floating over wet asphalt.
  - *Cold-Sim VR*: Complete physical detachment; hosts render as sculpted architectural spaces (Mitsuhama obsidian temples, Renraku geometric grids).
  - *Hot-Sim VR*: All sensory limiters stripped away; dangerously seductive; biofeedback hits like lightning through the spine, tasting of ozone and burnt copper.
- **Decker vs Technomancer**: Deckers operate through humming military hardware and cooling fans; technomancers experience the Deep Resonance as an organic ecosystem with living digital fauna.

---

## The 5 Chisel Transformations (`apply_prose_chisel`)

When refactoring drafts during Stage 4/6, apply these five transformations:

1. **Resolve Sequential Staccato Stacks (`>= 3` Lines) by Merging — Never Padding**:
   - Merge stacked sequential 1-sentence non-dialogue lines (`staccato_runs`) into cohesive paragraphs **without inventing filler sentences**.
   - **Zero-Padding Rule**: Never add ambient scenery, physical props, or synthetic internal monologues merely to lengthen a 1–2 sentence dialogue or narrative beat. Every added word must carry thematic or continuity weight consistent with the scene.
   - Enforce one speaker per paragraph.
2. **Translate Dry TTRPG Math -> Consecrated Fiction**:
   - *Nuyen as Existential Debt*: Rent, identity masks, cyberware maintenance leases, chassis mortgages.
   - *Downtime as Somatic Homeostasis*: The sweat equity of maintenance as artificial metabolism.
   - *Karma as Spiritual Accretion*: Character growth through traumatic survival, shedding masks, or ethical reckoning.
   - Completely strip game mechanic labels (Edge, Drain points, Defense Rating, dice pools).
3. **Trust the Reader vs. Contextual Scaffolding**:
   - *Prune Lazy Meta-Exposition*: Cut introductory comparative essays, thesis announcements, and character sheet recaps.
   - *Preserve Essential Contextual Scaffolding*: Provide grounded sensory details when a reader cannot reasonably deduce specialized dynamics (e.g. medical triage desensitization buffering against charisma until the smock comes off; Reiko's gold tactical logic versus indigo resonant soul).
4. **Affirmative Staging & Non-Action Pruning**:
   - Strip gratuitous negative non-actions (*"did not flinch"*, *"did not look back"*) whenever the positive physical detail (*"her hands remained flat against her knees"*) already carries the weight.
5. **The "Pay Rent" Modifier, Adverb & Stage-Direction Scalpel**:
   - *Triage Every `-ly` Adverb (`DELETE` / `EXPAND_WITH_DETAIL` / `KEEP`)*: Evaluate every adverb surfaced by `sr6 lint`'s `-ly` audit. Delete hollow modifiers and dialogue adverbs (`said quietly/softly/simply`); whenever an adverb masks a rushed beat, replace it with a brief concrete sensory or physical detail that adds breathing room and color.
   - *Strip Tautological Modifiers*: Cut adjectives that restate the noun (*"narrow wire"*, *"solitary filament"*, *"dry papyrus"*, *"luminous fire"*, *"internally seeded"*).
   - *De-Stack Intensifiers in High-Voltage Beats*: In climax or horror paragraphs, strip editorializing intensifiers (*"crushing"*, *"terrifying"*, *"annihilating"*, *"bone-chilling"*) so concrete nouns and verbs carry the weight.
   - *Prune Pre-Action Emotional Labels*: Never pre-label an emotion (*"fiercely affectionate hiss"*, *"defensive static"*) when the physical action in the same or next sentence (*"butted his forehead against her jaw"*, *"her arm snapped across her ribs"*) already stages it.
   - *Cut Pacing Throat-Clearers & Clinical Intrusions*: Strip transitional padding (*"A moment passed as..."*, *"a soft hint of..."*) and textbook qualifiers (*"anthroform"*, *"sapient"*) during mythic or emotional beats.
   - *Prune Exposition *Ten*s & "Knot Release" Clichés*: At a chapter's emotional or thematic turn, strike somatic relief clichés (*"the knot under her collarbone gave way"*) and narrator thesis summaries (*"she understood harmony meant holding room..."*). Stage the turn through concrete craft/domain action, live dialogue, or a partner's involuntary reaction across a bond.
- *Audit Repeated Body Staging & Adjacent Image Echoes*: Check that no single body-part anchor (e.g., *"bare soles"*) or closing horizon image is staged twice across nearby paragraphs.

### The 3-Step Active Chisel Discipline (Saunders / Klinkenborg Loop)

Do not treat line-editing as passive re-reading; execute an active subtraction and verification loop on every pass:

1. **Step 1 — Lock the Paragraph's Load-Bearing Job**: Before cutting, identify the exact work the paragraph must perform (dramatic hinge, sensory anchor, relational shift, or essential domain scaffolding).
2. **Step 2 — The Active Eviction Pass (Target: `-5%` to `-8%` Word Delta)**: Hunt across every sentence to delete at least 1 non-rent-paying modifier or throat-clearer per multi-clause sentence and 1 redundant clause per multi-paragraph beat, guided by `sr6 lint`'s `ZERO-RENT SUSPECTS` list and the 7-Category Zero-Rent Taxonomy:

| Category | What It Looks Like | Example (`37 dev-null` / `AshE 02`) |
| :--- | :--- | :--- |
| **1. Tautological Modifiers** | Adjective restates a property built into the noun | `narrow wire`, `solitary filament`, `dry papyrus`, `luminous fire`, `internally seeded` |
| **2. Pre-Action Emotional Spoilers** | Labels an emotion right before a physical action stages it | `defensive static` before an arm snaps across ribs; `fiercely affectionate hiss` before a forehead butt |
| **3. High-Voltage Intensifier Stacking** | 3+ "tell" adjectives in a climax/horror paragraph | `crushing silence`, `bone-chilling sub-bass`, `terrifying`, `annihilating`, `entropic` |
| **4. Pacing Throat-Clearers** | Transitional padding before the character acts or thinks | `A moment passed as...`, `a soft hint of...`, `came to stand` |
| **5. Sensory Filter Scaffolding** | Naming the act of sensing instead of the sensation | `the sensory echoes of Seattle rain` $\rightarrow$ `Seattle rain` |
| **6. Adjacent Bookend Echoes** | Repeating a body anchor or horizon image in nearby paragraphs | `bare soles` 4x; framing `where the storms/wells met in silence` twice across L71 & L73 |
| **7. Exposition *Ten* & Knot Clichés** | Somatic relief cliché + thesis summary burying a *Ten* | `The knot under her collarbone gave way. It meant holding room...` $\rightarrow$ action + partner reaction |

3. **Step 3 — The Load-Bearing Readback Test**: Read the tightened paragraph back in full. If any cut weakened the paragraph's job, flattened character voice, or left staccato fragments, restore the load-bearing beam; if the paragraph performs 100% of its work with sharper nouns and cleaner rhythm, lock the cut.

---

## Output Deliverables

When evaluating or chiseling a chapter, deliver:
1. **Editorial Readiness Gates & Craft Telemetry Table**:
   - Status of all hard gates (buzzwords, multi-speaker paragraphs, ellipses, proximity echoes, unicode).
   - Descriptive craft metrics (non-dialogue braiding cadence, sequential staccato run count, burstiness CV, plus **net before/after word-count delta**; `diff_reviewer` flags any positive word growth not explicitly justified by continuity or theme).
2. **Transparent Craft Callouts**:
   - Contextual scaffolding justifications (identify domain mechanic or proprietary motif scaffolded, or "None required").
3. **Drop-in Polished Prose**: Ready-to-paste markdown replacements or direct file updates.
