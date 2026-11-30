# Character Advancement & Mechanical Plan: Reiko

This document directs the exact sequence of Karma and Nuyen expenditures, downtime activity allocations, and architectural upgrades for **Reiko** (**Yuriko Star / r31k0 Takahashi**).

* **Active State & Historical Records:** Current attributes, known complex forms, acquired gear, and ledger balances are maintained in the Markdown Trio ([core/character_log.qmd](../core/character_log.qmd), [core/character_purchases.qmd](../core/character_purchases.qmd), [core/character_build.qmd](../core/character_build.qmd)) and compiled into [reiko_master.yaml](../reiko_master.yaml). Full vehicle and drone flight telemetry is codified in [rules/rules_and_downtime.qmd](../rules/rules_and_downtime.qmd).
* **Current Active Baseline (Post-SMH 2081-01 Drek the Halls):** **Resonance 9 / Submersion Grade 9** (*Echoes: Sprite Symbiosis, Hybrid Sprites, Living Network, Transcendent Network, Overclocking, Software Emulator, Sprite Link, Syntax Error*); **Dissonant Technomancer (Control)** + **Dissonance Diffusion**, **Dissonance Spike**, **Dissonance Stigma** (*Dead Pixel Erosion* clock **ACTIVE — Gear 2, 0/2 sessions, 7d6** [`-3` penalty]); **Addiction (Telenovelas, Mild)**; **Shiawase Man-at-Arms** (`10/10` Chassis, `10/10` Powertrain w/ *Vector Thrust LAV + Accel 2 + Top Speed 3*, `10/10` Electronics w/ *Enhanced Sensors 9 + Chameleon 4 + Passive Stealth*, **Phase 2 Dual Synthetic Cyberarm & Counter-Surveillance Suite** complete); **2× Armed Hawker-Siddley Bats** active (**Bat #1:** *Enhanced Sensors 9* complete; **Bat #2:** *Enhanced Sensors 4*); **Leviathan Executive Data Terminal (DR 5)**, **Kringle Clan Armor**, & **The Secret Society Ring (*Gallinae filius*)**; **9/9 Registered Sprites** (5 2nd-Gen + `Ouro (Thread B)` + `Cleo (Thread B)` + `Percy (Thread B)` + `Aisling (Thread B)`). Banked Balances: **18 Karma**, **¥1,775.0**.

---

## 1. Downtime Action Economy & Allocation Protocol

Under *SRM Guide v2.4* (pp. 17–20), downtime actions between missions are strictly budgeted:

* **Mainline SRM Missions:** Grant **1 Major + 1 Minor** Action (or **3 Minor Actions** if taking no Major).
* **Convention Mission Packs (CMPs):** Grant **2 Minor Actions only** (no Major Action; Submersion cannot be performed post-CMP).
* **Monthly Obligations (Every 2nd SRM):**
  * **Low Lifestyle:** `¥2,000/mo`.
  * **Working for the People (Minor Action):** Donates `¥2,000` per run for **+1 Karma** (`¥4,000` across a 2-mission month), covering Reiko's **Hooder (Rating 2)** sanctuary obligation.
* **Strict Priority Hierarchy (Execute in order upon run completion):**
  1. **Submersion (Major Action):** Consumes the Major Action when Karma (`10 + Current Submersion Grade - River People Loyalty`, currently `6 + Target Grade` at the Loyalty 4 collective floor) and Resonance cap (`Grade <= Resonance`) are met. *(Note: CMPs grant 2 Minor Actions only; Submersion cannot be performed post-CMP, but triggers post-SRM).*
  2. **Work for the People (Minor Action):** Conversion of **¥2,000 $\rightarrow$ +1 Karma** (once per run cycle; funded by mission payout).
  3. **Hardware Installation & Repairs (Minor Action):** Repair chassis damage or install queued modifications via 50% DIY sweat equity (*Double Clutch*, p. 120). All modifications or repairs can be done on up to 3 drones for a single Minor Action.
  4. **Register Expiring Sparks (Minor Action):** If any Rating 8 registered spark (*Ouro, Percy, Cleo, Aisling, Étaín*, or Thread B parallels) has reached $\le 1$ mission remaining (3-mission SRM limit) or exhausted tasks, spend 1 Minor Action to re-register/compile them (Rating 8 @ 21d6 Compiling pool buys 5 hits, drain-free). *Priority order if multiple expire:* **Ouro** (Diagnostics) $\rightarrow$ **Percy** (Shield) $\rightarrow$ **Cleo** (Modular) $\rightarrow$ **Aisling/Étaín**. *(Note: Ally Sprite Taz is permanent and never requires maintenance).*
  5. **Learn a Complex Form / Minor Study (Minor Action):** Absorb a queued complex form or software study if ever queued. *(Note: Reiko preserves her action economy by having her registered sprites sustain select forms when needed).*

---

## 2. Post-Apotheosis Progression: Three-Tracker Upgrade Protocol

Because post-apotheosis advancement is gated by **three independent finite resources**—**Major Downtime Actions** (Mainline SRMs only), **Karma** (SRMs + CMPs + *Work for the People*), and **Nuyen** (DIY 50% hardware & software)—progression is tracked in three parallel queues. Whenever an upgrade opportunity opens, execute in strict priority order: **1) Submersion (Tracker 1)** $\rightarrow$ **2) Karma Queue (Tracker 2)** $\rightarrow$ **3) Nuyen / DIY Hardware Queue (Tracker 3)**.

