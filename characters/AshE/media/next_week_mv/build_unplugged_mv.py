"""Assemble AshE — Next Week (Unplugged) v8 music video (178.90s, frame-accurate sync, 100% pure-native)."""

from pathlib import Path
import subprocess

ROOT = Path(r"c:\GitHub\sr6-core\characters\AshE\media")
CLIPS_DIR = ROOT / "next_week_mv"
AUDIO_PATH = ROOT / "next_week.m4a"
OUT_PATH = ROOT / "next_week_unplugged_mv_v12.mp4"
WORK_DIR = CLIPS_DIR / "work_v11"
RIFE_EXE = Path(r"C:\Tools\rife\rife-ncnn-vulkan.exe")
RIFE_MODEL = Path(r"C:\Tools\rife\rife-v4.6")
HOTEL_STILL = ROOT.parent / "images" / "next_week_hotel_still.webp"
WORK_DIR.mkdir(parents=True, exist_ok=True)

FPS = 24
SYNC_OFFSETS = {
    "broll/aisling_synced_45s.mp4": 0.000,
    "broll/etain_synced.mp4": 36.640,
    "broll/etain_synced_v2.mp4": 105.000,
    "broll/aisling_synced_v2.mp4": 115.000,
}

# (t_start, t_end, rel_path, src_start, src_end, camera_group, is_synced, fx, label)
TIMELINE = [
    (0.00, 6.00, "broll/b11_rain_window.mp4", 0.0, None, "rain_window", False, "", "intro_rain_title"),
    (6.00, 13.42, "broll/etain_synced.mp4", 0.0, 5.50, "v3_01_door", False, "", "intro_v3_01_door"),
    (13.42, 19.20, "broll/aisling_synced_45s.mp4", 13.42, 19.20, "v2_03_aisling", True, "", "v1_v2_03_sync"),
    (19.20, 28.84, "broll/b05_chaos.mp4", 0.0, None, "b_chaos", False, "", "v1_b05_chaos"),
    (28.84, 34.50, "broll/aisling_synced_45s.mp4", 28.84, 34.50, "v2_05_aisling", True, "", "v1_v2_05_sync"),
    (34.50, 38.50, "01_wide_stage_a.mp4", 0.0, None, "p01_wide", False, "", "c1_p01_wide"),
    (38.50, 42.30, "broll/b07_hotel_bread.mp4", 0.0, None, "b07_hotel", False, "", "c1_b07_hotel"),
    (42.30, 45.80, "broll/aisling_synced_45s.mp4", 42.30, 45.80, "v2_08_aisling", True, "", "c1_v2_08_sync"),
    (45.80, 49.00, "broll/etain_synced_v2.mp4", 26.50, 29.70, "v4_05_window", False, "", "c1_v4_05_window"),
    (49.00, 52.50, "07_table_pod_a.mp4", 0.0, None, "p07_pod", False, "", "c1_p07_pod"),
    (52.50, 56.50, "broll/b14_edison_haze.mp4", 0.0, None, "b14_edison", False, "", "c1_b14_edison"),
    (56.50, 62.14, "broll/b01_segfault.mp4", 0.0, None, "b01_segfault", False, "", "v2_b01_segfault"),
    (62.14, 67.80, "broll/etain_synced.mp4", 25.50, 31.16, "v3_05_etain", True, "", "v2_v3_05_sync"),
    (67.80, 72.00, "10_tech_nook_b.mp4", 0.0, None, "p10_nook", False, "", "v2_p10_nook"),
    (72.00, 76.80, "broll/b02_mercy.mp4", 0.0, None, "b02_mercy", False, "", "v2_b02_mercy"),
    (76.80, 80.50, "broll/etain_synced_v2.mp4", 49.10, 52.80, "v4_09_candle", False, "", "v2_v4_09_candle"),
    (80.50, 85.00, "02_wide_stage_b.mp4", 0.0, None, "p02_wide", False, "", "c2_p02_wide"),
    (85.00, 89.50, "broll/b03_piper.mp4", 0.0, None, "b03_piper", False, "", "c2_b03_piper"),
    (89.50, 94.00, "broll/b10_hands_guitar_v2.mp4", 0.0, 4.50, "b10v2_guitar", False, "", "c2_b10v2_guitar"),
    (94.00, 100.00, "broll/b04_janie.mp4", 0.0, None, "b04_janie", False, "", "c2_b04_janie"),
    (100.00, 105.00, "09_tech_nook_a.mp4", 0.0, None, "p09_nook", False, "", "c2_p09_nook"),
    (105.00, 109.90, "broll/etain_synced_v2.mp4", 8.00, 12.40, "v4_02_alley", False, "", "br_v4_02_alley"),
    (109.90, 114.50, "08_table_pod_b.mp4", 0.0, None, "p08_nini", False, "", "br_p08_nini"),
    (114.50, 119.50, "broll/etain_synced.mp4", 18.10, 22.40, "v3_04_candle", False, "", "br_v3_04_candle"),
    (119.50, 122.85, "broll/b09b_hands_rhodes_alt.mp4", 0.0, 3.35, "b09b_rhodes", False, "", "br_b09b_rhodes"),
    (122.85, 128.00, "broll/aisling_synced_v2.mp4", 7.85, 13.00, "v5_02_aisling", True, "", "br_v5_02_sync"),
    (128.00, 130.55, "broll/b09_hands_rhodes.mp4", 0.0, 2.55, "b09_rhodes", False, "", "br_b09_rhodes"),
    (130.55, 137.25, "broll/aisling_synced_v2.mp4", 15.55, 22.25, "v5_03_aisling", True, "", "br_v5_03_sync"),
    (137.25, 144.10, "broll/etain_synced_v2.mp4", 32.25, 39.10, "v4_06_etain", True, "", "fc_v4_06_sync"),
    (144.10, 148.30, "broll/etain_synced_v2.mp4", 40.70, 43.10, "v4_07_candle", False, "", "fc_v4_07_candle"),
    (148.30, 153.65, "broll/etain_synced_v2.mp4", 20.20, 25.55, "v4_04_rhodes", False, "", "fc_v4_04_rhodes"),
    (153.65, 160.00, "broll/aisling_synced_v2.mp4", 38.65, 45.00, "v5_06_aisling", True, "", "fc_v5_06_sync"),
    (160.00, 165.00, "broll/etain_synced_v2.mp4", 43.50, 48.50, "v4_08_walk", False, "", "out_v4_08_walk"),
    (165.00, 171.50, "broll/etain_synced.mp4", 14.50, 18.00, "v3_03_kneel", False, "", "out_v3_03_kneel"),
    (171.50, 178.90, "broll/b08_candle_sill.mp4", 0.0, None, "b08_candle", False, "", "out_b08_candle"),
]


