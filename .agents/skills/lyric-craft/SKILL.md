---
name: lyric-craft
description: >-
  Write, tighten, and lint singable TTRPG character song packages using style-specific
  songwriting schools, CMU phonetic validation, and coupled flowmusic.app / Synthesizer V
  production specs.
---

# Lyric Craft & Song Package Router

Draft coupled **Song Packages** grounded in TTRPG context (`character_log.qmd`, location, collaborators), defaulting to `flowmusic` for originals (`synthv` only for covers/public-domain melodies).

| Action | Command |
| :--- | :--- |
| Validate + emit `flowmusic.app` bundle (+ optional Lyria gen) | `uv run sr6 media song-prep <package.md> [--generate]` |
| Run standalone phonetic & package linter | `uv run python .agents/skills/lyric-craft/scripts/lint_lyrics.py <package.md> --require-package --strict` |
| Inspect CMUdict stress symmetry | Add `--show-stress` to `lint_lyrics.py` |

## Detailed References (Read Only What You Need)

- **Package Format, Punctuation, Slop Ban & Gate B:** [references/package_spec.md](./references/package_spec.md)
- **Genre Matrix & Per-Section Syllable Caps:** [references/genre_and_fusion_matrix.md](./references/genre_and_fusion_matrix.md)

Gate A must pass with **0 errors and 0 warnings** (and positive `Style Prompt` free of `"no X"` negations — isolate unwanted pulls in `Exclude Styles`).
When drafting for a character, read `characters/<id>/reference/audio_spec.md` if present for locked vocal DNA, phonetic locks, and genre-scoped exclusions.
