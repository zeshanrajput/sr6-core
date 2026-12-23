# Synthesizer V Studio Basic Scoring & Mastering Reference

- **Voice Casting:**
  - **Aisling (Lead / Vulnerable / A Cappella):** **Eleanor Forte AI Lite** (use lower register `D3–D4` for raw, haunting chest-voice intimacy).
  - **Étaín / Brighter Pop / Harmonies:** **SOLARIA AI Lite**.
  - **Do NOT use Lyria for lead vocals** on covers/public-domain melodies (vocal identity drifts between releases, and `lyria-3` blocks well-known lyrics with `400 recitation`).
- **Authoring `.svp` Scores (`705,600,000` blicks = 1 quarter note):**
  - Reference generator: `characters/AshE/media/vocal_pipeline/generate_amazing_grace_svp.py`.
  - **Syllables & Breaths:** `+` continues the next syllable of a multi-syllable word; `-` holds a melisma/slur; `br` inserts a natural breath at phrase boundaries.
  - **Homographs:** Set explicit ARPABET `phonemes` on ambiguous words (e.g., `"l iy d"` for `"lead"`).
  - **Zero Overlaps:** Always assert `notes[i]["onset"] + notes[i]["duration"] <= notes[i+1]["onset"]` and strictly ascending timestamps in `time.tempo` and `mainGroup.parameters`.
  - **Emotional Delivery:** Wide *sotto voce* (`-7` to `-12 dB`) ↔ full-voice (`0.0 dB`) `loudness` arcs coupled with `breathiness` (`+0.35..+0.48` in *sotto voce*, `+0.08` at peaks) and `tension` (`-0.30..0.0`), plus gentle rubato.
- **Rendering & Mastering:**
  1. Open `.svp` in Synthesizer V Studio Basic → assign voicebank in **Voice** panel → export via **Right Sidebar → Render panel → Bounce to Files**.
  2. Master, tag `2081` MP4 atoms, and publish using `uv run sr6 media master-song <raw.wav> --char AshE --preset diaphragm_warm|cyberpunk [--cover <img.webp>] [--stems] [--publish]`.
