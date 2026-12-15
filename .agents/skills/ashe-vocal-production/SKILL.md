---
name: ashe-vocal-production
description: >-
  Produce recurring singing vocals, full-studio singles, and visual/inpainting/video
  assets for AshE (@AshE_Official) using Google Flow (browser subagent),
  flowmusic.app, lyric-craft, Synthesizer V Studio Basic, ffmpeg vocal/video chains,
  and GitHub Release deployment. Use when generating new songs, covers, vocal stems,
  character stills, inpainted touch-ups, or music videos for Aisling or Étaín.
---

# AshE Vocal Production Pipeline

## 1. Voice Casting & Tool Choice

- **Aisling (Lead / Vulnerable / A Cappella):** **Eleanor Forte AI Lite** in Synthesizer V Studio Basic (use lower register `D3–D4` for raw, haunting chest-voice intimacy).
- **Étaín / Brighter Pop / Harmonies:** **SOLARIA AI Lite**.
- **Do NOT use Lyria for lead vocals** (vocal identity drifts between releases, and `lyria-3` blocks well-known lyrics with `400 recitation`).
- **Full-Band Hybrid Workflow:** Prompt **Lyria 3.5** for `instrumental only` at a stated BPM/key, render locked vocal stems in **Synthesizer V Studio Basic**, and mix stems with `ffmpeg`.
- **Full-Studio Original Singles, Remixes & Collabs (`flowmusic.app` + `lyric-craft` — DEFAULT):** Always default to `flowmusic.app` unless scoring a cover/public-domain melody (such as *Amazing Grace* or *God Rest Ye Merry, Gentlemen*). Activate `lyric-craft` (`.agents/skills/lyric-craft/SKILL.md`) to read the TTRPG session/location context, recommend a style profile (e.g., Seattle `synthpop` / `pop-punk` core, `nola-brass` second-line or coffin-cello torch remix after NOLA runs, `jpop-anisong` / `kpop` / `global-fusion` after overseas runs), draft a coupled **Song Package** (`Narrative & Style Rationale` + positive `Style Prompt` + isolated `Exclude Styles` + formatted lyrics), and validate with `uv run python .agents/skills/lyric-craft/scripts/lint_lyrics.py <package.md> --require-package --strict` (`0` errors/warnings). For AshE's core Seattle darkwave sound, anchor positive prompts around heavy distorted analog sawtooth bass, minor-key dual-female harmonies, gated snare, dark electric guitar + retro keytar, and put unwanted pulls (`bright city pop, ukulele, cheerful acoustic indie`) in `Exclude Styles`—never as inline `"no X"` negations inside `Style Prompt`.

## 1B. Browser-Driven Visual & Inpainting Production (Google Flow)

- **Prefer Google Flow (`browser` subagent) over one-shot `image-generator`:** Whenever generating or refining character stills, tabloid/paparazzi snaps, storyboard keyframes, or motion clips, delegate to the `browser` subagent at `https://labs.google/fx/tools/flow`. (If Google/Flow login is required, pause and let the user sign in, then resume via `send_message` on the same subagent.)
- **Lock Twin Identity with Canonical References:** Upload or select AshE's canonical reference sheets (`characters/AshE/images/ref_aisling.webp`, `ref_etain.webp`, `aisling_flow_portrait.webp`, `etain_flow_portrait.webp`) as Flow ingredients/references.
- **Inpainting & Touch-Up Loop:** Use Flow's **inpainting / region touch-up** tools to fix micro-details (cinnamon freckles, pastel-indigo/solar-gold dermal circuit pathways, hands, instruments, props, facial expressions) without discarding a strong composition. Reuse the same `browser` subagent via `send_message` for iterative touch-ups, and chain approved stills directly into Flow video/motion clips.
- **WebP-Only Image Hygiene:** Convert exported stills to `.webp` at `characters/AshE/images/<name>.webp` (deleting any raw `.png`/`.jpg` files) and register them in `characters/AshE/reference/visual_anchors.md`.

## 1C. Browser-Driven Full-Studio Music Generation (`flowmusic.app`)

1. Draft and lint a coupled **Song Package** with `lyric-craft` (`--require-package --strict`, 0 errors/warnings), confirming the TTRPG narrative & regional style rationale.
2. Delegate to the `browser` subagent to open `https://flowmusic.app`, paste the package's `Lyrics`, `Style Prompt`, and `Exclude Styles` (if supported by the UI/Producer prompt), generate takes, and download the chosen master.
3. Save the master to `characters/AshE/media/<track>.m4a`, upload to GitHub Release `character-media-v1` as `ashe_<track>.m4a`, and wire `<audio controls>` into `characters/AshE/chapters/mefeed.qmd`.

