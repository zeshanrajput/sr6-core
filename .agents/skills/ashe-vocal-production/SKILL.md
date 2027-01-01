---
name: ashe-vocal-production
description: >-
  Produce recurring singing vocals, full-studio singles, and visual/inpainting/video
  assets for AshE (@AshE_Official) using `sr6 media`, Google Flow, flowmusic.app,
  lyric-craft, Synthesizer V Studio Basic, and GitHub Release deployment.
---

# AshE Vocal & Media Production Router

Prefer **`uv run sr6 media`** (full flags & mastering notes: [references/media_cli_reference.md](./references/media_cli_reference.md)):

| Task | Command |
| :--- | :--- |
| Validate pkg / Lyria gen | `sr6 media song-prep <pkg.md>` |
| Master & publish | `sr6 media master-song <audio> --char <id>` |
| Local inpainting | `sr6 media repaint <audio> --span S:E --out <p>` |
| Sync & strobe triage | `sr6 media triage <master> <takes_dir>` |
| Build 24fps MV | `sr6 media build-mv <timeline.yaml>` |
| Align lyrics (`.vtt`/`.srt`) | `sr6 media lyrics-sync <master.m4a> --lyrics <p>` |
| WebP stills / video | `sr6 media visual --char <id> --out <p>` |
| Add MeFeed post | `sr6 story mefeed-add --char AshE --title "..."` |

## Detailed References

- **MV Review & 4-Gate QA:** [references/music_video_pipeline.md](./references/music_video_pipeline.md)
- **Google Flow & Anti-Bleed:** [references/flow_browser_guide.md](./references/flow_browser_guide.md)
- **SynthV `.svp` Scoring:** [references/synthv_scoring.md](./references/synthv_scoring.md)
- **Sonic DNA (Local-Only):** `characters/AshE/reference/audio_spec.md`
- **Matrix Gig Economics:** [matrix_performance_economics.md](../../../characters/AshE/reference/matrix_performance_economics.md)
- **Song Packages:** `.agents/skills/lyric-craft/SKILL.md`
