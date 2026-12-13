---
name: lyric-craft
description: >-
  Write, tighten, and lint singable TTRPG character song packages using style-specific
  songwriting schools (Max Martin Melodic Math, Pat Pattison prosody, percussive flow grids,
  electronic mantras, and cross-cultural fusion), CMU phonetic validation, and coupled
  flowmusic.app / Synthesizer V production specs. Use whenever drafting, adapting, or linting
  lyrics, regional tour/collab tracks, or character singles (including @AshE_Official).
---

# Lyric Craft & Production Package Pipeline

Lyrics are never written in a genre-blind vacuum. Both human songwriting craft and AI audio transformers (`flowmusic.app`, Lyria, Suno) treat syllable density, stanza geometry, and punctuation as hard rhythmic and melodic instructions.

---

## Stage 0: TTRPG Narrative Context, Engine & Style Gate

1. **Read Narrative Context First:** Before drafting or refining lyrics, check the character's TTRPG context (`character_log.qmd`, recent session sprawl/travel location, emotional aftermath, and in-universe collaborators).
2. **Recommend & Proceed (Never Write Genre-Blind):**
   - If the user specifies a musical style, lock the matching profile from [genre_and_fusion_matrix.md](./references/genre_and_fusion_matrix.md).
   - If the target style is **not** specified, derive **1 primary style recommendation + 1–2 plausible alternate directions** from the TTRPG narrative (e.g., Seattle darkwave/pop-punk home sound vs. NOLA second-line brass/torch-cello remix vs. Neo-Tokyo `jpop-anisong`, Seoul `kpop`, or *Sapphire*-style `global-fusion` after an overseas run). Present this reasoning inside `## Narrative & Style Rationale` for human review, and draft immediately using the primary recommendation.
3. **Engine Default Rule:**
   - **Default to `flowmusic`** (`flowmusic.app`) for all original songs, collabs, and remixes.
   - **Use `synthv` ONLY for covers / public-domain melodies** (e.g., *Amazing Grace*, *God Rest Ye Merry, Gentlemen*) where generative models hit recitation blocks or drift from a fixed melody, or when the user explicitly requests `.svp` vocal stems.

---

## Stage 1: Coupled Song Package Format (Required for `flowmusic`)

The lyricist's job is to guarantee downstream generation success. Every `flowmusic` draft must be saved and presented as a coupled **Song Package** (validated with `--require-package`):

```markdown
# Song Package: <Track Title>

## Narrative & Style Rationale
- **TTRPG Context:** <Recent run, sprawl location, emotional subtext, or collab hook>
- **Recommended Style (`<profile>`):** <Why this sonic profile & songwriting school fits>
- **Alternate Directions Considered:** <1–2 alternate style takes the user can request instead>

## Production Spec
- **Engine:** `flowmusic`
- **Profile:** `<synthpop|electronic|pop-punk|ballad|rnb|hiphop|industrial|darksynth|big-beat|trip-hop|cyber-metal|nola-brass|jpop-anisong|kpop|global-fusion>`
- **BPM / Key:** `<e.g., 124 BPM, F# minor>`
- **POV & Tense:** `<e.g., 1st-Person Plural ("we") -> 2nd-Person target ("you"); Past Verse -> Present Chorus>`
- **Sensory Anchor:** `<1 concrete, camera-visible physical object per verse>`
- **Style Prompt:** <Positive era/micro-genre, BPM, key, core instruments, regional groove/timbre, and vocal direction — NO negative words ("no", "without", "not")!>
- **Exclude Styles:** <Comma-separated unwanted style pulls isolated from Style Prompt, e.g., bright ukulele, cheerful city pop, stadium bro-country>
- **Phonetic Notes:** <Confirmations for any heteronyms, code-switched hook phrases, or character pronunciations>

## Lyrics
[Intro]
[Instrumental / groove directive]

