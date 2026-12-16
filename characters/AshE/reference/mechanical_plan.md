# Character Advancement & Mechanical Plan: AshE (Étaín & Aisling)

This document directs the exact sequence of Karma and Nuyen expenditures, downtime activity allocations, and architectural upgrades for **AshE** (**Takahashi Étaín & Aisling**).

* **Active State & Historical Records:** Baseline chargen, equipment, and ledger balances are maintained in the Markdown Trio ([core/character_build.qmd](../core/character_build.qmd), [core/character_purchases.qmd](../core/character_purchases.qmd), [core/character_log.qmd](../core/character_log.qmd)) and compiled into [AshE_master.yaml](../AshE_master.yaml). Audited rules interplays are codified in [rules/rules_and_downtime.qmd](../rules/rules_and_downtime.qmd).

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

*Each Submersion consumes **1 Major Action** (Mainline SRMs only) and uses the **River People MUG Decay Protocol** (2 missions per month: Loyalty `8 -> 7 -> 6 -> 5 -> 4`). Remember: Submersion Grade cannot exceed natural **Resonance**. Grades 1–4 are completed; see `core/character_log.qmd`.*

| Grade | Target Echo | Source / Prereq | Cost | Cadence / Gate | Tactical Role |
| :---: | :--- | :--- | :---: | :--- | :--- |
| **5** | **Living Network** | *CRB* p. 195 | **8K*** | **SRM #3** *(M2, L7)* | PAN master for twin Man-at-Arms; pairs with Sourceror's 2 sustaining slots (`4/2=2` already active) to sustain hyperthreaded *Enlighten Automaton + Enhance Autosofts* on each twin in combat (swapping to *Attack/Sleaze Attribution* + *Diffusion [FW + SLZ]* when hacking). |
| **6** | **Transcendent Network** | *H&S* p. 69 *(Prereq: Living Network)* | **9K*** | **SRM #4** *(M2, L7)* | Shared Edge pool (`= Grade`) + bonus Minor Action on *Send Message* (*SRMG* M-TOC rules). *(End M2: L7 $\rightarrow$ L6.)* |
| **7** | **Software Emulator** | *H&S* p. 69 *(Prereq: Living Network)* | **11K*** | **SRM #5** *(M3, L6)* | **Requires `RES 6 -> 7` (`35K`) first.** Optional passive/rigger slots (`Personal Assistant`, `Directional Shield`, `Smartsoft`, `Swarm`—no need for a hacking program library; swap behind `Sprite Link` if unneeded). |
| **8** | **Sprite Link** | *H&S* p. 69 | **12K*** | **SRM #6** *(M3, L6)* | **Requires `RES 7 -> 8` (`40K`) first.** `+1` bonus Minor Action when commanding sprite Teamwork; fading transfer. *(End M3: L6 $\rightarrow$ L5.)* |
| **9** | **Syntax Error** | *H&S* p. 69 | **14K*** | **SRM #7** *(M4, L5)* | **Requires `RES 8 -> 9` (`45K`) first.** Anytime defense (`+Grade` dice) & unravels sustained CFs/sprite powers. |

10: Hybrid Sprites

---

### Tracker 2: Karma Queue (No Major Action Required)

*Funded by SRM/CMP mission Karma + monthly `Work for the People` (`+1K/mo` via Hooder R3), running in parallel without blocking Submersions. **Priority Order:** (1) Reserve Karma to keep Tracker 1 Submersions on-schedule; (2) finish **Aisling** (`Level 3 -> 6` + skills/powers); (3) grab **Utility & Combat Complex Forms**; (4) raise **`Resonance 6 -> 7`** (`35K`) to maintain Submersion velocity.*

