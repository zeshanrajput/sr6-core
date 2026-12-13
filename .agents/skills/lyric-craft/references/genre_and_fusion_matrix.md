# Genre Profiles, Songwriting Schools & Cultural Fusion Matrix

Load this reference during **Stage 0** of `lyric-craft` when selecting a musical style from TTRPG narrative context, designing cross-cultural collaborations, or calibrating section-level syllable and cadence targets.

---

## 1. The Six Songwriting Schools of Thought

Different musical styles operate under fundamentally different lyrical laws—and AI vocal engines (`flowmusic.app`, Lyria, Suno) infer beat subdivision, breath placement, and melodic contour directly from your syllable density and stanza geometry.

| School | Core Axiom | Signature Lyrical Mechanics | Primary Profiles |
| :--- | :--- | :--- | :--- |
| **1. Melodic Math** *(Max Martin / Cheiron)* | *Melody & phonetics rule; words serve the hook.* | Tight `5–8` syl lines, strict V1/V2 syllable & stress symmetry (`±1`), open vowels on held notes, chorus before `0:50`. | `synthpop`, `global-fusion` |
| **2. Prosodic Stability / Instability** *(Pat Pattison / Berklee)* | *Form mirrors emotional equilibrium.* | **Stable** (4 lines, matched length, `AABB`/`ABAB`) = control; **Unstable** (3 or 5 lines, sudden 3–4 syl spotlight line, `ABAC`) = longing, panic, pivot. | `ballad`, Pre-Choruses & Bridges |
| **3. Percussive Flow Grid** *(Hip-Hop / DAW Top-Lining)* | *Words are drums; pocket beats vowel sustain.* | Multisyllabic internal rhymes, plosive consonants (`t, k, p, b, d`), snare-anchor words on beats 2 & 4, pickup syllables (anacrusis), minimal mid-line punctuation. | `hiphop`, `pop-punk`, `kpop` (rap verses), `industrial` |
| **4. Narrative Furniture & Recontextualization** *(Sheila Davis / Ralph Murphy)* | *Verse = Time/Place object; Chorus = universal thesis.* | Strict **POV & Tense contract** (e.g., Past-tense specific Verse → Present-tense Chorus); identical Chorus words gain deeper meaning after Verse 2 & Bridge. | `ballad`, `nola-brass`, diss/story tracks |
| **5. Character Subtext & Conversational Friction** *(Stephen Sondheim)* | *"Content dictates form." Lyrics are dramatic action.* | Subtext/unreliable narration (denying X while revealing Y), distinct character diction per vocalist in duets, zero inverted "Yoda-rhyme" syntax. | Character duets, `[Spoken Break]` tracks |
| **6. Electronic Mantra & Negative Space** *(Brian Eno / French-Touch)* | *Vocals are a timbral loop inside the groove.* | Ultra-sparse `2–6` syl chant loops, micro-variation repetition, no narrative verses required; `[Filter Build]` → `[Drop]` / `[Instrumental Break]` *is* the climax. | `electronic` |

---

## 2. The 15 Style Profiles & Section Budgets

All syllable budgets denote **`ideal_min–ideal_max` (`hard_cap`)** for the lead vocal line (excluding short `(1–5 word backing ad-libs)`).

