---
name: ashe-vocal-production
description: >-
  Produce recurring singing vocals and audio memos for AshE (@AshE_Official) using
  Synthesizer V Studio Basic, ffmpeg vocal-chain presets, and GitHub Release
  deployment. Use when generating new songs, covers, or vocal stems for Aisling
  or Étaín.
---

# AshE Vocal Production Pipeline

## 1. Voice Casting & Tool Choice
- **Aisling (Lead / Vulnerable / A Cappella):** **Eleanor Forte AI Lite** in Synthesizer V Studio Basic (use lower register `D3–D4` for raw, haunting chest-voice intimacy).
- **Étaín / Brighter Pop / Harmonies:** **SOLARIA AI Lite**.
- **Do NOT use Lyria for lead vocals** (vocal identity drifts between releases, and `lyria-3` blocks well-known lyrics with `400 recitation`).
- **Full-Band Hybrid Workflow:** Prompt **Lyria 3.5** for `instrumental only` at a stated BPM/key, render locked vocal stems in **Synthesizer V Studio Basic**, and mix stems with `ffmpeg`.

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