def validate_timeline() -> None:
    assert abs(TIMELINE[0][0] - 0.0) < 1e-6
    assert abs(TIMELINE[-1][1] - 178.90) < 1e-6
    for path, limit in [
        ("broll/b07_hotel_bread.mp4", 1),
        ("broll/b05_chaos.mp4", 1),
        ("08_table_pod_b.mp4", 1),
        ("broll/b03_piper.mp4", 1),
        ("01_wide_stage_a.mp4", 1),
        ("02_wide_stage_b.mp4", 1),
        ("07_table_pod_a.mp4", 1),
    ]:
        cnt = sum(1 for row in TIMELINE if row[2] == path)
        assert cnt <= limit, f"{path} used {cnt} times (max {limit})"
    for i, row in enumerate(TIMELINE):
        t_start, t_end, rel_path, src_start, src_end, cam, is_synced, _, label = row
        if is_synced:
            expected_t = SYNC_OFFSETS[rel_path] + src_start
            assert abs(t_start - expected_t) < 0.01, (
                f"Sync mismatch on {label}: t_start={t_start} vs expected {expected_t}"
            )
        if src_end is not None:
            assert src_end > src_start, f"Invalid src_end on {label}"
        if i > 0:
            assert abs(t_start - TIMELINE[i - 1][1]) < 1e-6, f"Gap at {label}"
            assert cam != TIMELINE[i - 1][5], f"Back-to-back camera_group {cam} at {label}"