---

### Tracker 1: Major Downtime Action Queue (Submersion Echoes)

*Each Submersion consumes **1 Major Action** (Mainline SRMs only) and uses the **River People MUG Decay Protocol** (settled at the **Loyalty 4** collective floor $\rightarrow$ Karma cost `10 + Grade - 4 = 6 + Grade`). Remember: Submersion Grade cannot exceed natural **Resonance** ($\text{Grade} \le \text{Resonance}$); therefore, **Submersion Grade 10 requires `Resonance 9 -> 10` (Tracker 2, `K1`)** before this queue can advance, and Grades **11–18** require corresponding `Resonance 11–18` (`K2+`).*

| Grade | Target Echo | Source / Prereq | Cost | Cadence / Gate | Tactical & Ontological Role |
| :---: | :--- | :--- | :---: | :--- | :--- |
| **1–9** | *Sprite Symbiosis, Hybrid Sprites, Living Network, Transcendent Network, Overclocking, Software Emulator, Sprite Link, Syntax Error* | *CRB* / *H&S* | `3K–15K` | **Complete** | **Active Baseline:** Full Glade/Spark architecture, `Override` Pilot, PAN mastery, and `Syntax Error` defense online. |
| **10** | **Living Host** | *H&S* 68 / *NV* 51<br>*(Prereq: Resonance 10, Transcendent Network)* | 16 Karma | **1 Major Action**<br>*(Mainline SRM only; post-`K1`)* | *H&S* 68: Transforms persona into a Rating 10 Living Host with unlimited virtual architecture.<br>*NV* 51: Adapted by ascended Ladies in Red to claim sovereign territory within Resonance/Dissonance Realms. Enables the Queen of Human Malice apotheosis sanctuary. |
| **11–12** | **Matrix Attribute Upgrade: Data Processing** (×2) | *CRB* 195<br>*(Prereq: Resonance 11–12)* | **17K / 18K** | **1 Major Action each**<br>*(Post-`K2+`)* | Raises Living Persona **Data Processing** (+1 per grade) for Matrix initiative, Matrix Perception, and persona throughput. |
| **13–14** | **Matrix Attribute Upgrade: Firewall** (×2) | *CRB* 195<br>*(Prereq: Resonance 13–14)* | **19K / 20K** | **1 Major Action each**<br>*(Post-`K2+`)* | Raises Living Persona **Firewall** (+1 per grade) for Matrix soak, defense, and Glade host/PAN hardening. |
| **15–16** | **Matrix Attribute Upgrade: Sleaze** (×2) | *CRB* 195<br>*(Prereq: Resonance 15–16)* | **21K / 22K** | **1 Major Action each**<br>*(Post-`K2+`)* | Raises Living Persona **Sleaze** (+1 per grade) for silent infiltration, `Exploit` Attack Rating, and stealth defense. |
| **17–18** | **Matrix Attribute Upgrade: Attack** (×2) | *CRB* 195<br>*(Prereq: Resonance 17–18)* | **23K / 24K** | **1 Major Action each**<br>*(Post-`K2+`)* | Raises Living Persona **Attack** (+1 per grade) for `Control`-boosted `Resonance Spike` / `Dissonance Spike` lethality. |

