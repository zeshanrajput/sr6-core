---
name: lyric-craft
description: >-
  Write, tighten, and lint singable song lyrics using music-industry best practices
  (Max Martin's Melodic Math, Pat Pattison's object writing, prosody, and AI-engine
  formatting). Use when writing custom lyrics for flowmusic.app, Lyria, or Synthesizer V,
  rewriting dense/over-stuffed drafts, or scoring character songs (including @AshE_Official).
---

# Lyric Craft & Prosody Pipeline

## 1. Max Martin's "Melodic Math" & Syllable Budgets

Negative space is half the hook. Never write prose-length 11–15 syllable lines unless writing rapid-fire hip-hop.

- **Genre Syllable Budgets (per line):**
  - **Synthpop / Pop / EDM / Rock (`--genre pop`):** `4–8` syllables (hard cap `9`).
  - **Acoustic / Folk / Ballad (`--genre ballad`):** `5–10` syllables (hard cap `11`).
  - **Hip-Hop / Hyperpop (`--genre hiphop`):** `7–13` syllables (hard cap `15`).
- **Verse Symmetry:** Corresponding lines in `Verse 1` and `Verse 2` must match syllable counts (`±1` max, `>2` triggers a warning) and stress patterns (`DA-dum-DA-dum`) so they fit the same vocal melody.
- **Section Contrast:** Contrast line lengths across sections (e.g., `6–8` syl flowing Verse → `3–5` syl clipped Pre-Chorus ramp → `5–7` syl open-vowel Chorus hook).

## 2. Phonetics, Prosody & Mouth Feel

- **Stress Alignment:** Natural spoken word stress must land on musical downbeats. Never strand weak function words (*the, of, to, and, in*) on held notes.
- **Open Vowels on Sustained Notes:** End Chorus/hook lines on open vowels, diphthongs, or resonant sonorants (`ah`, `oh`, `ay`, `eye`, `ow`, `-m`, `-n`, `-l`, `-r` — e.g., *gold, stay, fly, home, rain*). Avoid throat-closing clusters (`-sts`, `-sks`, `-kts`, `-dths`, `-pts`) at Chorus line endings.
- **Consonant Pocket:** Use crisp plosives (`t, k, p, b, d`) for rhythmic Pre-Chorus drive; smooth them out for legato ballads.

## 3. Architecture & The "Anti-Lore-Checklist" Rule (Pat Pattison Object Writing)

- **One Concrete Anchor Per Stanza:** Never list character-sheet gear, lore jargon, or backstories. Pick *one* physical, camera-visible sensory detail per 4-line verse (*rain on the glass*, *coffee gone cold*, *tail-lights in puddles*) and let the video or liner notes carry the lore.
- **Section Division of Labor:**
  - **Verse:** Specific sensory furniture & physical motion ("Show the camera").
  - **Pre-Chorus:** Shorten lines, raise urgency, pivot toward emotional release.
  - **Chorus:** Universal, crowd-singable thesis hook (someone with zero lore knowledge must want to sing it on second listen). Recontextualize the hook by the Final Chorus.
  - **Bridge:** Perspective turn or dynamic strip-down (quiet confession before the final chorus).

## 4. Rhyme Craft & AI-Lyric Slop Ban

- Favor **family / slant rhymes** (`glass/fast`, `hold/gold`, `blur/her`, `line/mind`) over greeting-card clichés (`fire/desire`, `heart/apart`, `night/light`, `fly/sky`, `forever/together`).
- **Banned AI-Lyric Slop Lexicon:** `neon`, `shadows`, `echoes`, `whispers`, `static`, `ghost in the machine`, `symphony`, `chains`/`unchained`, `ashes`/`phoenix`, `electric veins`, `digital dreams`, `binary`, `shatter`, `endless night`, `dancing in the dark`, `pulse`/`heartbeat` (unless anchored to an unmistakable literal medical context).

## 5. AI Music Engine Formatting (`flowmusic.app`, Lyria, SynthV)

- Use clean bracket meta-tags ONLY: `[Intro]`, `[Verse 1 - Female Vocal A, warm]`, `[Verse 2 - Female Vocal B, cool]`, `[Pre-Chorus - Both]`, `[Chorus - Duet Harmony]`, `[Instrumental Break - electric guitar and keytar solo]`, `[Bridge]`, `[Final Chorus]`, `[Outro]`.
- **CRITICAL TRAP:** NEVER place `(A)`, `(B)`, or parenthetical stage directions `(whispering)` / `(Shimmering synth)` on lyric lines—AI vocal generators (`flowmusic.app`, Suno, Udio) frequently sing inline parentheticals out loud. Keep all cues inside `[Square Brackets]`.

## 6. Mandatory Validation Step

Run the linter on every draft before presenting lyrics to the user, and revise until 0 errors/warnings remain:

```powershell
uv run python .agents/skills/lyric-craft/scripts/lint_lyrics.py <lyrics.txt> --genre <pop|ballad|hiphop> --strict
```