## 1D. Music Video Take Review & Assembly Protocol

- **Division of Labor:** Use **`flow.google.com`** for original image anchors, character stills, and B-roll clips; use **`flowmusic.app`** across multiple staggered 45–60s runs per performer for natural lip-synced singing (prefer native singing takes over post-hoc `Sync.so`/`MuseTalk`).
- **Runbook:** Follow [references/music_video_pipeline.md](./references/music_video_pipeline.md) for FFT audio cross-correlation, `SHOT_CATALOG.md` (`V<take>-<NN>` / `P<NN>` / `B<NN>` IDs), `trim=start:end` + **RIFE (`rife-v4.6`)** GPU smoothing, and the single-column Supporter Scroll epilogue.

## 2. Authoring `.svp` Scores (`705,600,000` blicks = 1 quarter note)

- Reference generator: `characters/AshE/media/vocal_pipeline/generate_amazing_grace_svp.py`.
- **Syllables & Breaths:** `+` continues the next syllable of a multi-syllable word; `-` holds a melisma/slur; `br` inserts a natural breath at phrase boundaries.
- **Homographs:** Set explicit ARPABET `phonemes` on ambiguous words (e.g., `"l iy d"` for `"lead"`).
- **Zero Overlaps:** Always assert `notes[i]["onset"] + notes[i]["duration"] <= notes[i+1]["onset"]` and strictly ascending timestamps in `time.tempo` and `mainGroup.parameters`.
- **Emotional Delivery:** Use wide *sotto voce* (`-7` to `-12 dB`) ↔ full-voice (`0.0 dB`) `loudness` arcs coupled with `breathiness` (`+0.35..+0.48` in *sotto voce*, `+0.08` at peaks) and `tension` (`-0.30..0.0`), plus gentle rubato. Avoid artificial `pitchDelta` wobble gimmicks and mid-phrase breath spam.

## 3. Rendering in Synthesizer V Studio Basic

1. Open the `.svp` in Synthesizer V Studio Basic and assign the voicebank in the **Voice** panel.
2. Export via **Right Sidebar → Render panel → Bounce to Files** (`File → Export` only exports MIDI).
3. Save the raw bounce inside `characters/AshE/media/vocal_pipeline/` (gitignored via `*.wav`).

## 4. Mastering (`ffmpeg`)

Run `characters/AshE/media/vocal_pipeline/process_aisling_vocal.py`:

```powershell
uv run python characters/AshE/media/vocal_pipeline/process_aisling_vocal.py <raw.wav> --preset diaphragm_warm --out-dir characters/AshE/media/vocal_pipeline
```

- **`diaphragm_warm`:** Raw close-mic (`lowpass=7800`, `-1.5 dB @ 3.6 kHz`, `LRA=18` to preserve *sotto voce* dynamics, 2s dead-air tail).
- **`cyberpunk`:** Brighter stereo chorus shimmer for upbeat synth-pop.

## 5. Publishing & CI/CD Deployment

1. Copy the winning `.m4a` to `characters/AshE/media/<track>.m4a` (gitignored by `*.m4a`).
2. Upload to GitHub Release `character-media-v1` with the `ashe_` prefix so `.github/workflows/deploy.yml` fetches it during build:

   ```powershell
   Copy-Item "characters/AshE/media/<track>.m4a" "scratch/ashe_<track>.m4a"
   gh release upload character-media-v1 "scratch/ashe_<track>.m4a" --clobber
   Remove-Item "scratch/ashe_<track>.m4a"
   ```

3. Wire `<audio controls>` into `characters/AshE/chapters/mefeed.qmd` pointing to `../media/<track>.m4a`.
4. **Video Assets (`.mp4`):**
   - *Short Promo Clips (Discord direct upload):* Compress to `720p` under `10 MB` (`-c:v libx264 -preset slow -crf 23 -pix_fmt yuv420p -c:a aac -b:a 128k -movflags +faststart`) and upload to `character-media-v1` with the `ashe_` prefix.
   - *Full-Length Music Videos (Self-Hosted GitHub Pages + Discord Embed):* Encode at `-c:v libx264 -preset slow -crf 24 -pix_fmt yuv420p -c:a aac -b:a 128k -movflags +faststart` (`~20–35 MB`), upload to `character-media-v1` with the `ashe_` prefix, wire `<video controls poster="...">` into `characters/AshE/chapters/mefeed.qmd`, and share the **bare** GitHub Pages `.mp4` URL on its own line in Discord (never a masked `[text](url)` link).