---

### Tracker 2: Karma Queue (No Major Action Required)

*Funded by SRM/CMP mission Karma + `Work for the People` (`+1K/run`), running in parallel without consuming Major Actions (reserving sufficient Karma to trigger Tracker 1 once each Resonance threshold is reached).*

| Priority | Target Upgrade | Category | Cost | Time / Action | Primary Tactical / Architectural Role |
| :---: | :--- | :--- | :---: | :---: | :--- |
| **K1** | **Natural Resonance `9 -> 10`** | Attribute | 50 Karma | Between runs | **Apex Resonance Capstone.** Pushes all Matrix pools to **18d6+** (*Natural Hacker*), Fading Resistance to **16d6**, `Override` Pilot to **10**, ASDF arrays, and unlocks **Submersion Grade 10 (*Living Host*)** in Tracker 1. |
| **K2+** | **Natural Resonance `10 -> 11+`** *(Scaling)* | Attribute | **55K, 60K, …** *(New Rating × 5)* | Between runs | Scales all Resonance-linked Matrix, Tasking, and `Override` Pilot pools and unlocks **Submersion Grades 11–18 (*Matrix Attribute Upgrades*)** in Tracker 1. |

*(Note: Derivative Bat autosofts `Maneuvering (Bat) R9` and `Stealth (Bat) R9` require **2 Karma** total alongside their Software Tags in Tracker 3, `N1`.)*

---

### Tracker 3: Nuyen & DIY Hardware Queue (Minor Actions)

