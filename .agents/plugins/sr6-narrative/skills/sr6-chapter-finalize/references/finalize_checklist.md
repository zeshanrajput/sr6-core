# Chapter Finalization Detailed Checklist

1. **Pre-Flight Lint (`sr6 lint`):** Zero AI slop, zero `\ufffd` replacement characters, ellipses `<= 0.60` per 300 words, standard punctuation inside mindspeech (`*...*`).
2. **Audio Prep (`sr6 story prep-audio`):** Resolve contextual heteronyms (*bow* -> `bough`, *tear*, *lead*, *read*, *wind*) and unmapped Sixth World terms in `reference/pronunciations.yaml`.
3. **Kokoro TTS (`sr6 narrate`):** Engine sniffs `<audio controls src="audio/...">` and writes character ID3 tags. Requires optional extra (`uv sync --extra narration`).
4. **Zero-Git-Bloat Release Upload:** NEVER commit `.mp3` files. Upload directly to `narrative-audio-v1` with `--clobber` (handled automatically by `sr6 story finalize`).
5. **Project & Series Bible Closeout:**
   - `sr6 story sync <char_id>` updates `_quarto.yml`, `index.qmd`, and `reference/story_continuity.md`.
   - Manually promote completed beat in `reference/storyboard.md` to `Major Previous Events & Canon Anchors`, confirm `reference/voice_spec.md` era, and update `reference/visual_anchors.md` for new gear/scars.
   - `sr6 build` recompiles `*_master.yaml`, exports PDF/Roll20/XML, and builds Astro bundles.
6. **Windows PowerShell Commit Protocol:** Write multi-line commit message to `scratch/commit_msg.txt`, run `git commit -F scratch/commit_msg.txt`, delete `scratch/commit_msg.txt`, `git push origin master`, and verify CI via `uv run sr6 ci wait`.
