---
name: ashe-vocal-production
description: >-
  Produce recurring singing vocals, full-studio singles, and visual/inpainting/video
  assets for AshE (@AshE_Official) using `sr6 media`, Google Flow, flowmusic.app,
  lyric-craft, Synthesizer V Studio Basic, and GitHub Release deployment.
---

# AshE Vocal & Media Production Router

Prefer the deterministic **`uv run sr6 media`** CLI for repeatable mastering, tagging, triage, MV assembly, and official API visuals:

| Task | Command / Reference |
| :--- | :--- |
| Validate `lyric-craft` package (+ optional Lyria API gen) | `uv run sr6 media song-prep <pkg.md> [--generate]` |
| Master, scrub `2081` atoms, split GPU stems, publish | `uv run sr6 media master-song <audio> --char <id> [--pkg <pkg.md>] [--preset diaphragm_warm\|cyberpunk] [--cover <img>] [--stems] [--publish]` |
| FFT sync, cut/strobe triage, contact sheets, starter timeline | `uv run sr6 media triage <master> <takes_dir> [--whisper]` |
| Render 24fps integer-frame MV (w/ RIFE `speed_ramp`) from `timeline.yaml` | `uv run sr6 media build-mv <timeline.yaml> [--promo] [--publish]` |
| Generate WebP stills (Nano Banana 3) / video (Omni 1.2 Flash) | `uv run sr6 media visual --char <id> --refs @Aisling --prompt "..." [--video] --out <path>` |
| Add reverse-chronological MeFeed post | `uv run sr6 story mefeed-add --char AshE --title "..." --audio "../media/<track>.m4a"` |

## Detailed References (Read Only What You Need)

- **Music Video Take Review, 4-Gate `1.5 FPS` QA & Assembly:** [references/music_video_pipeline.md](./references/music_video_pipeline.md)
- **Google Flow Browser Workflows & Anti-Bleed:** [references/flow_browser_guide.md](./references/flow_browser_guide.md)
- **Synthesizer V `.svp` Scoring (Covers / Fixed Melodies):** [references/synthv_scoring.md](./references/synthv_scoring.md)
- **Song Package Drafting:** Use `lyric-craft` (`.agents/skills/lyric-craft/SKILL.md`).