| Priority | Target Upgrade | Cost | Time / Action | Purpose |
| :---: | :--- | :---: | :--- | :--- |
| **K2** | **Aisling Incremental Progression (`Level 3 -> 6` + Full Skills & Powers)** | **16K** *(L3 Music Ally Sprite w/ `Override` + `Overclocking` — Active, `3/3` powers)* $\rightarrow$ **38K** *(full L6)* | Extended Downtime *(in-session, `Level` hrs, Thresh `Level`; H&S p. 78)* | **Active at Level 3 (`ASDF 3/3/7/3`, `Override`, `Overclocking`):** Pour remaining Karma into **`L3 -> L6` (`4K/lvl = 12K`)**, **`Influence` (`4K`)**, **`Cracking` (`2K`)**, **`Engineering` (`2K`)**, and Level 4–6 power slots **`Phantom` (`2K`)**, **`Diagnostics` (`2K`)**, **`Fractal Dream` (`2K`)**. *(Use Reiko's softs as reference before leveling past L3/L5.)* |
| **K3** | **Utility & Combat Complex Forms (Ordered Priority):**<br>1. `Diffusion [Firewall]`<br>2. `Enhance Autosofts`<br>3. `Cleaner`<br>4. `Resonance Wires`<br>5. `Technoregeneration`<br>6. `Puppeteer`<br>7. `Editor`<br>8. `Diffusion [Sleaze]` | **5K each** | Minor Actions *(Study)* | **`Diffusion [FW]`** (`Fade 2` w/ *Sourceror*) shreds Prime/R5+ host Firewalls; **`Enhance Autosofts`** pairs w/ *Enlighten Automaton* via *Living Network*; **`Cleaner`** scrubs OS; **`Resonance Wires`** bypasses outer nested hosts; **`Technoregeneration`** repairs twin hulls; **`Puppeteer` / `Editor` / `Diffusion [SLZ]`** round out infiltration. *(Bottoms MUG decay before `RES 7`, costing ~1K/submersion after capturing L8/L7 on Grades 3–6.)* |
| **K4** | **Natural Resonance `6 -> 7`** | **35K** | Between runs *(CMP bank)* | **Maintains Submersion Velocity:** Unlocks **Submersion 7 (`Software Emulator`)** right after Submersion 6 (`Transcendent Network`), while adding `+1` to all Electronics (`Natural Hacker`), Cracking, Tasking, Matrix Defense, `Override` Pilot, and ASDF. |
| **K5** | **Specs: `Electronics (Software, Complex Forms)` & `Cracking (Hacking)`** | **5K/spec** | Between runs | **`Software` Spec (`5K`)** raises effective `Software` to **`8`** (uncapping **Aisling Level 8**); **`Complex Forms`** & **`Hacking`** add `2.5K/die` pools. |
| **K6** | **Natural Resonance Scaling (`7 -> 8 -> 9 -> 10`)** | **40K / 45K / 50K** | Between runs *(CMP bank)* | **Beats raising skills all the way to RES 10:** `RES +1` boosts every Matrix/Tasking/Pilot pool and unlocks Submersions `8–10` (`Sprite Link`, `Syntax Error`). |
| **K7** | **Aisling Level 7–10 Scaling (`Software` Spec/Expertise $\rightarrow$ `Electronics 7`) *** | `5K` *(Exp `9`)* / `35K` *(`Elec 7`)* + `5K` CF | Post-`Sprite Link` / As needed | **`Software` Spec (`8`)** covers **Aisling Level 8**; **`Software` Expertise (`5K`, effective `9`)** unlocks **Level 9**; **`Electronics 6 -> 7` (`35K`) + `Expertise` (`10`)** unlocks **Level 10**. |
| **—** | ***Deferred / Opportunity-Cost Watchlist:* `Paragon: Delphi (The Oracle)`** | **20K** *(10K × 2)* | Evaluation only | *H&S* p. 130: `-1` Edge Boost cost when threading CFs (`3`-Edge $\rightarrow$ `2` Edge, `4`-Edge $\rightarrow$ `3` Edge), `-2` Matrix Init. Weigh `20K` + `-2` Matrix Init against `4×` CFs or `RES` scaling. |

Deferred: Dissonant Technomancer: Control/Apophenian

---

### Tracker 3: Nuyen & DIY Hardware Queue (Minor Actions)

*Every hull mod doubles across the twin Man-at-Arms (`10 Chassis / 10 Powertrain / 10 Electronics` base slots + `3` Standard Hardpoints each; zero `2:1` slot-shifting required). Drone modifications use **50% DIY workshop pricing** (*Double Clutch*, p. 120), install incrementally by paying rating differences, and fit up to 3 drones per Minor Action. **Why `Body` crushes `Standard Armor`:** drones share **one Condition Monitor** (no Stun overflow buffer), soak with `Body`, ignore non-electrical Stun `<= Body` (*CRB* p. 197), and lose `10` Top Speed per `+1` `Standard Armor` (*DC* pp. 132–133).*

| Priority | Hardware / Software Target | Cost (DIY / Retail) | Slots & Tactical Role |
| :---: | :--- | :---: | :--- |
| **N1** | **`Enhanced Sensors` (`2` stock $\rightarrow$ `R3` active $\rightarrow$ `R6` $\rightarrow$ `R9`)** + Sensor Array *(Camera, Mic, Ultrasound, Low-light, Flare Comp, Audio Damper, Olfactory)* | **2,500¥ DIY / rating / hull** *(7.5k¥ to R6; 15k¥/hull for remaining `6` levels to R9)* | `1` E-slot/level (`7` total levels / `7` E-slots from stock `2` to `R9`, leaving `6` levels from current `R3`; fits cleanly in `10/10` Electronics alongside `PS [1] + Chameleon 4 [2]`). Top nuyen priority whenever cash allows (pairs with Santa's `10k¥` parts gift). Drives **`Override` Targeting (`14d6 -> 17d6 -> 20d6`)** + **`Enlighten Automaton` (`Sensor × 2`)** and Device Rating. |
| **N2** | **`Increased Structural Integrity` (`R1 -> R2/R5`, `Body 10 -> 12/15`)** *(incremental steps)* | **2,500¥ DIY / rating / hull** *(5k¥ to R2; 12.5k¥/hull max R5)* | `1` Chassis slot/rating (`5/10` max). **`R2` (`Body 12`)** hits Silverstar parity (`14` CM boxes) for `5k¥` DIY/hull; **`R5` (`Body 15`)** pushes `16` CM boxes and `DV 15` Stun immunity. Prioritized ahead of `Realistic Features` for direct table survivability. |
| **N3** | **Small-Leftover Street Kit & Deferred Autosofts** *(filler when low on nuyen with spare dronework downtime)*:<br>• `2× Laser Jacks` (`1` per drone), `Smartsoft` (`250¥`), `Biotech (R9)` (`4,500¥` via Reiko); lower-priority `Outdoors (Tracking)` & `Outdoors (Navigation)` (`R9`, `4,500¥` each — cheap pocket skills) *(skip Sat Links—future **Sky Commander** covers sat link & retrans unit; skip extra Stun Grenades)*. | **~250¥ – 4,500¥ per pick** | Low-cost filler when nuyen is tight between major upgrades. |
| **N4** | **`Realistic Features` (`R1 -> R4`)** | **5,000¥ DIY / rating / hull** *(15k¥ DIY/hull remaining)* | `1` Chassis slot/rating (`4/10` slots at R4). Social/RP disguise upgrade behind mechanical impact (`N1–N2`). |
| **N5** | **`Secondary Propulsion: Rotor`** *(Interim Flight Step; `N5+` = minimal table impact)* | **25,000¥ DIY / hull** *(Body 10 × 5,000¥ × 50%)* | `4` Powertrain slots (*DC* p. 136, `Avail 6(L)`, `Hand 5, Accel 10, Speed 20/120`). Interim aerial step before `Vector Thrust`. |
| **N6** | **`Federated-Boeing Sky Commander`** *(standard `Retrans Unit` + `Satellite Link` per SRMG)* | **12,500¥** | *DC* p. 106 / *SRMG* (`Avail 4`, `Pilot 4`, `Sensor 5`, `ECM 6`, `+2` stealth detection thresh; `Retrans Unit` & `Satellite Link` standard). Most important auxiliary drone for the twins. |
| **N7** | **`Oracle (Rating 4)` Data Structure** *(No Software Library)* | **20,000¥** *(+4K bond)* | Matrix Perception/Search focus (`~` swap w/ GM/Reiko approval). No hacking software library needed. |
| **N8** | **`Small Drone Rack`** & **Perimeter `MCT Gnats`** | **1,000¥ DIY / hull** *(Rack)* + **`Gnats`** | Uses `1` Std Hardpoint (`2/3` remaining alongside `Ram Plate`); `MCT Gnats` for low-priority perimeter surveillance. |
| **N9** | **`Vector Thrust`** *(Late Flight Capstone)* & **`Top Speed 3` / `Accel 2`** | **`Vector Thrust`: 45,000¥ DIY/hull**;<br>**`Top 3`: 12k¥ / `Accel 2`: 15k¥ DIY/hull** | `Vector Thrust` (`5/10` Powertrain slots, swaps Rotor/Wheeled) unlocks `50/300` flight, leaving `5` open Powertrain slots for `Top Speed 3` + `Accel 2`. |
| **N10** *(N9+)* | **Deferred Watchlist:**<br>• **`2× Small Mounts + 2× Small Pop-Outs + 2× Crimson Wasps`**<br>• **`1× Synthetic Limb (Used)` + `Sensor Dazzler`** | **6,000¥ DIY/hull** *(Wasps/Pop/Mounts)*<br>**¥15,000** *(1 Dazzler arm)* | **Low priority / may cut:** Dart guns are performing well without Wasps; `Synthetic Limb + Dazzler` may be dropped entirely in favor of *Puppeteer* / *Editor* someday. |

### Gift from Santa (`< 10,000¥`)

* **10,000¥ in DIY Parts** (directed toward **`Enhanced Sensors`** upgrades).