[Verse 1 - Female Vocal A, warm]
...
```

> **Exclude Isolation Rule:** Never write `"no city pop"` or `"without acoustic guitar"` inside `Style Prompt:`—keyword parsers often activate the negated style. Put all unwanted traits inside `Exclude Styles:`.

---

## Stage 2: Style-Specific Prosody, Phonetics & Engine Grammar

Consult [genre_and_fusion_matrix.md](./references/genre_and_fusion_matrix.md) for the full 6-school breakdown, regional fusion rules, and per-section syllable caps:

- **Quick Lead-Line Syllable Caps (`Verse / Pre-Chorus / Chorus`):**
  - `synthpop` (`pop`, `darkwave`): `5–8 / 3–6 / 4–8` (cap `9`) — strict V1/V2 symmetry (`±2` max)
  - `electronic` (`mantra`, `french-touch`): `2–6 / 2–5 / 2–6` (cap `7–8`) — chant loops + `[Drop]` / `[Instrumental Break]`
  - `pop-punk` (`rock`, `grunge`): `6–10 / 4–8 / 5–9` (cap `11`) — driving 8ths + `(gang-vocal echoes!)`
  - `ballad` (`folk`, `acoustic`): `5–10 / 4–8 / 4–9` (cap `11`) — rubato commas/ellipses + spotlight short lines
  - `rnb` (`soul`): `4–8 / 3–6 / 3–7` (cap `8–9`) — leave negative space for melisma (`~` / `...`)
  - `hiphop` (`rap`, `hyperpop`): `7–14 / 5–11 / 5–11` (cap `16`) — internal multisyllabic rhymes & snare pockets
  - `industrial` (`ebm`): `4–8 / 3–6 / 3–7` (cap `8–9`) — percussive trochaic stomps
  - `darksynth` (`synthwave`, `vexelstrom`): `4–7 / 3–6 / 3–7` (cap `8`) — midtempo cyber-bass (`≤ 32` lines, `≤ 220` syl)
  - `big-beat` (`breakbeat`, `dnb`): `3–7 / 2–5 / 2–6` (cap `8`) — kinetic rave hooks + `[Drop]` (`≤ 38` lines)
  - `trip-hop` (`downtempo`, `phantom-liberty`, `cloud-noir`): `5–9 / 3–7 / 4–8` (cap `10`) — spy-noir atmosphere (`≤ 28` lines, `≤ 210` syl)
  - `cyber-metal` (`nu-metal`, `samurai`): `5–10 / 4–8 / 4–9` (cap `12`) — drop-tuned riffs + shouts (`≤ 48` lines)
  - `nola-brass` (`second-line`, `jazz-torch`, `jazz-noir`): `5–10 / 4–8 / 4–9` (cap `10–11`) — syncopated call-and-response + `[Brass Break]`
  - `jpop-anisong` (`jpop`, `jrock`): `6–10 / 5–9 / 6–10` (cap `12`) — *A-melo → B-melo →* 1-beat *kime* stop *→ Sabi*
  - `kpop`: `5–12 / 4–8 / 4–8` (cap `14` V / `10` Ch) — rap/melodic switch-up → R&B pre-chorus → *Killing Part*
  - `global-fusion` (`sapphire`): `5–9 / 4–7 / 4–8` (cap `10`) — core artist identity + host percussion/lead + phonetic hook
- **Section Contrast:** Never write identical line lengths across Verse, Pre-Chorus, and Chorus—shift syllable budgets between sections so the AI composes distinct melodic contours.
- **Open Vowels on Sustained Hooks:** For sustained-chorus styles, end Chorus lines on open vowels, diphthongs, or sonorants (`ah, oh, ay, eye, ow, -m, -n, -l, -r`). Avoid throat-closing clusters (`-sts, -sks, -kts, -dths, -pts`).
- **Punctuation as Vocal-Synthesis Controls:**
  - `,` = brief breath/caesura without pitch reset; `.` = full breath + pitch-drop finality.
  - `...` or `~` = trailing hold / vibrato / melisma; `!` = projection boost (use sparingly).
  - `"..."` = spoken-word / intimate delivery; blank line = instrumental breath.
- **`[Brackets]` vs. `(Parentheses)`:**
  - `[Square Brackets]` = **Un-sung** section headers, vocal assignments, and instrumental cues (`[Verse 1 - Cool Alto]`, `[Brass Break - dirty sousaphone and trumpet]`).
  - `(Parentheses)` = **Sung 1–5 word backing-vocal ad-libs / echoes ONLY** (e.g., `Hashtag Not A Gun Adept! (Not a gun adept!)`). **NEVER** put stage directions `(whispering)`, speaker tags `(A)`, or instrument cues `(synth riff)` in parentheses—AI vocalists sing parentheses out loud.
- **Phonetic & Lore Landmines (`flowmusic.app` lacks local `pronunciations.yaml`):**
  - Spell all sung digits and symbols as words (`403` → `Four-oh-three`, `#` → `Hashtag`, `¥` → `new yen`).
  - Avoid raw Shadowrun acronyms/proper nouns (`MCT`, `nuyen`, `Lagniappe`, `Étaín`, `Shiawase`) in sung lines—either cut lore jargon per Stage 3, spell phonetically (`new yen`, `lan-yap`), or explicitly confirm in `Phonetic Notes`.

