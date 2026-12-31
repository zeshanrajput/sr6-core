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
| Master, scrub `2081` atoms, split GPU stems, publish | `uv run sr6 media master-song <audio> --char <id> [--pkg <pkg.md>] [--cover <img>] [--stems] [--publish]` *(FlowMusic: omit `--preset` for lossless `-c:a copy`; `--preset diaphragm_warm\|cyberpunk` is **SynthV raw vocals only**)* |
| Surgical local inpainting (ACE-Step 1.5, lossless splice) | `uv run sr6 media repaint <audio> --span START:END --caption "..." [--lyrics <file>] [--phonetic-sub ORIG=PHON] [--ref-window START:END] [--vocal-only] [--seeds 42,101] --out <path>` |
| FFT sync, cut/strobe triage, contact sheets, starter timeline | `uv run sr6 media triage <master> <takes_dir> [--whisper]` |
| Render 24fps integer-frame MV (w/ RIFE `speed_ramp`) from `timeline.yaml` | `uv run sr6 media build-mv <timeline.yaml> [--promo] [--promo-captions <file.ass>] [--publish]` |
| Align canonical lyrics to master `.m4a` (`.vtt`, `.srt`, optional `.ass` karaoke) | `uv run sr6 media lyrics-sync <master.m4a> --lyrics <pkg_or_txt> --out-stem <stem> [--ass] [--json]` |
| Generate WebP stills (Nano Banana 3) / video (Omni 1.2 Flash) | `uv run sr6 media visual --char <id> --refs @Aisling --prompt "..." [--video] --out <path>` |
| Add reverse-chronological MeFeed post (audio, MV, or WebP still) | `uv run sr6 story mefeed-add --char AshE --title "..." [--posted-by "@AshE_Official"] [--meta "..."] [--image "../images/<still>.webp" --image-width "85%"] [--audio "../media/<track>.m4a"] [--video "../media/<mv>.mp4" --poster "../images/<cover>.webp" --captions "../media/<mv>.vtt"] [--body-file <path>]` |

## Detailed References (Read Only What You Need)

- **Music Video Take Review, 4-Gate `1.5 FPS` QA & Assembly:** [references/music_video_pipeline.md](./references/music_video_pipeline.md)
- **Google Flow Browser Workflows & Anti-Bleed:** [references/flow_browser_guide.md](./references/flow_browser_guide.md)
- **Synthesizer V `.svp` Scoring (Covers / Fixed Melodies):** [references/synthv_scoring.md](./references/synthv_scoring.md)
- **AshE Sonic DNA (Local-Only):** `characters/AshE/reference/audio_spec.md` (Lyria/FlowMusic twin vocal anchors, instrument motifs, genre-scoped exclusions, phonetic locks).
- **Matrix Gig, Venue & MeFeed Economics:** [characters/AshE/reference/matrix_performance_economics.md](../../../characters/AshE/reference/matrix_performance_economics.md) (DRM-free release doctrine, speakeasy host no-Simrig/no-SimShare door rules, sliding-scale patronage, and MeFeed gig-post playbook).
- **Song Package Drafting:** Use `lyric-craft` (`.agents/skills/lyric-craft/SKILL.md`).
