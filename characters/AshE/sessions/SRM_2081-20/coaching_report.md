# Post-Session Coaching Report & VTT Roll Audit: SRM 2081-20

* **Mission:** SRM 2081-20: Fairweather Light
* **Date:** 2026-12-09
* **Character:** AshE (Étaín & Aisling Takahashi)
* **GM:** Jeffrey B. (`JaGator`, `Veteran` Difficulty)
* **Sources:** [transcript.md](./transcript.md) | [roll20_chat_log.md](./roll20_chat_log.md) | [rules_and_downtime.qmd](../../rules/rules_and_downtime.qmd) | [mechanical_plan.md](../../reference/mechanical_plan.md)

---

## Overall Performance Rating: **8.7 / 10** *(Strong Matrix Recon & Composed Extraction)*

AshE navigated a classic Fairlight Excalibur data-steal that pivoted unexpectedly into a deep Resonance node (`Scenes 6–7`). Matrix legwork, *Online Fame* social discipline, and twin drone coordination kept the team ahead of campus security and HTR, while the session also surfaced—and resolved—a subtle Roll20 `wild_die` sheet bug.

* **Tactical & Creative Play:** **9.0 / 10**
* **Roleplay & Table Teamwork:** **9.0 / 10**
* **Mechanical & VTT Hygiene:** **8.0 / 10** *(deduction for the 7:17–7:57 PM silent `wild_die = 1` NPC-toggle incident, diagnosed and cleared mid-session)*

---

## 1. Mechanical & VTT Roll Audit

| Roll / Action (`roll20_chat_log.md`) | Rolled Pool | Expected Pool (`rules_and_downtime.qmd`) | Status / Notes |
| :--- | :---: | :---: | :--- |
| **Matrix Search (w/ PA R6)** (`6:44PM`, entry 107) | `19d6` | `19d6` (`Elec 6 + RES 6 + Focus 4 + PA 3`) | **Exact Match** (`7` hits) |
| **Compiling Modular Sprite L6** (`6:55PM`, entry 139) | `7d6` (`1w`) | `15d6` (no Wild Die) | **Anomalous:** `wild_die = 1` + modifier/split; bought hits (`3 vs 2`) used for Aisling's final pre-Ally-Sprite run. |
| **Memory** (`7:17PM`, entry ~185) | `9d6` (`1w`) | `9d6` (`LOG 4 + INT 5`) | **VTT Bug:** `wild_die = 1` from hidden NPC toggle (`value="1"`) injected a silent Wild Die. |
| **Matrix Firewall + 13 [Custom]** (`7:38PM`) | `22d6` (`1w`) | `22d6` | **VTT Bug:** `wild_die = 1` active. |
| **Electronics-Computer (`Matrix Perception`)** (`7:40PM`, `7:51PM`) | `16d6` | `16d6` (`Elec 6 + RES 6 + Focus 4`) | **Exact Match** (custom Ability macro omits `{{wilddie=...}}`). |
| **Con + Charisma +2** (`7:51PM`) | `19d6` (`1w`) | `19d6` (`Con/Perf 9 + CHA 4 + Online Fame 6`) | **VTT Bug:** `wild_die = 1` active. |
| **Matrix Metahuman In The Middle** (`7:53PM`) | `11d6` (`1w`) | `11d6` (`Crack 5 + RES 6`) | **Diagnostic Proof:** Tooltip showed `Rolling 1+0 = 1+0` (`wild_die=1`, `matrix_overclock=0`). |
| **Composure** (`7:59PM`) | `9d6` | `9d6` (`WIL 5 + LOG/CHA`) | **Resolved:** `wild_die` reset to `0`; no Wild Die rolled. |
| **Étaín / Aisling Unarmed** (`11:56PM`, entries 669, 671) | `13d6` / `12d6` | `13d6` / `12d6` | **Exact Match** (`6` / `4` hits). |
| **Étaín / Aisling Clearsight** (`12:09AM`, entries 705, 706) | `8d6` (`-4` mod) | `12d6` (`Clearsight 9 + Sensor 3`) | **Exact Match** (with `-4` environmental/sensor modifier). |

* **VTT Remediation:** `wild_die` was confirmed `0` at `8:08 PM` (`wild_die=0 | matrix_overclock=0`) with zero duplicate attributes. Next-session **Aisling** transitions from a bought-hit Level 6 Modular Sprite to a **Level 1 Music Ally Sprite** (`ASDF 1/1/5/1`, `Override`, `Overclocking`).

---

## 2. Roleplay & Teamwork Highlights

