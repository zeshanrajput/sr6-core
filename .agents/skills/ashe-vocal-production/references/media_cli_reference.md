# `sr6 media` & `mefeed-add` Full CLI Reference

Use this reference for full flags and mastering guardrails behind the `ashe-vocal-production` router.

| Task | Full Command |
| :--- | :--- |
| Validate `lyric-craft` package (+ optional Lyria API gen) | `uv run sr6 media song-prep <pkg.md> [--generate]` |
| Master, scrub `2081` atoms, split GPU stems, publish | `uv run sr6 media master-song <audio> --char <id> [--pkg <pkg.md>] [--cover <img>] [--stems] [--publish]` |
| Surgical local inpainting (ACE-Step 1.5, lossless splice) | `uv run sr6 media repaint <audio> --span START:END --caption "..." [--lyrics <file>] [--phonetic-sub ORIG=PHON] [--ref-window START:END] [--vocal-only] [--seeds 42,101] --out <path>` |
| FFT sync, cut/strobe triage, contact sheets, starter timeline | `uv run sr6 media triage <master> <takes_dir> [--whisper]` |
| Render 24fps integer-frame MV (w/ RIFE `speed_ramp`) from `timeline.yaml` | `uv run sr6 media build-mv <timeline.yaml> [--promo] [--promo-captions <file.ass>] [--publish]` |
| Align canonical lyrics to master `.m4a` (`.vtt`, `.srt`, optional `.ass` karaoke) | `uv run sr6 media lyrics-sync <master.m4a> --lyrics <pkg_or_txt> --out-stem <stem> [--ass] [--json]` |
| Generate WebP stills (Nano Banana 3) / video (Omni 1.2 Flash) | `uv run sr6 media visual --char <id> --refs @Aisling --prompt "..." [--video] --out <path>` |
| Add reverse-chronological MeFeed post (audio, MV, or WebP still) | `uv run sr6 story mefeed-add --char AshE --title "..." [--posted-by "@AshE_Official"] [--meta "..."] [--image "../images/<still>.webp" --image-width "85%"] [--audio "../media/<track>.m4a"] [--video "../media/<mv>.mp4" --poster "../images/<cover>.webp" --captions "../media/<mv>.vtt"] [--body-file <path>]` |

## Mastering Notes

- **FlowMusic lossless remux:** Omit `--preset` on `master-song` for lossless `-c:a copy`. Use `--preset diaphragm_warm|cyberpunk` for **SynthV raw vocals only**.
- **ACE-Step 1.5 repainting:** `--phonetic-sub ORIG=PHON` alters conditioning lyrics only; canonical MP4 `©lyr` atoms stay untouched. Use `--vocal-only` to isolate vocals via Demucs (`htdemucs_ft`) and splice strictly over the original backing track.
- **Lyric alignment re-export:** Pass `--from-json <stem>.lyrics.json` to `lyrics-sync` to tweak cues and re-emit `.vtt`/`.srt`/`.ass` without rerunning Whisper.