| Profile (`--genre`) | Aliases | Verse | Pre-Chorus | Chorus | Bridge | Total Lines (`flowmusic`) | Typical BPM & AI Cadence / Formatting Keys |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`synthpop`** | `pop`, `darkwave`, `dream-pop`, `indie-electro`, `art-pop`, `body-heat` | `5–8` (`9`) | `3–6` (`8`) | `4–8` (`9`) | `4–8` (`9`) | `≤ 44` (`≤ 360` syl) | `115–128 BPM`. Flowing verse → clipped plosive pre-chorus → open-vowel chorus. Strict V1/V2 symmetry. |
| **`electronic`** | `mantra`, `club`, `french-touch` | `2–6` (`8`) | `2–5` (`7`) | `2–6` (`7`) | `2–6` (`7`) | `≤ 36` (`≤ 220` syl) | `118–130 BPM`. Repeat short hypnotic hooks; surround vocals with `[Filter Build]`, `[Drop]`, `[Instrumental Break]`. |
| **`pop-punk`** | `rock`, `grunge`, `post-punk`, `coldwave`, `dance-punk` | `6–10` (`11`) | `4–8` (`10`) | `5–9` (`11`) | `4–9` (`11`) | `≤ 54` (`≤ 520` syl) | `132–175 BPM`. Driving 8th-note guitar momentum, `!` chorus punches, `(gang-vocal echoes!)`, `[Spoken Break]`. |
| **`ballad`** | `folk`, `acoustic` | `5–10` (`11`) | `4–8` (`10`) | `4–9` (`11`) | `4–10` (`11`) | `≤ 28` (`≤ 220` syl) | `65–92 BPM`. Generous `,` micro-breaths and `...` sustained trails; use short spotlight lines for vulnerability. |
| **`rnb`** | `soul` | `4–8` (`9`) | `3–6` (`8`) | `3–7` (`8`) | `3–8` (`9`) | `≤ 28` (`≤ 200` syl) | `70–105 BPM`. Leave syllable space so the vocalist can bend notes (`~` / `...` melisma) without rushing. |
| **`hiphop`** | `rap`, `hyperpop`, `rage-rap`, `trap-metal`, `glitch-hop`, `cyber-rap` | `7–14` (`16`) | `5–11` (`13`) | `5–11` (`13`) | `6–13` (`15`) | `≤ 64` (`≤ 720` syl) | `85–155 BPM`. Dense internal rhymes, punctuation-free breath runs, sharp line breaks mapping snare pockets. |
| **`industrial`** | `ebm` | `4–8` (`9`) | `3–6` (`8`) | `3–7` (`8`) | `3–8` (`9`) | `≤ 44` (`≤ 360` syl) | `105–135 BPM`. Imperative trochaic stomps (`DA-dum-DA-dum`); harsh consonant endings (`-kts`, `-sts`) allowed for bite. |
| **`darksynth`** | `synthwave`, `midtempo-bass`, `cyber-bass`, `vexelstrom` | `4–7` (`8`) | `3–6` (`7`) | `3–7` (`8`) | `3–7` (`8`) | `≤ 32` (`≤ 220` syl) | `90–115 BPM`. Heavy distorted midtempo bass, analog arpeggios, brooding sustained hooks. |
| **`big-beat`** | `breakbeat`, `dnb`, `drum-and-bass`, `acid-techno`, `breakcore`, `rave` | `3–7` (`8`) | `2–5` (`7`) | `2–6` (`7`) | `3–7` (`8`) | `≤ 38` (`≤ 260` syl) | `125–145` (breakbeat) or `165–176` (DnB). Kinetic rave hooks, chopped breakbeats, `[Drop]`/`[Breakdown]`. |
| **`trip-hop`** | `downtempo`, `noir-electronic`, `phantom-liberty`, `cloud-noir` | `5–9` (`10`) | `3–7` (`8`) | `4–8` (`9`) | `4–9` (`10`) | `≤ 28` (`≤ 210` syl) | `70–95 BPM`. Dusty sub-bass, orchestral-electronic noir tension, haunted intimate vocal delivery. |
| **`cyber-metal`** | `nu-metal`, `industrial-metal`, `chrome-rock`, `samurai`, `post-hardcore` | `5–10` (`12`) | `4–8` (`10`) | `4–9` (`11`) | `4–10` (`12`) | `≤ 48` (`≤ 430` syl) | `95–155 BPM`. Drop-tuned riffs, syncopated rap-rock verses, explosive anthemic shouts. |
| **`nola-brass`** | `blues-brass`, `second-line`, `jazz-torch`, `jazz-noir` | `5–10` (`11`) | `4–8` (`9`) | `4–9` (`10`) | `4–9` (`10`) | `≤ 44` (`≤ 360` syl) | `95–138 BPM` (second-line bounce) or `72–90 BPM` (torch/coffin-cello). Syncopated call-and-response + `[Brass Break]`. |
| **`jpop-anisong`** | `jpop`, `jrock` | `6–10` (`12`) | `5–9` (`11`) | `6–10` (`12`) | `5–10` (`12`) | `≤ 54` (`≤ 520` syl) | `135–185 BPM`. *A-melo* (Verse) → *B-melo* (Pre-Chorus) → `[1-beat full-band silence stop]` (*kime*) → soaring *Sabi* (Chorus). |
| **`kpop`** | — | `5–12` (`14`) | `4–8` (`10`) | `4–8` (`10`) | `4–9` (`11`) | `≤ 54` (`≤ 520` syl) | `110–135 BPM`. Multi-texture switch-up: melodic + rap handoff verse → silky R&B pre-chorus → chanted *Killing Part* + `[Dance Break]`. |
| **`global-fusion`** | `sapphire`, `world-pop`, `cyber-choral` | `5–9` (`10`) | `4–7` (`9`) | `4–8` (`10`) | `4–9` (`10`) | `≤ 44` (`≤ 360` syl) | `98–126 BPM`. Core pop hook clarity + host-culture percussion engine & lead instrument + phonetic code-switched hook. |

