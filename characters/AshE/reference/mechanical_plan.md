# Character Advancement & Mechanical Plan: AshE (Étaín & Aisling)

This document directs the exact sequence of Karma and Nuyen expenditures, downtime activity allocations, and architectural upgrades for **AshE** (**Takahashi Étaín & Aisling**).

* **Active State & Historical Records:** Baseline chargen, equipment, and ledger balances are maintained in the Markdown Trio ([core/character_build.qmd](../core/character_build.qmd), [core/character_purchases.qmd](../core/character_purchases.qmd), [core/character_log.qmd](../core/character_log.qmd)) and compiled into [AshE_master.yaml](../AshE_master.yaml). Audited rules interplays are codified in [rules/rules_and_downtime.qmd](../rules/rules_and_downtime.qmd).
* **Current Active Baseline (Post-PM 2081-02):** **Resonance 6 / Submersion Grade 3** (*Echoes: Resonance Power — Override, Overclocking, New Sprite Type*), **Spark `6.00`** (zero codemods), **Sourceror Stream** + **Online Fame (R6)**, **Natural Hacker**, **Gear Acquisition Syndrome (R3 — Drones)** + **Honorbound** *(0K narrative oath)*, **Resonance Focus (R4)**, **Keytar Agent Rig** (*Rating 6 Cyberkit + Agent R6 Aisling + `Influence R6` Activesoft + 5 Agent Programs*), **5 Complex Forms** (*Attack Attribution*, *Sleaze Attribution*, *Hyperthreading*, *Resonance Spike*, *Enhance Autosofts*), **Twin `Shiawase Bi-Drone Man-at-Arms`** (`Body 10 / Armor 8`, `DR 18`, **`2× Secondary Propulsion: Wheeled`** [`Accel 10, Speed 15/120`], **`2× Realistic Features R1`**, `2×` factory-mounted Smartlinked `Parashield DART Pistols` + `Targeting [Parashield DART Pistol] (R9)`, `20×` Street-Cooked Narcoject, `2×` Street-Cooked Blight), **`10` Karma** banked (toward *Fast Friend* `16K`), **`¥200` liquid**, **`1` Heat**, **`3` Seattle Rep**.

---

## 1. Downtime Action Economy & Allocation Protocol

Under *SRM Guide v2.4* (pp. 17–20), downtime actions between missions are strictly budgeted:

* **Mainline SRM Missions:** Grant **1 Major + 1 Minor** Action (or **3 Minor Actions** if taking no Major).
* **Convention Mission Packs (CMPs):** Grant **2 Minor Actions only** (no Major Action; Submersion cannot be performed post-CMP).
* **Monthly Obligations (Every 2nd SRM):**
  * **Low Lifestyle:** `¥2,000/mo`.
  * **Working for the People (Minor Action):** Donates `¥2,000` per run for **+1 Karma** (`¥4,000` across a 2-mission month), which automatically covers AshE's `¥3,000/mo` **Hooder (Rating 3)** obligation with **zero additional nuyen** owed.

---

## 2. Post-Chargen Progression: Three-Tracker Upgrade Protocol

Because post-chargen advancement is gated by **three independent finite resources**—**Major Downtime Actions** (Mainline SRMs only), **Karma** (SRMs + CMPs + *Work for the People*), and **Nuyen** (DIY 50% hardware & software)—progression is tracked in three parallel queues. Whenever an upgrade opportunity opens, execute in strict priority order: **1) Submersions** $\rightarrow$ **2) Karma Queue** $\rightarrow$ **3) Nuyen / Hardware Queue**.

---

### Tracker 1: Major Downtime Action Queue (Submersion Echoes)

*Each Submersion consumes **1 Major Action** (Mainline SRMs only) and uses the **River People MUG Decay Protocol** (2 missions per month: Loyalty `8 -> 7 -> 6 -> 5 -> 4`). Remember: Submersion Grade cannot exceed natural **Resonance**.*