---

## Stage 3: Anti-Lore-Checklist, Rhyme Hygiene & AI-Slop Ban

- **One Concrete Sensory Anchor Per Stanza:** Never recite character-sheet gear or lore summaries. Pick *one* camera-visible physical detail per verse (*Ramune bottles on sticky wood*, *wet tram rails*, *powdered sugar on black sleeves*) and let liner notes carry the lore.
- **Rhyme Hygiene:** Favor family/slant rhymes (`glass/fast`, `cold/bold`, `wood/hood`) over greeting-card clichés (`fire/desire`, `heart/apart`, `night/light`, `fly/sky`, `forever/together`, `burn/yearn`, `tears/fears`). Never end two different lines in the same stanza on the **exact same word** (accidental self-rhyme), and never strand weak function words (*the, a, an, of, and, or, but, with*) at line endings.
- **Banned AI-Lyric Slop Lexicon:** `neon`, `shadows`, `echoes`, `whispers`, `static`, `ghost in the machine`, `symphony`, `chains`/`unchained`, `ashes`/`phoenix`, `electric veins`, `digital dreams`, `binary`, `shatter`, `endless night`, `dancing in the dark`, `pulse`/`heartbeat` (unless literal medical monitoring).

---

## Stage 4: Mandatory Two-Gate Validation

### Gate A: Deterministic Phonetic & Package Linter
Run [lint_lyrics.py](./scripts/lint_lyrics.py) on every draft before presenting it to the user, and revise until **0 errors and 0 warnings** remain (use `--show-stress` to inspect CMUdict `DA-dum` stress symmetry; omit `--require-package` only when linting legacy plain-text lyric files or `--engine synthv` covers):

```powershell
uv run python .agents/skills/lyric-craft/scripts/lint_lyrics.py <song_package.md> --require-package --strict
```

### Gate B: 5-Point Read-Aloud Semantic Prosody Check
Before handing off, read every stanza aloud and verify what regex cannot:
1. **Natural Spoken Stress:** Zero wrenched accents (`to-NIGHT`, `a-BOUT`) forced onto musical downbeats.
2. **Zero Forced Syntax ("No Yoda-Rhymes"):** Reject inverted word order or filler padding (`small and big`, `before you thief`) written solely to buy a rhyme.
3. **POV & Tense Consistency:** Pronouns and tenses stay consistent within each section, shifting across sections only by deliberate design.
4. **Duet Persona Contrast:** On multi-vocal tracks, Vocal A and Vocal B must sound distinct in diction and sentence rhythm, not interchangeable.
5. **Final Chorus Recontextualization:** Verse 2 and the Bridge must add emotional or dramatic weight so the Final Chorus lands with deeper meaning than Chorus 1.
