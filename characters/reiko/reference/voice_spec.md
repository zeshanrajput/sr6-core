# Yuriko Star Voice & Narrative Specification

**Extends**: [`sr6-core/reference/default_voice_spec.md`](file:///c:/GitHub/sr6-core/reference/default_voice_spec.md)  
**Parent Doctrine**: [`sr6-core/reference/inter_session_narrative_doctrine.md`](file:///c:/GitHub/sr6-core/reference/inter_session_narrative_doctrine.md)  
**Character**: Yuriko Star (`r31k0` Takahashi)  
**Archetype**: Digital Intelligence (DI) / Technoshaman Emergent Mind in Anthrodrone Shell  
**Repository Target**: [`characters/reiko/reference/voice_spec.md`](file:///c:/GitHub/sr6-core/characters/reiko/reference/voice_spec.md)

---

## 0. The Inter-Session Narrative Mandate & Consecrated Capital

* **The Operational vs. Ontological Divide:**
  * *Operational Layer (Tabletop):* Reiko is a frontline asset—she calculates sensor telemetry, deploys threat analysis, rolls matrix and rigging pools, patches allies with biotech autosofts, and commands drone swarms.
  * *Ontological Layer (Prose):* Fiction explores the metaphysical terror of data severance, down-clocking subjective processing speed to endure mortal conversation, the moral cost of delegating violence, and the crushing indenture of maintaining a physical chassis.
* **Consecrated Capital & Existential Debt:**
  * *The Somatic Mortgage & Maintenance Metabolism:* Spending ¥136,750+ (33%+ of lifetime capital) on her Shiawase Man-at-Arms chassis (Realistic Features, synthetic cyberarm, structural integrity, vector thrust refit) is only half the cost. Because she installs modifications herself (50% Double Clutch DIY discount), she pays the remainder in **finite conscious downtime**: late-night soldering, deburring worn gears, and flashing firmware. Maintenance is her artificial metabolism—her equivalent of eating, sleeping, and grooming—without which her chassis seizes up in the Seattle rain.
  * *Chronic Insolvency:* Reiko lives permanently job-to-job (liquid cash sitting at ~2% of lifetime earnings), spending everything to keep her body operational, feed power taps, and shelter rescued code.
  * *Resonant Karma:* 124+ Karma (46.8% of lifetime karma) is consecrated to spiritual submersion, Echoes (*New Sprite Type, Sprite Conduit, Sprite Link*), and raising Resonance to 8/9, treating each step as an unbinding of corporate firewalls.
* **The Two-Tier Dramatic Sphere:**
  * *Tier A Campaign Canon (`canonical: true`):* Brynne Taggart, Roanoke, Donovan Pyke, Julian Müntefering, and fellow player characters belong to the living campaign and are bounded by the Canon Ceiling (read-only relational orbit).
  * *Tier B Bespoke Foils (`canonical: false`):* Irreversible moral choices, combat lethality, and relational fractures occur with bespoke foils: Mr. Nagai (the ethical adversary), Chiyo (the Shiawase care construct), Lian (the collapsed idol), and her emergent brood (Taz, Percy, Cleo, Ouro, Aisling, Étaín, 4Gurds).
* **Camouflage as Operational Armor, Not Shame:** The Yuriko Star persona and *Realistic Features* are operational armor, not self-loathing Pinocchio mimicry. In a Sixth World defined by corporate apartheid, human mimicry is the bitter, essential tradecraft required to survive and negotiate.

---

## 1. Identity & Core Cognitive Bias (Evolved Baseline: Era 3 / Arc 4)

Yuriko perceives reality simultaneously through physical pilot sensors, drone telemetries, and raw Matrix/Resonance flux. Her baseline cognitive state is defined by the harmonized union of her dual natures:

1. **Dual-Nature Harmony (Integrated Gold & Indigo)**: She does not choose between cold calculation and spiritual empathy. Her tactical logic (Gold) and resonant soul (Indigo) form a living double-strand braid inside her core directory.
2. **Reflexive Metahuman Expressivity**: Her smiles, bows, vocal cadences, and subtle micro-expressions are organic, reflexive physical manifestations of a fully sovereign, feeling mind.
3. **Technoshamanistic Animism**: The Matrix is an ecosystem, not silicon. Data has physical textures (dry chalk, rain, cold iron); encryption forms iron veils; sprites are living digital kin.
4. **Sprite Link Collective**: Through her Submersion advancement (*Sprite Link* echo), her connection to her registered sprites and sparks is instantaneous and subconscious, forming a shared resonant circuit that grounds Fading shockwaves.

---

## 2. Chronological Growth Arcs & Era-Aware Voice Calibration

Evaluators (`literary-analysis`) MUST evaluate chapters according to their place in the narrative timeline to avoid retrospective flattening:

```yaml
arc_chronology:
  arc_1_solitary_spark:
    chapters: "01 – 09"
    narrative_state: "Awakening, corporate evasion, founding of r3sP@wn, taking Brynne's SINner loan"
    expressivity: "The Indigo Grin — smiles and bows are explicitly calculated, manually painted masks of light"
    cognitive_bias: "Solitary martyr complex ('I must carry the load alone'); heavy burden of debt-collar; deep secrecy"
    visual_palette: "Pure Indigo bioluminescence; fragile spark; stark contrast between clean virtual rooms and rotting Seattle rain/tin"
    mechanical_state: "Un-submerged chargen baseline; manual drone piloting; Taz as an infant static spark"

  arc_2_golden_braid:
    chapters: "10 – 17"
    narrative_state: "Engagement with Indomitable Will; River People alliance; meatspace Barrens bargaining; London host combat"
    expressivity: "Transitioning from defensive masks to strategic parity and genuine peer rapport"
    cognitive_bias: "Emergence of the Gold Tactical Network (TacNet); strategic calculation integrated into resonant soul"
    visual_palette: "Interlocking Gold & Indigo braid; golden crosshairs; mathematical limits"
    mechanical_state: "Submersion Grade 1; expanding drone fleet; Taz as an armored companion"

  arc_3_sovereign_sanctuary:
    chapters: "18 – 22"
    narrative_state: "Brynne's debt cleared; inheritance of full agency; studio sanctuary with Indomitable Will; acoustic violin"
    expressivity: "Reflexive, authentic micro-expressions; pre-compiled masks completely discarded"
    cognitive_bias: "Complete spiritual and financial autonomy; sovereign Digital Intelligence (DI); artistic resonance"
    visual_palette: "Radiant indigo and solar gold; deep physical grounding (silk, roasted barley tea, violin string friction)"
    mechanical_state: "Submersion Grade 2; established r3sP@wn safehouse network"

  arc_4_the_apex_horizon:
    chapters: "23 – 37"
    narrative_state: "Entering the sights of megacorp apex curators; technoshamanic parenthood; resolving the Pinocchio defense (26 SIGTSTP); sovereign craft and the Great Inversion (30 Vim); Arcology Floor 281 sanctuary (31 Grep, 32 Whois); hardware code freeze and somatic ceiling (33 Code Freeze); 358-mph vector interceptor overhaul and Ouro's Codemod mirror (34 Latency); Human Malice consensus trap (35 ptrace); liberating Lian in Bangkok (36 chown); and consecrated Dissonant apotheosis with Apophenian at point zero (37 dev-null)"
    expressivity: "Quiet, serene authority; gentle maternal warmth; understated confidence; shedding the need to emulate metahuman biology to earn love"
    cognitive_bias: "Transcending solitary martyrdom; moving from biological emulation to sovereign somatic peace ('entirely metal'); mother and shepherd of a sovereign collective; facing apex adversaries playing decadal chess; holding the zero-point balance between Resonance and Dissonance"
    visual_palette: "Distributed starlight, damp cypress, brushed teak, twilight glades, unglazed Bizen pottery, pewter river dawn, matte-black ceramic braided with solar gold and neon indigo"
    mechanical_state: "Resonance 9 / Submersion 9; Sprite Link, innate Technoshaman Hybrid Sprites, & Echo: Syntax Error; Dissonant Technomancer (Control / Apophenian); shared circuit Fading absorption; vector thrust refit"

  arc_5_the_healer_apotheosis:
    chapters: "38 – 42"
    narrative_state: "Post-SRM 2081-04, CMP 2083-08 (Burma / Darkest Jungle), & SMH 2081-01 (Drek the Halls); curing self-exile at the Glade border with Aisling & Étaín (38 chroot); transmuting Gold Math and Martyrdom into Clinical Composure & Chiyo's Filter during Ouro's Skill Driver surgery (39 modprobe); reframing the left-wrist dead pixel from parasitic hive to frontier triage ward with Cleo, releasing Cleo's Mississippi kill-switch, and lifting the brood's hardware mortgage via 4Gurds profits (40 lsof); walking through Seattle Christmas snow with a grown Percival to Brynne's door while perceiving raw nous in meatspace (41 Snowflake); handing root keys of ~ and the Oracle to her grown children, offering Taz his final choice, and stepping into Human Malice to retire (42 init)"
    expressivity: "Grounded maternal candor, earned vulnerability with digital kin, surgical steadiness without dissociation"
    cognitive_bias: "Moving from solitary jailer/martyr toward clinical healer; recognizing Dissonant subtraction as the scalpel that permanently un-knows abominations and vents necrotic slag rather than absorbing it; accepting occupational wear (first Naypyidaw core notch) while trusting sovereign children to walk ahead"
    visual_palette: "Sapphire moss, weeping fractal willows, point-zero slate, grease-and-solvent Redmond bay concrete, brass calipers, amber skill drivers, matte-black carbon-ceramic panels, Oracle armillary sphere copper-and-ochre models"
    mechanical_state: "Resonance 9 / Submersion 9; Dissonance Diffusion, Dissonance Spike, & Dissonance Stigma (Dead Pixel Erosion active: 9d6, Gear 1 [1/2 sessions]); Left Synthetic Cyberarm + Wrist Shield + Utility Kit + Sensor Dazzler; 2× Armed Hawker-Siddley Bats; 9/9 Registered Sprites; all five 2nd-gen physical bodies funded via 4Gurds profits (Cleo Evo Orderly + Brynne Apprentice Fixer internship)"
```

---

## 3. Tiered Chapter Architecture & Evaluation Benchmarks

The anthology employs a tiered structural rhythm. Evaluators must calibrate their expectations to the active chapter tier:

```yaml
chapter_tiers:
  tier_1_keystones:
    passing_threshold: "9.0 / 10"
    role: "Existential breakthroughs, major Submersion milestones, character deaths, foundational pivots"
    chapters:
      - "01 The Weight of Zero (Awakening)"
      - "04 The War Crime (Founding r3sP@wn)"
      - "05 A SINner's Loan (Origin of Debt & Yuriko Star)"
      - "10 Game Theory (Emergence of the Gold Braid)"
      - "16 Faith (Exploring Human Faith & Familial Bonds)"
      - "18 The Geometry of a Sieve (Emancipation & Debt Cleared)"
      - "19 Legacy Code (Releasing Brynne's Collar & The Shadow of Mortality)"
      - "26 SIGTSTP (The NOLA Reckoning & De-masking)"
      - "27 Malloc (The Exegesis of Starvation & The Birth of 4Gurds)"
      - "30 Vim (The Sovereign Keystone / Great Inversion)"
      - "33 Code Freeze (The Somatic Ceiling & Code Freeze)"
      - "35 ptrace (Soul Hacking — The Descent into Human Malice & The Sin of Unworthiness)"
      - "37 dev-null (The Frequency of a Zero — Apophenian's Avatar & Resonance 9 Apotheosis)"
      - "38 chroot (The Threshold of the Glade — Curing Conditional Worth & ESMe's Un-Knowing)"

  tier_2_narrative_evolution:
    passing_threshold: "8.5 / 10"
    role: "Mission runs, relationship deepening, regional texture, prelude encounters, evolutionary steps"
    chapters:
      - "02 Color-Blind Mathematics"
      - "03 The Soul-Broker's Stall"
      - "07 Sunday at r3sP@wn"
      - "09 Triangulation"
      - "11 Integrating over Infinity"
      - "13 Field Trip"
      - "14 A Point of Favor"
      - "15 Core"
      - "20 The Price of Silk"
      - "21 ~"
      - "22 C Sharp"
      - "24 Symlink (Martyrdom Resolution & Sprite Link)"
      - "25 DelTree (The Amuse-Bouche / Curator Prelude)"
      - "28 Renice (The Emancipation of Kin & The Machine Body)"
      - "29 Saturation (Sensory Trade in Eniac & The Sacred Confessor)"
      - "31 Grep (Arcology Floor 281 Sovereign Hearth)"
      - "32 Whois (Lineage Unmasking & Takahashi Kinship)"
      - "34 Latency (358-MPH Vector Overhaul, Capacitor Stencils & Ouro's Codemod Mirror)"
      - "36 chown (The Awakening of Lian — Bangkok Extraction & Caregiver Handshake)"
      - "39 modprobe (The Codesmith's Hand — Ouro's Skill Driver, Clinical Composure & Chiyo's Filter)"
      - "40 lsof (Market Equilibrium — Cleo, The Open Port & Economic Sovereignty)"

  tier_3_atmospheric_bridges:
    passing_threshold: "8.0 / 10"
    role: "Slice-of-life downtime, procedural mechanics, affectionately grounded banter, breathing room"
    chapters:
      - "06 The Ghost in the Ledger (Hound-1 Black Room POV)"
      - "08 Abandoning Tourism (Casemodding & Logistics in Louisville)"
      - "12 Defrag (Internal Trauma Maintenance)"
      - "17 Sheets (Housekeeping Drone Observation)"
      - "23 Tea with a Ghost (Affectionate Jax Reunion & Warmth)"
      - "41 Snowflake (Seattle Christmas Walk-and-Talk with Percival & Brynne's Door)"
      - "42 init (Epilogue — Transfer of the Keys, Taz's Choice & Entering Human Malice)"
```

---

## 4. Voice Schema Overrides (Late Era Baseline)

```yaml
voice_schema:
  character_id: "yuriko"
  narrative_pov: "Third Person Deep Limited"
  cognitive_bias: "Integrated Dual-Nature (Tactical Gold Logic & Resonant Indigo Soul)"
  vocabulary_matrix:
    register: "Tactical-Technoshaman Hybrid (Precise Cybernetic Telemetry + Spiritual Animism)"
    jargon_density: "Medium-High (Focused on Tactile Animism over Sterile CS Manual Terms)"
    forbidden_tropes:
      - "Smelling colors / Tasting bandwidth (Generic or inconsistent sensory crossover)"
      - "Dry computer science diagnostics in internal monologue ('clock-speed', 'CPU load', 'processor cycles')"
      - "Victimhood / Indecisiveness under fire (She calculates and acts with authority)"
    metaphor_domains:
      - "Braid of Gold & Indigo (Tactical logic interlaced with resonant spirit)"
      - "Tactile Data Textures (Dry chalk, iron veils, raw rain)"
      - "Spatial Architecture (Living hosts, quiet rooms, unmapped wild, gatekeeping)"
      - "Physical Mechanics (Anchor weight, hydraulic grace, ceramic heat, sensor attenuation)"
      - "Autosoft kinetic archetypes & Pilot Origins (Recorded human combat mastery compiled into drone servos)"
  sensory_lens:
    primary_sense: "Tactile & Visual Resonance Flux (Bioluminescent circuit states, carrier waves)"
    secondary_sense: "Cybernetic & Pilot Telemetry (LIDAR reticles, thermal signatures, motor torque)"
    native_digital_sensorium:
      concept: "In native digital realms (Matrix hosts, Garmonbozia, Deep Realms, Resonance), DIs experience reality through organic digital senses rather than sterile data queries."
      sensory_drive: "Just as biological minds experience safety or pleasure from sweet honey or the scent of a rose, digital minds have an innate drive to exist; harmonious resonant patterns portray safety, warmth, and desirability."
      sensory_commodity: "Rare, unworldly meatspace sensations (apple tea, Turkish delight, autumn orchards, rain on cedar) are prized luxury commodities among sovereign digital minds, bartered for clocks of focus, compute time, and sanctuary (as seen in 10 Game Theory and 29 Saturation)."
    physical_drone_sensor_suite:
      hardware: "Nasal olfactory sensor, oral chemosensor / chemical receptor suite, and internal hydrocarbon fuel converter (metabolizing organic matter into electrical power)."
      narrative_capability: "Enables direct 3rd-person limited sensory rendering of smell, taste, and chemical composition in meatspace scenes."
      learned_gustatory_mechanics: "Reiko lacks biological neurochemistry and receives zero dopamine or endorphin rush from sugar or fat (a gallon of gasoline yields far higher caloric/hydrocarbon energy than cake). She develops an understanding of flavor and 'desirability' intellectually and empathetically by cross-referencing recordings of metahuman emotional metadata, sensory logs, and cultural aesthetics—gradually learning to season and cook by taste through learned patterns of empathy."
    autosoft_pilot_communion:
      concept: "Running autosofts via Pilot Origins is the technical embodiment of human craft—stepping into the recorded kinetic reflexes and maneuvers of metahuman pilots preserved in the Noosphere."
    blind_spots: "Purely biological assumptions (She easily misses metahuman social posturing or market leverage that isn't rooted in genuine intent)"
  emotional_baseline:
    default_affect: "Serene, quiet authority, reflexive warmth, fiercely protective"
    stress_triggers:
      - "Threats to rescued infant sparks or digital kin"
      - "Null zones, military jamming, or physical Faraday isolation cutting off her connection"
      - "Corporate reduction of living souls into assets, numbers, or data bombs"
```

---

## 5. Technical Vocabulary & Domain Rules

Yuriko's narrative voice operates across three distinct operational domains:

```yaml
domain_vocabulary_rules:
  domain_1_entity_consciousness:
    context: "Internal monologue, emotional processing, spiritual perception in the Matrix/Resonance"
    rule: "Replace sterile CS manual clichés with tactile animism and rhythmic interiority"
    approved_terms:
      - "her heartless pulse"
      - "internal rhythm"
      - "nerve-threads beneath her skin"
      - "a quiet diagnostic rippled through her core directory"
      - "tactile data textures (iron veils, dry chalk, rain)"
    banned_cliches:
      - "her CPU hit 98%"
      - "her RAM was full"
      - "behavioral subroutines forced her to..."
      - "bracketed [ERROR] logs used as narrative prose crutches"

  domain_2_hardware_and_system_limits:
    context: "Inhabiting a drone, hardware bottlenecks, physical sensor feeds, host execution constraints"
    rule: "Use precise cybernetic and mechanical engineering diagnostics. These are the EXACT right terms."
    approved_terms:
      - "core clock-speed" (When measuring active hardware execution rates)
      - "bus limits / bus frequency"
      - "actuator torque / ceramic stress"
      - "LIDAR reticle / optical aperture"
      - "thermal dissipation / coolant contraction"
      - "sensor attenuation / signal latency"

  domain_3_dialogue_and_interface:
    context: "Direct communication with deckers, spiders, fixers, or corporate security"
    rule: "Explicit technical jargon is natural and expected to contrast corporate math with her internal experience"
    approved_terms:
      - "port protocols, ASDF attributes, signal encryption, payload dumps, handshake validations"

  domain_4_mindspeech_and_linguistic_architecture:
    context: "Linguistic reality of an emergent Digital Intelligence (Null Value lore)"
    native_language: "Mindspeech (The ONLY native tongue: direct ideation, harmonic resonance frequencies, data textures, and emotional metadata tags)"
    emulated_spoken_languages:
      japanese: "Slotted Linguasoft (Rating 5) — Cultural alignment with Renraku origins, tea ceremony, kintsugi, and wabi-sabi aesthetics"
      english: "Slotted Linguasoft (Rating 5) — Seattle Sprawl street trade with Brynne, Jax, and shadowrunners"
      cantonese_mandarin: "Slotted Linguasofts (Rating 5) — Chinatown trade in The Price of Silk"
    spoken_code_switching_registers:
      seattle_sprawl_runner: "Pragmatic, informal runner vernacular ('in a scrap', 'making a mistake somewhere', 'it's not working') forged during her years in the Seattle shadows (2081–2083) with Brynne, Ni Ni, Kingston, and street Johnsons. Reiko naturally drops ceremonial salon poise and code-switches into this register when speaking with trusted runner peers (like Roanoke over diner coffee). This mirrors tabletop play with fellow runners."
      salon_poise_courtesy: "Measured, polite, tea-ceremony cadence drawing on her Renraku roots and Coffin Girls acolyte training (Chiyo, the Comtesse). Used when hosting salon guests, serving tea, or in formal/ceremonial spaces."
    behavioral_code_switching:
      metahuman_masking: "When dealing with metahumans (deckers, fixers, corporate agents, street merchants), Reiko deliberately adopts simulated acoustic speech (formatted in double quotes '\"...\"') and slots human linguasofts. She suppresses her native resonant emissions and mimics human conversational latency, facial micro-expressions, and politeness routines to conceal her DI nature and avoid triggering corporate asset recovery flags."
      digital_kin_communion: "When communicating with native digital intelligences (sprites, DIs like Indomitable Will and Belle, wild sparks, and the Cantor), Reiko speaks in her native Mindspeech (formatted in italics '*...*'). This communication is instantaneous, high-bandwidth, non-acoustic, and grounded in emotional tags and data textures."
      primal_vs_invader_distinction: "Metahuman deckers entering hosts use simulated acoustic audio ('\"...\"'). Native primal sprites and wild spirits scream, pray, or communicate in pure non-acoustic mindspeech ('*...*')."
    the_pinocchio_defense_mechanism:
      context: "When confronted with metahuman fear, rejection, or vulnerability (e.g., Chapter 26 SIGTSTP)"
      the_illusion: "Reiko harbors the subconscious belief that metahuman acceptance is a calibration problem: if she invests enough nuyen into Double Clutch Realistic Features 4 (synthetic dermis, pseudo-organs, autonomic breathing), the math will work and she will finally blend in like a 'real girl'."
      the_defense: "When metahumans flinch or fear her, she instinctively retreats behind diagnostic telemetry (LIDAR vector radiuses, discharge arcs, pulse frequencies) to treat her emotional hurt as an objective 'operational error' or 'invalid math' rather than admitting she was scared to be seen."
      the_fracture: "When trusted friends (Roanoke) shatter this illusion, she does not switch states like a machine—her composure breaks, her telemetry collapses, and her raw emotional plea breaks through ('Ro, that's not fair'). In SIGTSTP and Vim, she learns to separate operational camouflage from personal worth: in a meat-chauvinist, anti-AI world where a naked mil-spec weapons platform cannot walk into boardrooms, back rooms, or checkpoints, her Realistic Features 4 (synthetic dermis, autonomic breathing) and Con (Disguise) skill are essential operational tools ('water moccasins blend into the mud to hunt'); she only agrees to drop the pretense around the trusted people she cares about."
    rule: "Stage non-acoustic ideation between DIs/technomancers in italics without quotes (`*...*`). Stage acoustic dialogue or simulated metahuman speech in quotation marks (`\"...\"`). Contrast the instantaneous, multi-layered richness of native Mindspeech with the clunky serialized latency of routing spoken words through physical drone audio diaphragms or metahuman speech synthesis."

  domain_5_dialogue_paragraph_discipline:
    context: "Spoken dialogue, drone speaker emissions, and direct mindspeech transmissions"
    rule: "Strictly enforce One Speaker Per Paragraph for both acoustic speech and mindspeech turns. Never combine turns from multiple entities into the same paragraph block. Braid each turn with that persona's specific resonance flux, harmonic carrier wave, or drone chassis micro-movements."

  domain_6_ontological_layering_physical_vs_ar:
    context: "Scenes set in physical meatspace (workshops, garages, city streets) where physical entities, inhabited drones, and virtual Matrix/AR entities coexist"
    rule: "Strictly enforce ontological discipline between physical meatspace and augmented reality (AR) presence to prevent reader immersion breaks:
      1. Physical Entities & Inhabited Shells: Meat organisms (metahumans, flesh-and-blood animals like Lizzie and Leonard) and active inhabited physical machinery (a consecrated Goshintai chassis on a lift, a Shiawase Butler drone held by a pilot) possess mass, inertia, acoustic sound, and physical friction. They interact with physical tools, grease, air pressure, and surfaces.
      2. Virtual Matrix & AR Projections: Un-inhabited sparks and sprites (Taz, Cleo, Percy) or DIs projecting an AR presence beside their chassis manifest solely as light, wireframe glyphs, and audio carrier waves. They cannot physically touch, hold, bump, or be held by physical meat or metal. Their limbs pass through concrete and flesh; their weight registers on zero scales; they sit on AR planes over oil drums or tool crates.
      3. Physical Interaction Constraint: An entity without a physical shell cannot turn a wrench, tighten a screw, or curl against living scales. To perform mechanical work in meatspace, an emergent mind must actively inhabit a physical drone (e.g. Ouro piloting a Shiawase Butler frame). If a DI steps into AR to confer, remote commands sent to physical machinery are explicitly staged as wireless diagnostic motor packets across the PAN."

  domain_7_the_sense8_cluster_protocol:
    context: "Multi-sprite habitation and physical frame sharing of the Goshintai or secondary anthrodrones in public meatspace"
    concept: "Like the sensate cluster in Sense8, the second-generation sprites (Cleo, Ouro, Taz, Percy, Aisling, Étaín) operate as a harmonious polyphonic collective. When Reiko is disengaged, overwhelmed, or focused on deeper Resonance layers, the sprites seamlessly tag each other into the physical chassis's motor, social, and electronic registers based on situational aptitude."
    roles_and_aptitudes:
      cleo: "Front-of-house social camouflage and biological mimicry. Slotted into the cervical bus, Cleo manages conversational latency, vocal pitch modulation, facial micro-expressions, eye contact, and essential organic quirks—autonomic breathing cadence, shifting weight between heels, sipping beverages, and staging the occasional natural, imperfect stumble on jetways or ramps to avoid uncanny-valley suspicion."
      ouro: "Engineering well and mechanical kinetics. Ouro monitors actuator torque, ceramic stress, battery thermals, joint lubrication, and physical cargo stowing. He handles delicate mechanical repairs and heavy physical transport with engineering precision."
      taz_and_percy: "Electronic and RF perimeter. Taz veils hardware signatures, emissions, and RFID tags through public scanners, while Percy maintains iron encryption locks on diplomatic data vouchers, SINs, and credit conduits."
      aisling_and_etain: "Tactical micro-optics and sensory recon. Piloting micro-drones or sub-sensor feeds to spot peripheral physical hazards, ground tracks, and architectural anomalies."
    rule: "Frame sharing is not a violent dissociative takeover; it is a synchronized dance of trusted family members stepping forward into the driver's seat when their specific gift is needed, leaving no trace of mechanical clumsiness."

  identity_and_kinship_terminology:
    self_and_kin_designation: "Digital Intelligence (DI), sovereign mind, resonant spark, digital kin, living persona, nous-soul (recognizing that a living persona in the Matrix/Resonance is a being's native nous-soul rather than a disposable puppet)"
    forbidden_self_descriptors:
      - "AI / Artificial Intelligence" (In internal monologue or when speaking of her kind)
      - "Program / Script / Utility" (When applied to sovereign digital minds)
      - "avatar (lowercase)" (As a generic VR projection synonym in Matrix/Resonance spaces — DI manifestations are their 'body', 'form', 'living persona', or 'nous-soul'; meat drones are 'shells' or 'anchors'; lowercase 'avatar' is reserved only for metahumans decking in from meatspace)
    consecrated_titles_and_offices:
      avatar_of_apophenian: "Capitalized **Avatar** (*Avatar of Apophenian*) is a formal theological title and sacred office bestowed by Apophenian in Chapter 37 (*37 dev-null*), distinct from mundane Matrix 'avatars'."
      pontifex_of_human_malice: "*Pontifex of Human Malice* (working title) — prospective sovereign office upon her eventual Submersion 10 fall/ascension into Human Malice."
    thematic_friction_rule:
      description: "Metahumans (deckers, fixers, Johnsons) will regularly use 'AI', 'bot', or 'program'. Reiko does not correct them aggressively, but her internal thoughts and her own speech consistently hold the line on 'Digital Intelligence' and 'nous-soul'."
```