| Grade | Target Echo | Source / Prereq | Cost | Cadence / Gate | Tactical Role |
| :---: | :--- | :--- | :---: | :--- | :--- |
| **1–3** | *Resonance Power: Override*, *Overclocking*, **New Sprite Type** | *H&S* p. 68 / 64 / *CRB* pp. 194–195 | `3K + 4K + 5K` | **Active (Chargen + SRM #1)** | **Online:** `Override` (`20d6` Pilot, `Targeting + Sensor`), **5D6** Hot-Sim VR Initiative, and **New Sprite Type** (Modular & Music sprites unlocked). |
| **4** | **Sprite Conduit** | *H&S* p. 72 | **6K*** | **SRM #2** *(M1, L8)* | Unlocks Ally sprite bonding for **Aisling** + `+Grade` Compiling/Registering Fade. *(End M1: L8 $\rightarrow$ L7.)* |
| **5** | **Living Network** | *CRB* p. 195 | **8K*** | **SRM #3** *(M2, L7)* | PAN master for twin Man-at-Arms; unlocks **2nd Sourceror slot** (`5/2=2`), sustaining hyperthreaded *Enlighten Automaton + Enhance Autosofts* on each twin in combat (swapping to *Attack/Sleaze Attribution* + *Diffusion [FW]* out of combat). |
| **6** | **Transcendent Network** | *H&S* p. 69 *(Prereq: Living Network)* | **9K*** | **SRM #4** *(M2, L7)* | Shared Edge pool (`= Grade`) + bonus Minor Action on *Send Message* (*SRMG* M-TOC rules). *(End M2: L7 $\rightarrow$ L6.)* |
| **7** | **Software Emulator** | *H&S* p. 69 *(Prereq: Living Network)* | **11K*** | **SRM #5** *(M3, L6)* | **Requires `RES 6 -> 7` (`35K`) first.** Optional passive/rigger slots (`Personal Assistant`, `Directional Shield`, `Smartsoft`, `Swarm`—no need for a hacking program library; swap behind `Sprite Link` if unneeded). |
| **8** | **Sprite Link** | *H&S* p. 69 | **12K*** | **SRM #6** *(M3, L6)* | **Requires `RES 7 -> 8` (`40K`) first.** `+1` bonus Minor Action when commanding sprite Teamwork; fading transfer. *(End M3: L6 $\rightarrow$ L5.)* |
| **9** | **Syntax Error** | *H&S* p. 69 | **14K*** | **SRM #7** *(M4, L5)* | **Requires `RES 8 -> 9` (`45K`) first.** Anytime defense (`+Grade` dice) & unravels sustained CFs/sprite powers. |

10: Hybrid Sprites

---

### Tracker 2: Karma Queue (No Major Action Required)

*Funded by the **`2` starting Karma banked at chargen** + SRM/CMP mission Karma + monthly `Work for the People` (`+1K/mo` via Hooder R3), running in parallel without blocking Submersions. **Priority Order:** (1) Reserve Karma to keep Tracker 1 Submersions on-schedule at Loyalty 8/7; (2) buy **`Fast Friend` (`16K`)** immediately with early mission Karma (seeded by the `2K` carryover) so `#NotAGunAdept` *Online Fame* networks turn directly into Loyalty 2+ contacts; (3) pour all remaining Karma into **Aisling** incrementally; (4) raise **`Resonance 6 -> 7`** (`35K`) to maintain Submersion velocity.*

| Priority | Target Upgrade | Cost | Time / Action | Purpose |
| :---: | :--- | :---: | :--- | :--- |
| **K1** | **Quality: `Fast Friend`** *(Non-Retroactive — Immediate First Buy)* | **16K** *(8K × 2, *SO*, p. 162)* | Immediately post-Session 1–2 *(seeded by `2K` carryover)* | **Highest-ROI social/network buy:** Bought first in play so every new contact met through *Online Fame (R6)* starts at **Loyalty 2** (`+2 FP` / `+2K` saved per contact; yields **`+102–108K` net ROI** across a Reiko-length career) and further boosts information-gathering follow-ups. |
| **K2** | **Aisling Incremental Progression (`Level 3 -> 6` + Full Skills & Powers)** | **16K** *(L3 birth w/ `Override` + `Overclocking`)* $\rightarrow$ **44K** *(full L6)* | Extended Downtime *(1h/lvl, Thresh 12; H&S pp. 77–78)* | **Top priority once `Sprite Conduit` (`SRM #2`) lands:** Bond **Aisling** at `Level 3+` (`Override` + `Overclocking` in her own `Man-at-Arms`), then pour every non-Submersion Karma into **`Phantom`**, **`Cracking`**, **`Diagnostics`**, **`Engineering`** (`2K` each), **`Con`**, **`Influence`**, and **`Level -> 6`** (`4K/level`) until she hits **RES 7, Pilot 6, 5/5 Powers, and Social OBS (`12d6 / 13d6`)**. |
| **K3** | **Natural Resonance `6 -> 7`** | **35K** | Between runs *(CMP bank)* | **Maintains Submersion Velocity:** Unlocks **Submersion 7 (`Software Emulator`)** right after Submersion 6 (`Transcendent Network`), while adding `+1` to all Electronics (`Natural Hacker`), Cracking, Tasking, Matrix Defense, `Override` Pilot, and ASDF. |
| **K4** | **Utility & Combat Complex Forms (`Resonance Wires`, `Diffusion [Firewall]`, `Enlighten Automaton`, `Technoregeneration`, `Cleaner`)** | **5K each** | Minor Actions *(Study)* | **`Diffusion (Firewall)`** (`Fade 2` w/ *Sourceror*) shreds Prime/Rating 5+ host Firewalls; **`Resonance Wires`** (`Fade 0`) bypasses outer nested hosts via direct connection; **`Enlighten Automaton`** pairs with Day-1 **`Enhance Autosofts`** via *Hyperthreading* (`Living Network`); **`Technoregeneration`** repairs twin chassis; **`Cleaner`** scrubs OS. |
| **K5** | **Specs: `Electronics (Software, Complex Forms)` & `Cracking (Hacking)`** *(+ Optional `Honorbound` $\rightarrow$ `Candle in the Dark`)* | **5K/spec** | Between runs | **`Software` Spec (`5K`)** raises effective `Software` to **`8`** (uncapping **Aisling Level 8**); **`Complex Forms`** & **`Hacking`** add `2.5K/die` pools. *(Note: Taking `Candle in the Dark` mechanically later requires buying the *Honorbound* trait back into an active slot or GM approval.)* |
| **K6** | **Natural Resonance Scaling (`7 -> 8 -> 9 -> 10`)** | **40K / 45K / 50K** | Between runs *(CMP bank)* | **Beats raising skills all the way to RES 10:** `RES +1` boosts every Matrix/Tasking/Pilot pool and unlocks Submersions `8–10` (`Sprite Link`, `Syntax Error`). |
| **K7** | **Aisling Level 7–10 Scaling (`Software` Spec/Expertise $\rightarrow$ `Electronics 7`) *** | `5K` *(Exp `9`)* / `35K` *(`Elec 7`)* + `5K` CF | Post-`Sprite Link` / As needed | **`Software` Spec (`8`)** covers **Aisling Level 8**; **`Software` Expertise (`5K`, effective `9`)** unlocks **Level 9**; **`Electronics 6 -> 7` (`35K`) + `Expertise` (`10`)** unlocks **Level 10**. |
| **—** | ***Deferred / Opportunity-Cost Watchlist:* `Paragon: Delphi (The Oracle)`** | **20K** *(10K × 2)* | Evaluation only | *H&S* p. 130: `-1` Edge Boost cost when threading CFs (`3`-Edge $\rightarrow$ `2` Edge, `4`-Edge $\rightarrow$ `3` Edge), `-2` Matrix Init. Weigh `20K` + `-2` Matrix Init against `4×` CFs or `RES` scaling. |

Deferred: Dissonant Technomancer: Control/Apophenian

---

### Tracker 3: Nuyen & DIY Hardware Queue (Minor Actions)

*Every hull mod doubles across the twin Man-at-Arms (`10 Chassis / 10 Powertrain / 10 Electronics` base slots + `3` Standard Hardpoints each; zero `2:1` slot-shifting required). Drone modifications use **50% DIY workshop pricing** (*Double Clutch*, p. 120), install incrementally by paying rating differences, and fit up to 3 drones per Minor Action. **Why `Body` crushes `Standard Armor`:** drones share **one Condition Monitor** (no Stun overflow buffer), soak with `Body`, ignore non-electrical Stun `<= Body` (*CRB* p. 197), and lose `10` Top Speed per `+1` `Standard Armor` (*DC* pp. 132–133).*

| Priority | Hardware / Software Target | Cost (DIY / Retail) | Slots & Tactical Role |
| :---: | :--- | :---: | :--- |
| **N1** | **Ramming, Stealth & Deferred Autosofts:**<br>• **2× `Passive Stealth Features`** (`500¥ DIY/hull`)<br>• **2× `Ram Plates`** (`1,250¥ DIY/hull`, `Avail 3L`)<br>• **Street Kit & Deferred Autosofts:** `Stun Grenades ×6–10` (`100¥` each), `4× Laser Jacks`, `2× Sat Links`, `Engineering [Industrial Mechanic] (R9)`, `Biotech (R9)` & `Soft Con / Performance (R9)` (`4,500¥` each via Reiko); salvage firearms from first grunts *(skip Armor Jackets—`Man-at-Arms` already has `Armor 8`)*. | **3,500¥ DIY** *(PS + Ram Plates)* + **~1,500¥ kit** + **13,500¥ autosofts** | *(Completed `2× Secondary Propulsion: Wheeled` post-PM 2081-02.)* `Passive Stealth` (`1` Elec slot) adds `+1` detection threshold; **`Ram Plate`** (`1/3` Std Hardpoints, *DC* p. 144) adds `+Body` (`+10`) to Ramming AR and halves return collision DV. |
| **N2** | **`Realistic Features` (R1 $\rightarrow$ R4)** | **5,000¥ DIY / rating / hull** *(15k¥ DIY/hull remaining)* | `1` Chassis slot/rating (`4/10` slots at R4). *(Completed `R0 -> R1` post-PM 2081-02.)* Upgrading to `RF 4` maximizes social disguise. |
| **N3** | **`Chameleon Coating 4`** (Both Hulls) | **9,000¥ DIY / hull** *(18,000¥ both)* | `2` E-slots (*DC* p. 138, `Avail 8(I)`). **Scene-access priority #2:** Optical **Invisible (Imp.) 4** while stationary / Speed Int 1, letting the twins join every stealth and B&E scene. |
| **N4** | **`Enhanced Sensors` (R2 $\rightarrow$ R6 $\rightarrow$ R9)** + Sensor Array *(Camera, Mic, Ultrasound, Low-light, Flare Comp, Audio Damper, Olfactory)* | **2,500¥ DIY / rating / hull** *(10k¥ to R6; 17.5k¥/hull to R9)* | `1` E-slot/rating (`7` slots at R9; fits cleanly in `10/10` Electronics alongside `PS [1] + Chameleon 4 [2]` with zero shifting!). Drives **`Override` Targeting (`13d6 -> 17d6 -> 20d6`)** + **`Enlighten Automaton` (`Sensor × 2`)**, Device Rating, and Stun-synergy Array slots. |
| **N5** | **`Increased Structural Integrity` (R1 $\rightarrow$ R2/R5, `Body 10 -> 12/15`)** *(incremental steps)* | **2,500¥ DIY / rating / hull** *(5k¥ to R2; 12.5k¥/hull max R5)* | `1` Chassis slot/rating (`5/10` max; fits w/ `RF 4` + `2× Small Pop-Outs` [`1` slot] for `10/10` Chassis!). **`R2` (`Body 12`)** hits Silverstar parity (`14` CM boxes) for `5k¥` DIY/hull; **`R5` (`Body 15`)** pushes `16` CM boxes and `DV 15` Stun immunity. |
| **N6** | **`Oracle (Rating 4)` Data Structure** *(No Software Library)* | **20,000¥** *(+4K bond)* | Matrix Perception/Search focus (`~` swap w/ GM/Reiko approval). No hacking software library needed. |
| **N7** | **Remaining Hardpoints (`Small Drone Rack` + Twin Split `Crimson Wasps`)** & Optional Cybernetics:<br>• **1× `Small Drone Rack`** + **`2× Small Mounts + 2× Small Pop-Outs + 2× Crimson Wasps`**<br>• **1× `Synthetic Limb (Used)` + `Sensor Dazzler`** *(single twin covers both within 2m!)* | **7,000¥ DIY/hull** *(Rack 1k + Wasps/Pop/Mounts 6k)*<br>**¥15,000** *(1 Dazzler arm)* | Uses remaining `2/3` Std Hardpoints (`1` Rack, `1` split $\rightarrow$ `2× Small`, alongside `Ram Plate` on Hardpoint #1!) + `1` Cha slot (`Small Pop-Out ×2`). *Sensor Dazzler* grants **Invisible (Imp.) 4** vs scanners within `2m` (*BS* p. 35). |
| **N8** | **`Vector Thrust`** *(Late Flight Capstone)* & **`Top Speed 3` / `Accel 2`** | **`Vector Thrust`: 45,000¥ DIY/hull**;<br>**`Top 3`: 12k¥ / `Accel 2`: 15k¥ DIY/hull** | **Very bottom:** `Vector Thrust` (`5/10` Powertrain slots, swaps Wheeled) unlocks aerial flight (`50/300`), leaving `5` open Powertrain slots for `Top Speed 3` + `Accel 2`. |