* **Twin Banter & Obso-1337 Cafe (`6:39PM–6:46PM`, entries 100–112):** Opening in-character with Aisling's *"Down with whatever!"* and Étaín's *"No we're not! We nearly cried at the last host!"* immediately anchored the twins' dynamic, followed by their bickering over *Obso-1337 Cafe* bandwidth.
* **Proactive Heat Accounting (`6:48PM`, entries 115–117):** Étaín immediately flagged `-1,000¥` for *Online Fame* Heat exposure before the run even escalated, keeping table expectations transparent.
* **Resonance Node & Clean Extraction (`9:54PM–9:57PM`, entries 414–423):** When the GM whispered an escape vector during the Resonance well crisis (*"you do see where to run out if you want to leave the team here"*), Étaín held the line (*"Etain holds on for now"*) and stayed with the crew through the rogue-spirit climax.
* **Team Heat Pool (`12:11AM–12:19AM`, entries 709–711):** Coordinated seamlessly with Mithral (`-1,000¥`), Phoenix (`-1,000¥`), and Aisling (`-1,000¥`) to neutralize HTR/extra-scene Heat.

---

## 3. Table Tension & Friction Audit

* **Silent `wild_die = 1` Confusion (`7:17PM–7:57PM`):** Native sheet buttons rolled a silent Wild Die while the PC header toggle appeared unchecked (because the NPC header toggle uses `value="1"` while the PC toggle uses `value="?{# Wild Dice?|0}"`). Resolved by `7:59 PM`.
* **Paydata Bonus Miscommunication (`05:44:40–05:45:46` in `transcript.md`):** Brief end-of-run confusion over whether leaving extra paydata behind earned or forfeited a bonus—clarified cleanly with the GM (`10,000¥` total payout).

---

## 4. Concrete Roleplay & Table-Dynamics Growth Opportunities

1. **Use Custom Ability Macros for All Routine Tests:** Étaín's custom Ability macros (`Electronics-Computer`, `Matrix-Search`, etc.) were immune to the `wild_die` sheet toggle bug—preferring them over native sheet buttons keeps pools predictable.
2. **Aisling's Ally Sprite Debut:** With `Sprite Conduit` (Grade 4) and Aisling's permanent **Level 1 Music Ally Sprite** bond now online, lean into her new `Captivate Audience` and `Harmonize` powers in Matrix/VR scenes while prioritizing her `Level 1 -> 6` Karma climb.

---

## 5. Session Pacing & Airtime Balance Table

| Phase / Scene | Approximate Window | AshE Role & Spotlight |
| :--- | :--- | :--- |
| **Meet & Matrix Legwork (`Obso-1337 Cafe`)** | `6:39 PM – 7:30 PM` | **High:** `Matrix Search` (`7` hits), *Online Fame* Heat check, Fairlight Caliban handoff. |
| **Campus & Building Infiltration** | `7:30 PM – 9:30 PM` | **High:** `Matrix Perception`, `Con` social assist, `Metahuman In The Middle`. |
| **Resonance Well & Rogue Spirit (`Scenes 6–7`)** | `9:30 PM – 12:05 AM` | **High:** Held position during GM whisper check, unarmed twin strikes (`6`/`4` hits), HTR salvage. |
* **Exfil, Mitsuhama Delivery & Debrief** | `12:05 AM – 12:22 AM` | **Moderate:** `Clearsight` recon, team Heat bribe (`-2,000¥` AshE), `Ayane Misutoraru` (`+1 FP`), `M0dem & Rout3r` (`+1 FP`), `2× Fairlight Caliban (R6)`, `2× Fichetti Security 600`. |

---

## Writers' Room Storyboard Pitches (`storyboard.md`)

1. **Pitch A — *The First Chord (`Sprite Conduit`)*:**
   * **Central Premise:** In the quiet hours after the Fairlight Resonance well, Étaín refuses to let Aisling dissolve back into the Resonance one last time—weaving `Sprite Conduit` to anchor her twin permanently as a **Level 1 Music Ally Sprite** (`ASDF 1/1/5/1`), even though it strips Aisling down to her rawest, smallest harmonic seed.
   * **Thematic Vertical:** *Diegetic Consecration & Twinhood* (Karma as spiritual permanence).
   * **Tabletop Mechanical Anchor:** Submersion Grade 4 (`Sprite Conduit`, `6K`) + Aisling Level 1 Music Ally Sprite (`8K`).
2. **Pitch B — *Two Calibans (`Armorlink` & `Securelink`)*:**
   * **Central Premise:** With `Sprite Conduit` anchored, Étaín and Aisling each tune their new **Fairlight Caliban** commlink (`Armorlink 6`, `Securelink 3`, `PA R6`, `P-ICE Spines`, `MeFeed`) before **CMP 2083-13** (*General's Daughter*), where Aisling's permanent **Level 3 Music Ally Sprite** bond and dual DART mounts come online.
   * **Thematic Vertical:** *Artificial Somatic Homeostasis* (maintenance as metabolism).
   * **Tabletop Mechanical Anchor:** `2× Fairlight Caliban` PAN upgrades (`6,000¥`); Ally Sprite creation & drone repairs/mounts shifted to `CMP 2083-13`.