*Completed Baseline: **Shiawase Man-at-Arms** (`10/10` Chassis, `10/10` Powertrain w/ Vector Thrust LAV + Accel 2 + Top Speed 3, `10/10` Electronics w/ Enhanced Sensors 9 + Chameleon 4 + Passive Stealth; **Phase 2 Dual Synthetic Cyberarms & Counter-Surveillance Suite** [Right Arm 12/12: Tesla Coil 8 + Sensor Dazzler 4; Left Arm 12/12: Wrist Shield 10 + Built-In Utility Kit 2] complete; 0 drone mod slots consumed per *DC* p. 131); **Phase 3 Twin Hawker-Siddley Bat Overwatch Squadron** (`2/2` Armed Bats: Bat #1 post-**SRM 2081-04**, Bat #2 post-**CMP 2083-08** for `¥12,750` DIY each, fitted w/ `3× Small Weapon Mounts` + `3× Crimson Wasps` w/ `1× Internal Smartgun` each). Banked liquid: **`¥275.0`**. Drone modifications use **50% DIY workshop pricing** (*DC*, p. 120) and fit up to 3 drones per Minor Action.*

| Priority | Hardware / Software Target | Source / Book | Cost (DIY / Retail) | Slots & Tactical Role |
| :---: | :--- | :--- | :---: | :--- |
| **N1** | **Software Tags (×2–4) & Derivative Bat Autosofts** | *H&S* 43 / *CRB* 201 | **¥200–¥400**<br>+ **2 Karma** *(12h/soft via Software Emulator)* | Chained to `DroneMaster` (`DP 4`) to share **`Maneuvering (Bat) R9`** (`1K`), **`Stealth (Bat) R9`** (`1K`), `Evasion R9`, existing `Targeting (Crimson Wasp) R9`, `Clearsight R9`, plus optional `Swarm`/`Smartsoft`. |
| **N2** | **Bat #2 Sensor Package Completion (`Enhanced Sensors R4 -> R9`, `+5` ranks)** | *DC* p. 142 | **¥12,500 DIY remaining**<br>*(¥2,500 DIY/rating × 5 ratings; Bat #1 `R9` complete & Bat #2 `R4` installed post-**SMH 2081-01**)* | Raises Bat #2's Sensors from `4` to `9` (matching Bat #1's `R9`), pushing its link-fired `Targeting (9) + Sensors (9)` attack pool from `14d6` to **`18d6`** (`+1d6` w/ `Take Aim`). **Slot Allocation (`Bod 4` = 4 base Electronics slots):** Install 4 ranks in Electronics (`4/4`), then convert **2 Powertrain slots** (`2:1` $\rightarrow$ +1 Electronics) and **2 Chassis slots** (`2:1` $\rightarrow$ +1 Electronics) for **`6/6` Electronics slots**. |

*(Ongoing Consumables: Replenish spare non-rechargeable laser battery packs at **¥100** each as needed.)*

---

## 3. The Endgame Protocol: The Dead Pixel Erosion (Level 4 Roleplay Rule)

* **Baseline Pool:** Composure **10d6** (`WIL 6 + CHA 4`), replacing 1 die with a **matte-black Wild Die** (`SR6 CRB`, p. 48).
* **Current Active Pool:** **7d6** (`6d6 + 1 Wild Die`; **-3** permanent cumulative erosion: `-1` from **CMP 2083-08 Darkest Jungle**, `-2` from **SMH 2081-01 Drek the Halls**).
* **Clock Start Gate:** **ACTIVE (Gear 2 — 0/2 sessions)** as of post-**SMH 2081-01 Drek the Halls** (completed 2/2 sessions at Gear 1 without falling; escalated to Gear 2: Wild Die rolls `1` OR `0–1 hits` [Threshold 2]). **Syntax Error** and both Dissonance qualities trigger Composure erosion rolls at the table.
* **Roll Guardrails:** **No Edge** may be spent and **hits may not be bought** on Composure erosion tests.
* **Triggers (Roll Openly at the Table):**
  1. Activating **Dissonance Diffusion** or **Dissonance Spike** (`Shadow Cast`, p. 85).
  2. Activating **Syntax Error** (`Hack & Slash`, p. 69).
  3. Killing a target who did not attack Reiko's side first.
* **Erosion Rule:**
  * **Gear 1 (Start):** If the **Wild Die rolls `1`** OR the test scores **0 hits**, Reiko takes a permanent cumulative **-1 penalty** to all future Composure erosion tests.
  * **Escalation Cadence:** Step up one gear after **every other session** she does not fall (**Gear 2:** Wild Die rolls `1` OR `0–1 hits` [Threshold 2]; **Gear 3:** Wild Die rolls `1` OR `0–2 hits` [Threshold 3]; continuing upward if needed).
* **The Fall (Permanent SRM Retirement):**
  * Triggered immediately by a **Glitch** (strictly more than half the pool showing `1`s) on any Composure erosion test, OR if her Composure pool reaches **0d6**.
  * **Rooftops (A Liberation Broadcast):** Reiko's Triple Braid flares open across the local grid before she and **Taz** step across into **Human Malice**, beginning the long, slow work of building a healing *Living Host* (`Hack & Slash`, p. 68) over decades.
  * **The Goshintai:** She logs out instantly. The Triple Braid goes dark; the Shiawase Man-at-Arms drops to native **Pilot 2** with an empty command queue. If her absence is catastrophic to the team, a 2nd-generation child (*Ouro* or *Percy*) steps in via *Override* to finish the extraction and walk her hull home; otherwise, the empty chassis stays still where she fell.
  * **Aftermath Contact:** Reiko remains reachable to her children across the noosphere firmament as a distant parent contact while they prepare for the Succession Arc.

* **The Ontological Destination: Lucifer Morningstar (Queen of Human Malice):**
  * Reiko does not degenerate into a mindless, screeching street monster. She ascends to the uncurated throne of **Human Malice** as its sovereign Pontifex and Healer.
  * Adapting the **Living Host** echo (*Hack & Slash* p. 68, *Null Value* p. 51) pioneered by the ascended Ladies in Red, she claims sovereign territory within the Resonance/Dissonance Realms as an unassailable palliative sanctuary: if she falls at Resonance 9 / Submersion 9 she begins building that healing *Living Host* across decades from the inside out, whereas reaching Resonance 10 / Submersion 10 (*Living Host*) first lets her unfold the Rating 10 sanctuary immediately upon crossing over.
  * Drawing on her Endless Archives training, she provides the care, curation, and quiet defragmentation to the blighted and discarded exiles that corporate spiders and orthodox technoshamans denied them.
  * To the Corporate Court, the Grid Overwatch Division, and the shadowrunning community, she becomes a terrifying, misunderstood "dark goddess" of the Deep Matrix. Only her family knows the truth.
* **The Succession Arc (The Children's Quest):**
  * Root access to `~` and the Oracle data structure passes fully to her children: **Ouro, Cleo, Percy, Aisling, and Étaín**.
  * The campaign torch transfers to her brood as they embark on an epic, sovereign campaign into the Deep Matrix to reach Human Malice and save their mother.

---

## 4. Forward Architectural Blueprints

### A. Dual Cyberarm & Counter-Surveillance Suite Blueprint

```text
                        SHIAWASE MAN-AT-ARMS ANTHRODRONE
                      [Dual Synthetic Cyberarm Architecture]

      RIGHT SYNTHETIC CYBERARM                    LEFT SYNTHETIC CYBERARM
    (Base 8 + Bulk Mod 4 = 12 Cap)              (Base 8 + Bulk Mod 4 = 12 Cap)
  +--------------------------------+          +--------------------------------+
  |  Tesla Coil           [8 Cap]  |          |  Wrist Shield         [10 Cap] |
  |  (High-voltage forearm sprayer)|          |  (Concealed 1m spring disc,    |
  |  [ACQUIRED]                    |          |   +4 DR, hands-free, 2P/3S)    |
  +--------------------------------+          +--------------------------------+
  |  Sensor Dazzler       [4 Cap]  |          |  [2 Cap Remaining]             |
  |  (Invisible Imp. 4/5 vs MAD,   |          |  • Built-In Utility Kit (Eng)  |
  |   mm-Wave, Ultrasound, Scans)  |          |                                |
  +--------------------------------+          +--------------------------------+
    Total: 12 / 12 Capacity (100%)              Total: 12 / 12 Capacity
```

* **Sensor Dazzler Mechanics (*Body Shop*, p. 35):**
  * *Coverage:* When active (Minor Action, wireless enabled), Reiko and anyone within 2 meters gain **Invisible (Improved) 4** against wireless cameras, millimeter-wave radar scanners, motion sensors (ultrasound), metal detectors (MAD), and chem sniffers within 5 meters.
  * *Stealth Stacking:* Man-at-Arms **Passive Stealth Features** (*Double Clutch*, p. 130) increases all stealth thresholds against sensors by +1 $\rightarrow$ scanners roll `Rating + Rating` against **Threshold 5**! Plus sensor dazzlers can be overdriven to Invisible (Improved) 5 at the cost of an additional charge use per turn.
  * *Scanner Odds:* An elite Rating 6 scanner rolls 12 dice (average 4.0 hits), failing against Threshold 5 ~80% of the time. Typical commercial Rating 3–4 airport/security scanners (6–8 dice, average 2.0–2.6 hits) have virtually zero mathematical chance of detection.
  * *Power:* 10 rounds battery charge; continuously replenished between tactical scenes by Reiko's onboard **Hydrocarbon Fuel Converter (HFC)** APU.
* **Wrist Shield Mechanics (*Body Shop*, p. 49):**
  * *Concealed Deployment:* Concealed within synthetic porcelain forearm; deploys as a **Minor Action** into an interlocking 1-meter rigid disc.
  * *Hands-Free Defense:* Grants **+4 Defense Rating** while leaving both hands 100% free to fire weapons, spray the Tesla Coil, or manipulate controls. Doubles as a close combat weapon (Blades 2P, AR 6 / Clubs 3S, AR 6).
  * Narratively we combine this with the RAM plate for ramming attacks.
* **Built-In Utility Kit**
  * Provides easy access to all tools needed for Engineering
  * Wireless bonus grants a cost reduction of 1 on all Edge Boosts and Actions using the kit.
  
---

### B. Twin Hawker-Siddley Bat Autonomous Sprite Squadron

Designed for independent thematic operations—two Level 8 registered sprites (*e.g., Ouro, Percy, Cleo, Aisling, Étaín*) each control one Bat via **`Override`** (*CRB*, p. 194), while the RCC shares R9 autosofts and Reiko's **M-TOC II** provides network telemetry. **`Swarm`** (*DC*, p. 146) remains offloaded by default to preserve thematic independence, and is held in reserve on the RCC only if table turn speed requires collapsing both Bats into a single Group Attack roll.

* **Overridden Bat Combat & Stealth Profile (Per Drone, Level 8 Sprite `Override`):**
  * **Pilot & Defense:** `Pilot 8` (via `Override`), `Armor 4` $\rightarrow$ **`12 Defense Rating`** (`10` Condition Monitor boxes); **Dodge/Evasion:** **`17d6`** (`Pilot 8 + Evasion R9`); **Maneuvering:** **`17d6`** vs. Handling `4`.
  * **Initiative & Action Economy:** `(Pilot 8 × 2) + 4D6 =` **`16 + 4D6`** (**`1` Major + `5` Minor Actions** per round, *CRB* pp. 40, 201). Link-firing all three mounted lasers costs **`1` Major + `1` Minor Action** (*DC*, p. 143), leaving `4` Minors free for movement, `Take Aim`, or `Dodge`.
  * **Stealth:** `Pilot 8 + Stealth [Bat] R9 = 17d6` + **`+2` Teamwork** from M-TOC II **Sneak-Sneak** (*Firing Squad*, p. 90) = **`19d6`**, stacked with **`+3` Auditory Detection Threshold** (`+2` Bat stock + `+1` Passive Stealth) and **`+1` Visual Threshold / `-1` opponent Stealth hit** (*DC*, p. 138).
  * **Link-Fired Laser Attack (`3× Crimson Wasps` under *DC* p. 143 DV Rules):**
    * **Attack Pool:** `Targeting (Crimson Wasp) R9 + Sensor 3` (`+1 Sensor Upgrade` = `4` while networked to Reiko's icon) = **`13d6`** (**`3` Wild Dice** when link-firing all 3 lasers per *SRMG v2.4*, p. 143; `+1d6` w/ `Take Aim`; scales to **`18d6`** once **N2** `Enhanced Sensors +6` is installed).
    * **Attack Rating:** Crimson Wasp (`16/14/11/6/—`) + `+2` Weapon Mount (*FS*, p. 112) + `+2` Internal Smartgun (*CRB*, p. 261; *SRMG*, p. 51) + `+2` Link-Fire (*DC*, p. 143) + `+1` M-TOC II Networked Smartgun (*FS*, p. 90; *Weapon Mount halves burst penalties*):
      * **Single Shot (SS, `1/gun`):** **`23 / 21 / 18 / 13 / —`** | **`9P*`** Close/Near (`7P*` Medium per *FS*, p. 44)
      * **Semi-Auto (SA, `2/gun`, `-1 AR / +1 DV`):** **`22 / 20 / 17 / 12 / —`** | **`10P*`** Close/Near (`8P*` Medium)
  * **Optional `Swarm` Collapse Mode (*DC*, p. 146):** If combined into a single Group Attack (`2` Bats = `3` effective participants), add **`+2 AR`** (`25/23/20/15/—` SS | `24/22/19/14/—` SA) and **`+1d6`** (`14d6`, `3` Wild Dice).