def render_segment(idx: int, row: tuple) -> Path:
    t_start, t_end, rel_path, src_start, src_end, _, is_synced, fx, label = row
    f_start = round(t_start * FPS)
    f_end = round(t_end * FPS)
    n_frames = f_end - f_start
    dur = n_frames / FPS

    src = CLIPS_DIR / rel_path
    out_seg = WORK_DIR / f"seg_{idx:02d}_{label}.mp4"
    if out_seg.exists():
        return out_seg

    src_dur = float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(src)
    ], text=True).strip())

    vf_parts = []
    if src_start > 0 or src_end is not None:
        end_val = src_end if src_end is not None else src_dur
        vf_parts.append(f"trim=start={src_start:.3f}:end={end_val:.3f},setpts=PTS-STARTPTS")
    if fx == "zoom_pan":
        vf_parts.append("scale=1510:850,crop=1280:720:(iw-1280)/2:(ih-720)/2")
    else:
        vf_parts.append("scale=1280:720:force_original_aspect_ratio=decrease")
        vf_parts.append("pad=1280:720:(ow-iw)/2:(oh-ih)/2")

    vf_parts.append(f"fps={FPS}")

    if fx == "reverse":
        vf_parts.append("reverse")

    avail = max(0.1, (src_end if src_end is not None else src_dur) - src_start)
    use_rife = (
        RIFE_EXE.exists()
        and (rel_path == "broll/etain_synced_v2.mp4" or ((not is_synced) and (dur > avail * 1.15)))
    )

    if use_rife:
        # Remove fps=24 from pre-RIFE extraction so native 30fps V4 frames flow cleanly into RIFE
        pre_vf = [p for p in vf_parts if not p.startswith("fps=")]
        rife_in = WORK_DIR / f"rife_in_{idx:02d}"
        rife_out = WORK_DIR / f"rife_out_{idx:02d}"
        rife_in.mkdir(parents=True, exist_ok=True)
        rife_out.mkdir(parents=True, exist_ok=True)
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", str(src),
            "-an", "-vf", ",".join(pre_vf), str(rife_in / "%08d.png"),
        ], check=True)
        subprocess.run([
            str(RIFE_EXE), "-i", str(rife_in), "-o", str(rife_out),
            "-n", str(n_frames), "-m", str(RIFE_MODEL),
        ], check=True)
        post_vf = []
        if idx == 0:
            post_vf.append("fade=t=in:st=0:d=1.2")
            post_vf.append(
                "drawtext=fontfile='C\\:/Windows/Fonts/georgia.ttf':text='AshE — Next Week (Unplugged)'"
                ":fontcolor=white@0.92:fontsize=40:x=(w-text_w)/2:y=h-90"
                ":shadowcolor=black@0.75:shadowx=2:shadowy=2:enable='between(t,0.8,5.5)'"
            )
        if idx == len(TIMELINE) - 1:
            post_vf.append(f"fade=t=out:st={max(0.0, dur - 3.5):.2f}:d=3.5")
        post_vf.append("format=yuv420p")
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-framerate", str(FPS),
            "-i", str(rife_out / "%08d.png"),
            "-vf", ",".join(post_vf),
            "-r", str(FPS), "-frames:v", str(n_frames), "-video_track_timescale", "24000",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            str(out_seg),
        ], check=True)
        return out_seg

    if not is_synced and dur > avail:
        pts_mult = dur / avail
        vf_parts.append(f"setpts={pts_mult:.4f}*PTS")

    if idx == 0:
        vf_parts.append("fade=t=in:st=0:d=1.2")
        vf_parts.append(
            "drawtext=fontfile='C\\:/Windows/Fonts/georgia.ttf':text='AshE — Next Week (Unplugged)'"
            ":fontcolor=white@0.92:fontsize=40:x=(w-text_w)/2:y=h-90"
            ":shadowcolor=black@0.75:shadowx=2:shadowy=2:enable='between(t,0.8,5.5)'"
        )
    if idx == len(TIMELINE) - 1:
        vf_parts.append(f"fade=t=out:st={max(0.0, dur - 3.5):.2f}:d=3.5")

    vf_parts.append("tpad=stop_mode=clone:stop_duration=0.2")
    vf_parts.append("format=yuv420p")

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-i", str(src),
        "-an",
        "-vf", ",".join(vf_parts),
        "-r", str(FPS),
        "-frames:v", str(n_frames),
        "-video_track_timescale", "24000",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        str(out_seg),
    ]
    subprocess.run(cmd, check=True)
    return out_seg