### Tempo & Total Line-Count Pacing Law (`flowmusic.app`)
At `70–90 BPM` (`1 bar ≈ 2.6–3.4s`), a `3:10–3:30` track only holds `~48–56` vocal bars. Keeping slow-tempo tracks (`ballad`, `rnb`, `trip-hop`) to **`20–28` sung lines (`~140–210` syllables)**—for example `4`-line verses, `4`-line choruses, and a `4`-line bridge at `5–7` syllables per line—gives the vocalist room for breath, melisma, and 2-bar phrasing without double-time cramming or `3:30` cutoffs. Always lint against the exact target profile (`--genre rnb`, not `ballad`) before generating.

---

## 3. TTRPG Geography & The "*Sapphire* Blueprint" for Cross-Cultural Fusion

Characters do not write music in a sterile vacuum—their catalog evolves with the sprawls they inhabit, the runs they survive, and the local artists they collaborate with.

### The "*Sapphire* Rule" (Authentic Fusion vs. Tourist Pastiche)
Modeled on cross-cultural pop production (such as Ed Sheeran & Arijit Singh's *Sapphire*, fusing Western pop melodic math and acoustic guitar with on-location *tabla/dhol/sitar* and Punjabi playback vocals):
1. **Keep the Artist's Core Identity Anchor:** Retain the character's recognizable vocal interplay and one signature instrument (e.g., dual-female harmonies + electric guitar or keytar).
2. **Adopt the Host Culture's Rhythmic Engine + One Lead Timbre:** Let the travel location drive the percussion pocket and one featured regional instrument—never dump 10 competing instruments into one prompt.
3. **Earn Code-Switched Hooks Phonetically:** When incorporating a guest vocalist or non-English hook phrase (Japanese, Korean, Louisiana French/Creole, Punjabi, Irish Gaelic, Cantonese), keep it to a **2–6 syllable idiomatic hook or call-and-response**, verify natural stress alignment, and document the pronunciation in `Phonetic Notes`.

### Regional Sprawl Sonic Palettes

* **Seattle Metroplex (PNW Rain / Capitol Hill / Redmond Barrens):**
  * *Primary Profiles:* `synthpop` (darkwave sawtooth bass, gated snare, minor-key harmonies), `pop-punk` (overdriven Stratocaster + bright arpeggio stingers), `industrial` (underground Barrens club EBM).
  * *Exclude Styles:* `bright sunny ukulele, cheerful tropical pop, country twang`.
* **New Orleans / CAS (`NOLA` — Bourbon Street, Lower Ninth, Bayou, Coffin Clubs):**
  * *Primary Profiles:* `nola-brass` (syncopated second-line snare, sousaphone bassline, punchy trumpet/trombone stabs fused with synthpop or electric guitar; OR gothic "Coffin-pop" torch-jazz pairing solo cello, upright bass, brushed snare, and haunted alto vocals).
  * *Exclude Styles:* `sterile 4-on-the-floor Euro-trance, generic stadium bro-country`.
* **Neo-Tokyo / Kansai (`jpop-anisong` & Midnight Shibuya Club):**
  * *Primary Profiles:* `jpop-anisong` (high-BPM overdrive guitar + synth lead, *A-melo/B-melo* buildup, `[Sudden 1-beat instrumental stop]` *kime* before an explosive minor-to-major *Sabi* chorus) or `electronic` (sleek midnight electro-house collab).
  * *Exclude Styles:* `slow acoustic campfire folk, sluggish tempo, muddy lo-fi mumble`.
* **Neo-Seoul (`kpop` & Gangnam Electro-R&B):**
  * *Primary Profiles:* `kpop` (crisp 808/synth bounce, rapid vocal handoffs between cool rap/talk-singing and warm legato R&B pre-chorus, minimalist earworm *Killing Part* chorus, `[Beat Switch - Dance Break]`).
  * *Exclude Styles:* `flat unchanging acoustic strumming, sleepy ballad pacing`.
* **Global & Heritage Cross-Pollination (`global-fusion` / `ballad`):**
  * *South Asian / Desi-Pop Fusion:* Rolling *dhol/tabla* groove + *sitar* or *santoor* counter-melody locked to crisp synth-bass and soaring duet chorus.
  * *Celtic / Gaelic Heritage Modal:* *Bodhrán* pulse, modal Dorian/Aeolian melody, uilleann pipe or Celtic harp motif woven into atmospheric dark-pop or intimate SynthV/hybrid arrangements.
  * *Hong Kong / Kowloon / Southeast Asia:* Cantopop dramatic orchestral-synth balladry (`ballad`) or kinetic night-market breakbeat fusion.

---

## 4. Canonical Cyberpunk Media Soundtrack Matrix

Use this table whenever the user requests a track inspired by iconic cyberpunk media:

| Media Property | Iconic Sonic Signatures & Reference Cuts | Mapped `lyric-craft` Profile(s) |
| :--- | :--- | :--- |
| ***Cyberpunk 2077*** | **Vexelstrom** (HEALTH *"Major Crimes"*, industrial/midtempo), **Morro Rock** (SAMURAI / Refused *"Chippin' In"*), **Body Heat** (*"PonPon Shit"*, Grimes/Lizzy Wizzy), **The Dirge** (RTJ *"No Save Point"*), **Royal Blue** (bebop/jazz), ***Phantom Liberty*** (spy-noir) | `darksynth`, `cyber-metal`, `synthpop` (`body-heat`), `hiphop` (`cyber-rap`), `nola-brass` (`jazz-noir`), `trip-hop` (`phantom-liberty`) |
| ***Edgerunners* (S1 & S2)** | **S1:** Franz Ferdinand *"This Fffire"* (OP), Rosa Walton *"I Really Want to Stay at Your House"* (dream-synth), Akira Yamaoka dark ambient. **S2:** The Cure *"10:15 Saturday Night"* (post-punk OP), Petite Meller *"Watson"* / *"High Forever"* (art-pop), Rico Nasty *"You Can't Run From Me"* (rage-rap), Corbin *"Worth It"* (cloud-noir) | `pop-punk` (`post-punk`), `synthpop` (`dream-pop`, `art-pop`), `hiphop` (`rage-rap`), `trip-hop` (`cloud-noir`), `darksynth` |
| ***The Matrix* (1999)** | Rob Dougan *"Clubbed to Death"* & Massive Attack (trip-hop/orchestral), Propellerheads *"Spybreak!"* & The Prodigy (big-beat/breakbeat), Rage Against the Machine / Deftones / Ministry (nu/industrial metal) | `trip-hop`, `big-beat` (`breakbeat`), `cyber-metal` (`nu-metal`, `industrial-metal`) |
| ***Ghost in the Shell* / *Blade Runner* / *Akira*** | Kenji Kawai polyphonic choir + taiko, Vangelis synth-blues, Geinoh Yamashirogumi ceremonial percussion | `global-fusion` (`cyber-choral`), `nola-brass` (`jazz-noir`), `darksynth` |
