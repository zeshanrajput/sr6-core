# Music Video Production & Take-Review Runbook

Reference guide for assembling full-length AshE music videos from Google Flow (`flow.google.com`) and `flowmusic.app` takes.

---

## 1. Tool Division of Labor & Prompting

- **Google Flow (`flow.google.com`) — Image Anchors & B-Roll:**
  - Upload canonical `.webp` sheets directly to project **Uploads / Images** (`<= 3` ingredients per shot). Never use `/character` for existing cast—it re-renders identity.
  - Keep the user in-the-loop for uploads/prompt submission when Google origin/reCAPTCHA gates appear; use the `browser` subagent for batch downloads.
- **`flowmusic.app` — Natural Lip-Synced Singing (Primary Lip-Sync Source):**
  - `flowmusic.app` is locked to a single performer per generation; run **multiple staggered 30–60s takes per performer** (e.g., Verse/Chorus, then Bridge/Final Chorus) to harvest enough clean synced footage.
  - **Queue 1 render at a time:** Never run concurrent Flow Music video jobs; concurrent jobs trigger silent/backend failures.
  - **Prefer `30s` cuts (`375 credits`) over `60s` (`750 credits`):** Preserves credits and reduces `abra` / `mv_v2_control` backend timeouts.
  - **Off-peak retries for transient backend errors:** `abra` / `mv_v2_control` failures charge **0 credits**; retry at off-peak hours rather than looping immediately.
  - **Avoid Song Editor (Beta) vocal inpainting:** Vocal line replacement swaps vocal timbre mid-chorus; generate fresh full-track cuts instead.
  - **Outdoor/no-mic stills + fresh Side chat (`recipe: "story"`):** For reliable `flowmusic.app` renders, open a **fresh Side chat** from the song page using an **outdoor / no-microphone** still (`4/4` success on *Nemawashi*). Indoor karaoke-booth/microphone stills route to `mv_v2_control` and deterministically fail after the closing `AI2V (4s)` shot (`0/5`).
  - **2-Pass `vidstab` Stabilization Before RIFE:** On every `30fps` Flow Music segment, run `vidstabdetect=shakiness=8:accuracy=15` → `vidstabtransform=smoothing=15:optzoom=1:interpol=bicubic,unsharp=5:5:0.8:3:3:0.4` (using a relative `.trf` filename inside `cwd=WORK_DIR` on Windows) immediately before RIFE `30→24fps` interpolation.
  - **Beat-synced auto-cuts & strobe bursts:** On fast-BPM tracks (`~132 BPM`), Flow Music auto-cuts on 2-bar/4-bar boundaries (`~1.82s` / `~3.64s`) and injects beat-synced strobe/chromatic-blur transitions; triage with FFT + scene-cut detection and inset `0.15–0.25s` to extract clean singing windows.
  - Always prompt with **locked single-venue + exact wardrobe/lighting** (*"locked inside the single lounge venue, no daytime cuts, no outdoor scenes"*) to prevent random outdoor cutaways.
  - Prefer native `flowmusic.app` singing takes over post-hoc synthetic lip-sync (`Sync.so` / `MuseTalk`).

---

## 2. Take Ingestion & `SHOT_CATALOG.md`

For every downloaded `flowmusic.app` take (`video (N).mp4`):

1. **Exact FFT Audio Cross-Correlation:** Lock the exact millisecond offset against `characters/AshE/media/<track>.m4a` (`8 kHz` mono float32 PCM via `ffmpeg` + `numpy.fft.rfft`).
2. **Shot Boundary & Contact Sheet:**
   - Detect cuts: `ffmpeg -v info -i <take.mp4> -vf "select='gt(scene,0.22)',showinfo" -f null -`
   - Generate a timestamped contact sheet (`fps=0.5,scale=320:180,drawtext=...,tile=...`) to inspect every shot.
3. **Unique Segment IDs (`SHOT_CATALOG.md`):** Assign persistent IDs (`V2-01`, `V3-01`, `P01`, `B01`) with `ID | Clip Time | Song Time | Shot | Verdict / Notes`.
4. **Artifact Inspection & Boundary Insets:**
   - Use `4fps` micro-strips (`-ss <t> -t 2.5 -vf "fps=4,..."`) to pinpoint direction flips, door glitches, or `<1s` cutaways.
   - Inset multi-shot FlowMusic cuts by **`0.15–0.30s`** inside the shot to eliminate 1-frame wipe/splice bleeds.

---

## 3. Frame-Accurate Assembly & RIFE GPU Smoothing

- **Filtergraph Trimming:** Always use `trim=start=<s0>:end=<s1>,setpts=PTS-STARTPTS` inside `-vf` (never `-ss`/`-t` as output options on stretched clips, which caps duration short).
- **24fps Integer-Frame Accounting:** Render every segment with `-r 24 -frames:v <n_frames> -video_track_timescale 24000` and `validate_timeline()` assertions for `0.000s` sync drift and zero back-to-back jump cuts.
- **RIFE GPU Interpolation (`C:\Tools\rife\rife-ncnn-vulkan.exe`, `rife-v4.6`):**
  - Run RIFE on **stretched clips (`dur > avail * 1.15`)** AND **`30fps` source clips** (such as `60s` `flowmusic.app` takes) for smooth `30→24fps` resampling.
  - **Critical:** Omit `fps=24` from the pre-RIFE extraction filtergraph so native `30fps` frames flow directly into `rife-ncnn-vulkan.exe -n <n_frames> -m rife-v4.6`.
  - Cache rendered segments in `work_v*/` (`if out_seg.exists(): return out_seg`) for ~15-second iterative rebuilds.

---

## 4. Supporter Scroll Epilogue

- Render a **single-column** Pillow (`PIL`) scroll beside an inset still (e.g., `next_week_hotel_still.webp`) so names actually scroll cleanly.
- Insert a `~360px` blank vertical spacer before **Extra Special Thanks — Our GMs** so all earlier names clear the top of the frame and the scroll **stops cleanly on just the GMs**, then fade in the signoff underneath.
- Score with the opening instrumental bars of the track crossfaded (`acrossfade=d=3.0`) and faded out.
- **Opt-Out Check:** Confirm player/GM preferences regarding AI-assisted media before finalizing credits.

---

## 5. Publishing & Discord Delivery

- **Full-Length MV Encode:** `-c:v libx264 -preset slow -crf 24 -pix_fmt yuv420p -c:a aac -b:a 128k -movflags +faststart` (`~20–35 MB` preserves rain, bokeh, and dermal circuits far better than `<10 MB`).
- **Release & Book:** Upload to `character-media-v1` with the `ashe_` prefix and wire `<video controls poster="...">` into `characters/AshE/chapters/mefeed.qmd`.
- **Discord Inline Embed:** Paste the **bare** GitHub Pages `.mp4` URL on its own line (never a masked `[text](url)` link, which suppresses Discord's in-app video player).