def main() -> None:
    validate_timeline()
    print(f"Timeline validated: {len(TIMELINE)} segments, exact 24fps frame sync, 0 jump-cuts.")
    seg_files = [render_segment(i, row) for i, row in enumerate(TIMELINE)]

    epilogue_vid, epilogue_aud = build_supporter_epilogue()

    concat_txt = WORK_DIR / "concat.txt"
    concat_txt.write_text(
        "\n".join(f"file '{p.as_posix()}'" for p in [*seg_files, epilogue_vid]),
        encoding="utf-8",
    )

    raw_video = WORK_DIR / "video_only.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-c", "copy", str(raw_video),
    ], check=True)

    full_audio = WORK_DIR / "full_audio.m4a"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(AUDIO_PATH), "-i", str(epilogue_aud),
        "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1[a]",
        "-map", "[a]", "-c:a", "aac", "-b:a", "192k",
        str(full_audio),
    ], check=True)

    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(raw_video),
        "-i", str(full_audio),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-c:a", "copy",
        "-movflags", "+faststart",
        "-shortest",
        str(OUT_PATH),
    ], check=True)
    print(f"Built {OUT_PATH}")


def build_supporter_epilogue() -> tuple[Path, Path]:
    from PIL import Image, ImageDraw, ImageFont

    dur = 16.50
    n_frames = round(dur * FPS)
    ep_dir = WORK_DIR / "epilogue_frames"
    ep_dir.mkdir(parents=True, exist_ok=True)
    ep_vid = WORK_DIR / "seg_99_epilogue.mp4"
    ep_aud = WORK_DIR / "epilogue_audio.wav"

    f_title = ImageFont.truetype(r"C:\Windows\Fonts\georgiab.ttf", 22)
    f_sub = ImageFont.truetype(r"C:\Windows\Fonts\georgiai.ttf", 18)
    f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\georgiab.ttf", 21)
    f_body = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 18)
    f_sign = ImageFont.truetype(r"C:\Windows\Fonts\georgiai.ttf", 21)

    still = Image.open(HOTEL_STILL).convert("RGB")
    still.thumbnail((500, 500))
    sw, sh = still.size
    sx, sy = 48, (720 - sh) // 2

    scroll_lines = [
        ("FOR EVERYBODY WHO WALKED OUT OF THE RAIN", f_title, (248, 250, 252), 34),
        ("Thank you to our Embers & MeFeed Family", f_sub, (203, 213, 225), 52),
        ("MeFeed & ShadowSEA", f_hdr, (192, 132, 252), 34),
        *[
            (h, f_body, (226, 232, 240), 26)
            for h in [
                "@SegFault_Puyallup", "@Piper_Underground", "@ChaOS",
                "@M0dem", "@Rout3r", "@Janie_9thWard",
                "@FOX_Idoru_honmono", "@R0cksY", "@r31k0",
                "@BrynneT_Fixer", "@Cleo_KP", "@4Gurds_Pharma",
                "@NiNi_GoldenDragon", "@Bast_Atelier", "@Cello_Lian",
                "@Jax_Redmond", "@Velvet_Rain", "@Ouro_ATL", "@Venn_ATL",
            ]
        ],
        ("", f_body, (0, 0, 0), 24),
        ("Co-Runners & Table", f_hdr, (125, 211, 252), 34),
        *[
            (h, f_body, (226, 232, 240), 26)
            for h in [
                "ArrogantNinja", "Bast", "Connor2847", "Fire Wraith",
                "Hibiki54", "Inirlan", "Jolthead", "Mithral",
                "OliK", "Reggie", "Silicon Mage", "Snowcrash", "Wyntr",
            ]
        ],
        ("", f_body, (0, 0, 0), 360),
        ("Extra Special Thanks — Our GMs", f_hdr, (252, 211, 77), 38),
        ("JaGator", f_body, (254, 243, 199), 28),
        ("Kira_Capalu", f_body, (254, 243, 199), 28),
        ("Medtec28", f_body, (254, 243, 199), 28),
    ]

    gm_y_in_block = sum(sp for _, _, _, sp in scroll_lines[:-4])
    start_y = 740
    stop_y = 220 - gm_y_in_block  # stops with ONLY GMs centered in the right column
    scroll_end_t = 11.0

    cx = 910
    for f_idx in range(n_frames):
        t = f_idx / FPS
        frame = Image.new("RGB", (1280, 720), (11, 14, 20))
        frame.paste(still, (sx, sy))
        draw = ImageDraw.Draw(frame)
        draw.rectangle([sx - 2, sy - 2, sx + sw + 1, sy + sh + 1], outline=(100, 116, 139), width=2)

        prog = min(1.0, t / scroll_end_t)
        cur_y = start_y + (stop_y - start_y) * prog
        y = cur_y
        for text, font, color, sp in scroll_lines:
            if text and -40 <= y <= 740:
                draw.text((cx, y), text, font=font, fill=color, anchor="ma")
            y += sp

        if t >= 11.4:
            alpha = min(1.0, (t - 11.4) / 1.4)
            c_sign = tuple(int(11 + (v - 11) * alpha) for v in (216, 180, 254))
            draw.text((cx, 395), "Stay bright, keep the static weird.  — Ash & E", font=f_sign, fill=c_sign, anchor="ma")

        if t < 1.0:
            fade = t / 1.0
            frame = Image.eval(frame, lambda p: int(p * fade))
        elif t > dur - 2.0:
            fade = max(0.0, (dur - t) / 2.0)
            frame = Image.eval(frame, lambda p: int(p * fade))

        frame.save(ep_dir / f"{f_idx + 1:08d}.png")

    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-framerate", str(FPS),
        "-i", str(ep_dir / "%08d.png"),
        "-r", str(FPS), "-frames:v", str(n_frames), "-video_track_timescale", "24000",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        str(ep_vid),
    ], check=True)

    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(AUDIO_PATH), "-i", str(AUDIO_PATH),
        "-filter_complex",
        "[0:a]atrim=0:8.5,asetpts=PTS-STARTPTS[a0];"
        "[1:a]atrim=0:11.0,asetpts=PTS-STARTPTS[a1];"
        "[a0][a1]acrossfade=d=3.0:c1=tri:c2=tri,afade=t=in:st=0:d=0.8,afade=t=out:st=13.5:d=3.0[a]",
        "-map", "[a]", "-t", f"{dur:.2f}",
        str(ep_aud),
    ], check=True)
    return ep_vid, ep_aud


if __name__ == "__main__":
    main()
