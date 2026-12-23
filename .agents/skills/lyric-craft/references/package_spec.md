# Coupled Song Package Format & Prosody Rules

## Stage 0: TTRPG Narrative Context, Engine & Style Gate
1. Read `character_log.qmd`, recent session location, emotional aftermath, and in-universe collaborators before drafting.
2. If style is unspecified, recommend **1 primary profile + 1–2 alternates** inside `## Narrative & Style Rationale` and draft immediately using the primary.
3. **Engine Default:** Default to `flowmusic` for originals/collabs/remixes. Use `synthv` **only** for covers/public-domain melodies or explicit `.svp` stems.

## Stage 1: Coupled Song Package Format (`--require-package`)
```markdown
# Song Package: <Track Title>

## Narrative & Style Rationale
- **TTRPG Context:** <Recent run, sprawl location, emotional subtext, or collab hook>
- **Recommended Style (`<profile>`):** <Why this sonic profile fits>
- **Alternate Directions Considered:** <1–2 alternate takes>

## Production Spec
- **Engine:** `flowmusic`
- **Profile:** `<synthpop|electronic|pop-punk|ballad|rnb|hiphop|industrial|darksynth|big-beat|trip-hop|cyber-metal|nola-brass|jpop-anisong|kpop|global-fusion>`
- **BPM / Key:** `<e.g., 124 BPM, F# minor>`
- **POV & Tense:** `<e.g., 1st-Person Plural -> 2nd-Person>`
- **Sensory Anchor:** `<1 concrete, camera-visible physical object per verse>`
- **Style Prompt:** <Positive era/micro-genre, BPM, key, core instruments, vocal direction — NO negative words ("no", "without", "not")!>
- **Exclude Styles:** <Comma-separated unwanted style pulls isolated from Style Prompt>
- **Phonetic Notes:** <Heteronyms, code-switched phrases, pronunciations>

## Lyrics
[Intro]
[Instrumental / groove directive]

[Verse 1 - Female Vocal A, warm]
...
```

## Stage 2: Prosody, Punctuation & Phonetic Landmines
- **Section Contrast:** Shift syllable budgets across Verse / Pre-Chorus / Chorus so the AI composes distinct contours.
- **Open Vowels on Sustained Hooks:** End Chorus lines on open vowels/diphthongs/sonorants (`ah, oh, ay, eye, ow, -m, -n, -l, -r`). Avoid `-sts, -sks, -kts, -dths, -pts`.
- **Punctuation:** `,` = brief breath; `.` = pitch-drop finality; `...` / `~` = hold/melisma; `!` = projection; `"..."` = spoken-word.
- **`[Brackets]` vs. `(Parentheses)`:** `[Brackets]` = un-sung headers/cues; `(Parentheses)` = **sung 1–5 word ad-libs ONLY** (AI sings parentheses out loud).
- **Phonetics:** Spell digits/symbols as words (`403` → `Four-oh-three`, `#` → `Hashtag`, `¥` → `new yen`). Avoid raw SR6 acronyms in sung lines.

## Stage 3: Rhyme Hygiene & AI-Slop Ban
- One concrete sensory anchor per stanza (never recite character-sheet gear).
- Favor slant/family rhymes; ban clichés (`fire/desire`, `heart/apart`, `night/light`, `fly/sky`, `forever/together`, `tears/fears`).
- Banned lexicon: `neon`, `shadows`, `echoes`, `whispers`, `static`, `ghost in the machine`, `symphony`, `chains`/`unchained`, `ashes`/`phoenix`, `electric veins`, `digital dreams`, `binary`, `shatter`, `endless night`, `dancing in the dark`, `pulse`/`heartbeat` (unless literal medical monitoring).

## Gate B: 5-Point Read-Aloud Semantic Prosody Check
1. Natural spoken stress (zero wrenched accents).
2. Zero forced syntax ("no Yoda-rhymes").
3. POV & tense consistency.
4. Distinct duet persona contrast.
5. Final Chorus recontextualization.
