# Overpass EP Stinger — Shot Catalog & Production Plan

## 1. Audio Anchor & Target Spec

- **Master Track:** `characters/AshE/media/overpass.m4a` (`153.771s`)
- **Stinger Audio Bed:** `characters/AshE/media/overpass_mv/master_audio.m4a` (`48.533s`)
- **FFT Sync Offset:** `master_audio.m4a` starts at **`34.957s`** in `overpass.m4a` (covering Pre-Chorus `"Three, two— Go!"`, Chorus, and Instrumental Break).
- **Target Cut:** `~52–54s` (`48.53s` stinger window + `~4s` animated title outro/fade) at `24fps` (`1280×720`, `-video_track_timescale 24000`, `-crf 24`).
- **Unified Visual Bible:** Photorealistic live-action 35mm cinema on a rain-slicked neon Seattle highway overpass at night, locked to **Très Chic (R2)** motorsport-couture techwear and motorized glowing inline skate rigs (zero 3D/CGI animation, zero indoor/convenience-store cutaways, zero watermarks).

---

## 2. Existing Asset Inventory

| ID | File | Duration | Verdict | Notes |
| :--- | :--- | :---: | :--- | :--- |
| **`B01`** | `rep_A.mp4` | `4.00s` | **KEEP** | Photorealistic wide side-by-side skating in canonical Très Chic R2 outfits. Stretch to `~5.5s` via RIFE (`rife-v4.6`). |
| **`B02`** | `rep_B.mp4` | `4.00s` | **KEEP** | Photorealistic low-angle close-up of glowing pastel-indigo & solar-gold motorized skates splashing through neon puddles. Stretch to `~6.0s` via RIFE (`rife-v4.6`). |
| — | `source_45s.mp4`, `keep_01..04.mp4` | `48.46s` / `5–7s` | **RETIRE** | Stylized 3D/CGI Aisling, convenience store cutaway, baked-in FlowMusic bottom-left watermark. |
| — | `rep_C.mp4`, `ashe_highway_skates.mp4` | `4.00s` / `12.0s` | **RETIRE** | Photorealistic, but wrong wardrobe (cream knit sweater + slate vest instead of Très Chic R2). |
| — | `rep_D_finale.mp4` | `7.92s` | **RETIRE** | Wrong character models. |
| — | `endcard.png` | Static | **RETIRE** | Replace with animated `B05` motion backdrop + clean `"INDIGO & GOLD"` title fade. |

---

## 3. New Takes Needed (Prompt Kit)

### A. `flowmusic.app` — Native Lip-Synced Singing

Upload/select the single-performer ingredient and paste the locked prompt for `0:35–1:24` of *Overpass*:

1. **`V1` — Aisling Lead Singing (`45–60s` covering `0:35–1:24`)**
   - **Ingredient:** `characters/AshE/images/ref_aisling_skater.webp`
   - **Prompt:**
     > Photorealistic live-action 35mm cinema at night on a rain-slicked neon Seattle highway overpass. Aisling (mixed Irish-Japanese young woman, bright copper-ginger hair in two bouncy pigtails with dark ribbons, cinnamon freckles, pale amber-gold eyes, tapered elven ears) wearing her pearl-white and matte-charcoal Très Chic motorsport-couture moto-jacket with glowing pastel-indigo LED piping and neck/hand dermal circuit traces. She is singing passionately into camera while skating/gliding along the wet neon-lit overpass, rain mist and bokeh city lights behind her. Locked to this single rainy night-overpass exterior: no 3D/CGI animation, no daytime, no indoor or convenience-store cutaways.

