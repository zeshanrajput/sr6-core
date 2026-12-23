---
name: sr6-chapter-finalize
description: Finalize narrative chapter with Kokoro TTS audio narration, GitHub Release asset upload, project cross-linking, series bible closeout, and CI/CD verification.
version: 2.2.0
---

# SR6 Chapter Finalization Router

Stage 7 is automated as a single deterministic pipeline:

| Step / Mode | Command |
| :--- | :--- |
| Full Stage 7 (`lint` -> `prep-audio` -> `narrate` -> release upload -> `story sync` -> `build`) | `uv run sr6 story finalize "<chapter.qmd>" [--char <id>] [--voice af_heart] [--skip-upload]` |
| Dry-run gates only (lint + heteronym check) | `uv run sr6 story finalize "<chapter.qmd>" --dry-run` |
| Standalone pronunciation scan | `uv run sr6 story prep-audio "<chapter.qmd>"` |
| Monitor CI after push | `uv run sr6 ci wait` |

## Detailed Reference

- **Manual Checklist, Heteronym Rules & Series Bible Closeout:** [references/finalize_checklist.md](./references/finalize_checklist.md)