2. **`V2` — Étaín Duet Singing (`45–60s` covering `0:35–1:24`)**
   - **Ingredient:** `characters/AshE/images/ref_etain_skater.webp`
   - **Prompt:**
     > Photorealistic live-action 35mm cinema at night on a rain-slicked neon Seattle highway overpass. Étaín (mixed Irish-Japanese young woman, deep auburn-copper hair in a neat half-up crown braid, cinnamon freckles, pale amber-gold eyes, tapered elven ears) wearing her tailored asymmetrical matte-charcoal and ivory Très Chic sleeveless racer vest-coat over a dark mock-neck with crisp glowing solar-gold LED piping and temple/neck/hand dermal circuit traces. She is singing her duet lines with composed intensity while skating/gliding along the wet neon-lit overpass, rain mist and bokeh city lights behind her. Locked to this single rainy night-overpass exterior: no 3D/CGI animation, no daytime, no indoor or convenience-store cutaways.

### B. Google Flow (`flow.google.com`) — Photorealistic B-Roll & Finale

Upload `ref_aisling_skater.webp`, `ref_etain_skater.webp`, and `ashe_neon_overpass_skates.webp` to project **Uploads / Images** (`<= 3` ingredients per shot; never `/character`):

3. **`B03` — Twin Glance & Carve (replaces `rep_C.mp4`)**
   - **Ingredients:** `ref_aisling_skater.webp`, `ref_etain_skater.webp`, `ashe_neon_overpass_skates.webp`
   - **Prompt:**
     > Photorealistic live-action 35mm tracking two-shot at night on a rain-slicked neon Seattle highway overpass. Aisling (copper pigtails, pearl-white/charcoal jacket with glowing pastel-indigo LED piping) and Étaín (auburn crown braid, asymmetrical charcoal/ivory racer vest-coat with glowing solar-gold LED piping) carve side-by-side at high speed on motorized glowing inline skates, exchanging a triumphant grin as wet-asphalt reflections and neon signs streak past.

4. **`B04` — Wardrobe-Locked VTOL Gunship Flyover**
   - **Ingredients:** `ref_aisling_skater.webp`, `ref_etain_skater.webp`, `ashe_neon_overpass_skates.webp`
   - **Prompt:**
     > Photorealistic live-action 35mm wide low-angle cinematic tracking shot at night on a rain-slicked neon Seattle highway overpass. Aisling and Étaín in their Très Chic motorsport-couture suits (pastel-indigo and solar-gold LED piping, glowing motorized inline skates) accelerate down the wet overpass as a massive twin-rotor Shadowrun VTOL gunship descends through the rain behind them with blazing searchlights and downdraft water spray.

5. **`B05` — Animated Finale / Title Backdrop (replaces static `endcard.png`)**
   - **Ingredient:** `ashe_neon_overpass_skates.webp` (Image-to-Video)
   - **Prompt:**
     > Smooth cinematic slow-motion push-in and rain-spray motion pass. Both twins carve forward side-by-side on the rain-slicked neon Seattle overpass with glowing pastel-indigo and solar-gold wheel trails kicking up mist, preserving clean dark wet-asphalt negative space at the bottom of the frame for a title overlay.

---

## 4. Post-Generation Assembly Checklist

Once the new `.mp4` files are placed in `characters/AshE/media/overpass_mv/`:
1. Run FFT audio cross-correlation (`8 kHz` mono PCM + `numpy.fft.rfft`) on `V1` and `V2` against `overpass.m4a`, detect scene boundaries (`gt(scene,0.22)`), generate contact sheets, and log clean segments with `0.15–0.30s` boundary insets here.
2. Build `characters/AshE/media/overpass_mv/build_overpass_mv.py` following `build_unplugged_mv.py` (`FPS = 24`, `-video_track_timescale 24000`, `trim=start:end,setpts=PTS-STARTPTS`, `rife-ncnn-vulkan.exe` `rife-v4.6` on stretched B-roll and `30fps` FlowMusic takes, watermark-free framing, `validate_timeline()` assertions, animated `"INDIGO & GOLD"` title fade over `B05`, cached `work/` segments).
3. Encode final `overpass_mv.mp4` at `-c:v libx264 -preset slow -crf 24 -pix_fmt yuv420p -c:a aac -b:a 128k -movflags +faststart`, inspect contact sheet, upload `ashe_overpass_mv.mp4` to GitHub Release `character-media-v1`, and update `characters/AshE/chapters/mefeed.qmd` if duration changes.
