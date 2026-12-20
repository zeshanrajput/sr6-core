"""Assemble AshE — Nemawashi (根回し) Music Video v5 (200.375s, Whisper-synced, 27 UNIQUE Google Flow clips + Supporter Scroll)."""

from pathlib import Path
import shutil
import subprocess

ROOT = Path(r"c:\GitHub\sr6-core\characters\AshE\media")
MV_DIR = ROOT / "nemawashi_mv"
AUDIO_PATH = ROOT / "nemawashi.m4a"
OUT_PATH = ROOT / "nemawashi_mv.mp4"
COVER_STILL = Path(r"c:\GitHub\sr6-core\characters\AshE\images\nemawashi_cover.webp")
WORK_DIR = MV_DIR / "work_v5"
RIFE_EXE = Path(r"C:\Tools\rife\rife-ncnn-vulkan.exe")
RIFE_MODEL = Path(r"C:\Tools\rife\rife-v4.6")
WORK_DIR.mkdir(parents=True, exist_ok=True)

FPS = 24
SONG_DUR = 183.875

# Exact Whisper-locked 27 UNIQUE Google Flow clips (0 reuse, >=3.5s floor)
# (t_start, t_end, rel_path, src_start, src_end, camera_group, fx, label)
TIMELINE = [
    (0.00, 7.90, "broll/B13.mp4", 0.00, 7.90, "b13_aerial_intro", "fade=t=in:st=0:d=0.6", "01_b13_aerial_intro"),
    (7.90, 14.90, "broll/B03.mp4", 0.50, 7.50, "b03_karaoke_v1a", "", "02_b03_karaoke_v1a"),
    (14.90, 21.85, "broll/B04.mp4", 0.80, 7.75, "b04_crew_v1b", "", "03_b04_crew_v1b"),
    (21.85, 26.35, "broll/B05.mp4", 0.50, 5.00, "b05_skates_pre1a", "", "04_b05_skates_pre1a"),
    (26.35, 30.35, "broll/B22.mp4", 1.00, 5.00, "b22_rain_puddle", "", "05_b22_rain_puddle"),
    (30.35, 36.45, "broll/B06_v1.mp4", 0.50, 6.60, "b06_bike_pre1b", "", "06_b06_bike_pre1b"),
    (36.45, 43.45, "broll/B16.mp4", 0.00, 7.00, "b16_etain_ch1a_sing", "", "07_b16_etain_ch1a_sing"),
    (43.45, 50.95, "broll/B07.mp4", 0.25, 7.75, "b07_street_ch1b", "", "08_b07_street_ch1b"),
    (50.95, 57.90, "broll/B28.mp4", 0.50, 7.45, "b28_harajuku_ch1c", "", "09_b28_harajuku_ch1c"),
    (57.90, 62.90, "broll/B24.mp4", 1.00, 6.00, "b24_silk_macro_v2a", "", "10_b24_silk_macro_v2a"),
    (62.90, 67.40, "broll/B09.mp4", 3.50, 8.00, "b09_shiko_obi_v2a", "", "11_b09_shiko_obi_v2a"),
    (67.40, 72.40, "broll/B18.mp4", 2.00, 7.00, "b18_etain_ema_v2b", "", "12_b18_etain_ema_v2b"),
    (72.40, 79.50, "broll/B17.mp4", 0.40, 7.50, "b17_skates_pre2a", "", "13_b17_skates_pre2a"),
    (79.50, 86.70, "broll/B21.mp4", 0.40, 7.60, "b21_shiko_steam_pre2b", "", "14_b21_shiko_steam_pre2b"),
    (86.70, 90.50, "broll/B19.mp4", 0.00, 3.80, "b19_omikuji_clean", "", "15_b19_omikuji_clean"),
    (90.50, 94.10, "broll/B02.mp4", 2.20, 5.80, "b02_twins_laugh", "", "16_b02_twins_laugh"),
    (94.10, 101.50, "broll/B30.mp4", 0.30, 7.70, "b30_night_market", "", "17_b30_night_market"),
    (101.50, 108.50, "broll/B10.mp4", 0.50, 7.50, "b10_etain_reveal", "", "18_b10_etain_reveal"),
    (108.50, 113.00, "broll/B25.mp4", 0.50, 5.00, "b25_tea_pour_br", "", "19_b25_tea_pour_br"),
    (113.00, 116.50, "broll/B08.mp4", 0.00, 3.50, "b08_mic_no_tamb", "", "20_b08_mic_no_tamb"),
    (116.50, 123.50, "broll/B11.mp4", 0.50, 7.50, "b11_teahouse_hero", "", "21_b11_teahouse_hero"),
    (123.50, 133.00, "broll/B23.mp4", 0.00, 8.00, "b23_shamisen_glide", "", "22_b23_shamisen_glide"),
    (133.00, 143.00, "broll/B14.mp4", 0.00, 8.00, "b14_shamisen_petals", "", "23_b14_shamisen_petals"),
    (143.00, 152.85, "broll/B29.mp4", 0.00, 8.00, "b29_matsuri_sparklers", "", "24_b29_matsuri_sparklers"),
    (152.85, 160.00, "broll/B20.mp4", 0.00, 7.15, "b20_shrine_duet_sing", "", "25_b20_shrine_duet_sing"),
    (160.00, 172.00, "broll/B15.mp4", 0.00, 8.00, "b15_shrine_mist_outro", "", "26_b15_shrine_mist_outro"),
    (172.00, 183.875, "broll/B12.mp4", 0.00, 8.00, "b12_torii_walkoff", "fade=t=out:st=9.4:d=2.475", "27_b12_torii_walkoff"),
]


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def get_duration(path: Path) -> float:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(res.stdout.strip())


def validate_timeline() -> None:
    assert abs(TIMELINE[0][0] - 0.0) < 1e-6, "Timeline must start at 0.0"
    assert abs(TIMELINE[-1][1] - SONG_DUR) < 1e-6, f"Timeline must end at {SONG_DUR}"
    seen_files: set[str] = set()
    for i, row in enumerate(TIMELINE):
        t_start, t_end, rel_path, src_start, src_end, cam, _, label = row
        assert rel_path not in seen_files, f"Duplicate clip reuse: {rel_path} at {label}"
        seen_files.add(rel_path)
        assert (t_end - t_start) >= 3.5 - 1e-6, f"Segment {label} shorter than 3.5s ({t_end - t_start:.2f}s)"
        src_path = MV_DIR / rel_path
        assert src_path.exists(), f"Missing source file: {src_path}"
        dur = get_duration(src_path)
        assert src_end > src_start, f"Invalid src_end on {label}"
        assert src_end <= dur + 1e-3, f"src_end={src_end} exceeds duration={dur:.3f} on {label}"
        if i > 0:
            assert abs(t_start - TIMELINE[i - 1][1]) < 1e-6, f"Gap at {label}"
            assert cam != TIMELINE[i - 1][5], f"Back-to-back camera_group {cam} at {label}"
    print(f"Timeline v5 validated: {len(TIMELINE)} UNIQUE clips (0 reuse, >=3.5s floor), 0.000 -> {SONG_DUR:.3f}s.")


def render_segment(idx: int, row: tuple) -> Path:
    t_start, t_end, rel_path, src_start, src_end, _, fx, label = row
    n_frames = round(t_end * FPS) - round(t_start * FPS)
    dur = n_frames / FPS
    out_seg = WORK_DIR / f"seg_{idx:02d}_{label}.mp4"
    if out_seg.exists():
        print(f"  [cached] {out_seg.name}")
        return out_seg

    src = MV_DIR / rel_path
    avail = src_end - src_start
    use_rife = RIFE_EXE.exists() and (dur > avail * 1.05)
    trim_chain = f"trim=start={src_start}:end={src_end},setpts=PTS-STARTPTS"
    print(f"  [{'RIFE' if use_rife else 'FFMP'}] {out_seg.name} ({dur:.3f}s, {n_frames}f)")

    if use_rife:
        raw_dir = WORK_DIR / f"rife_in_{idx:02d}"
        out_dir = WORK_DIR / f"rife_out_{idx:02d}"
        shutil.rmtree(raw_dir, ignore_errors=True)
        shutil.rmtree(out_dir, ignore_errors=True)
        raw_dir.mkdir(parents=True, exist_ok=True)
        out_dir.mkdir(parents=True, exist_ok=True)
        run([
            "ffmpeg", "-y", "-v", "error", "-i", str(src),
            "-vf", f"{trim_chain},scale=1280:720:flags=lanczos,setsar=1",
            "-fps_mode", "passthrough", str(raw_dir / "frame_%06d.png"),
        ])
        run([
            str(RIFE_EXE),
            "-i", str(raw_dir), "-o", str(out_dir),
            "-n", str(n_frames), "-m", str(RIFE_MODEL),
        ])
        post_vf = f"{fx},setsar=1" if fx else "setsar=1"
        run([
            "ffmpeg", "-y", "-v", "error",
            "-framerate", str(FPS), "-i", str(out_dir / "%08d.png"),
            "-vf", post_vf,
            "-frames:v", str(n_frames), "-r", str(FPS),
            "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-video_track_timescale", "24000", "-an", str(out_seg),
        ])
        shutil.rmtree(raw_dir, ignore_errors=True)
        shutil.rmtree(out_dir, ignore_errors=True)
    else:
        vf = f"{trim_chain},scale=1280:720:flags=lanczos,setsar=1"
        if fx:
            vf += f",{fx}"
        run([
            "ffmpeg", "-y", "-v", "error", "-i", str(src),
            "-vf", vf,
            "-frames:v", str(n_frames), "-r", str(FPS),
            "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-video_track_timescale", "24000", "-an", str(out_seg),
        ])
    return out_seg


def build_supporter_epilogue() -> tuple[Path, Path]:
    from PIL import Image, ImageDraw, ImageFont

    dur = 14.80
    n_frames = round(dur * FPS)
    ep_dir = WORK_DIR / "epilogue_frames"
    ep_dir.mkdir(parents=True, exist_ok=True)
    ep_vid = WORK_DIR / "seg_99_epilogue.mp4"
    ep_aud = WORK_DIR / "epilogue_audio.wav"

    f_title = ImageFont.truetype(r"C:\Windows\Fonts\georgiab.ttf", 21)
    f_sub = ImageFont.truetype(r"C:\Windows\Fonts\georgiai.ttf", 17)
    f_hdr = ImageFont.truetype(r"C:\Windows\Fonts\georgiab.ttf", 21)
    f_body = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 18)
    f_sign = ImageFont.truetype(r"C:\Windows\Fonts\georgiai.ttf", 21)

    still = Image.open(COVER_STILL).convert("RGB")
    still.thumbnail((500, 500))
    sw, sh = still.size
    sx, sy = 48, (720 - sh) // 2

    scroll_lines = [
        ("FOR EVERYBODY WHO TENDED THE ROOTS", f_title, (248, 250, 252), 34),
        ("Thank you to our Embers, Neo-Tokyo & MeFeed Family", f_sub, (203, 213, 225), 52),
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
                "@Hoshizora_Silk", "@HarajukuStitch_NT", "@Satomi_T",
            ]
        ],
        ("", f_body, (0, 0, 0), 24),
        ("Friends & Contacts", f_hdr, (251, 146, 60), 34),
        *[
            (h, f_body, (226, 232, 240), 25)
            for h in [
                "Shiko", "Ueda Masanori", "River People",
                "Ni Ni Xiaolu", "Teddy Chin", "Ayane Misutoraru",
                "M0dem & Rout3r", "Piper & SegFault", "Cleo · Reiko · 4Gurds",
                "Mokara Jones", "Dixie El-Aminar", "Ayanda \"Shieldbearer\" Mahlangu",
                "Ebon Abinashor", "Miss Sidewinder", "Piotr Krolik",
                "Jolene Price", "Donovan Pyke", "Governor Corrine Potter",
                "Kringle Kris & Krampus",
            ]
        ],
        ("", f_body, (0, 0, 0), 24),
        ("Co-Runners & Table", f_hdr, (125, 211, 252), 34),
        *[
            (h, f_body, (226, 232, 240), 26)
            for h in [
                "ArrogantNinja", "Bast", "Connor2847", "Fire Wraith",
                "Hibiki54", "Inirlan", "Jolthead", "Mithral",
                "OliK", "Reggie", "runnerblank", "Silicon Mage",
                "Snowcrash", "Wyntr",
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
    stop_y = 220 - gm_y_in_block
    scroll_end_t = 9.5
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

        if t >= 9.9:
            alpha = min(1.0, (t - 9.9) / 1.2)
            c_sign = tuple(int(11 + (v - 11) * alpha) for v in (216, 180, 254))
            draw.text((cx, 395), "Stay bright, keep the static weird.  — Ash & E", font=f_sign, fill=c_sign, anchor="ma")

        if t < 1.0:
            fade = t / 1.0
            frame = Image.eval(frame, lambda p: int(p * fade))
        elif t > dur - 2.0:
            fade = max(0.0, (dur - t) / 2.0)
            frame = Image.eval(frame, lambda p: int(p * fade))

        frame.save(ep_dir / f"{f_idx + 1:08d}.png")

    run([
        "ffmpeg", "-y", "-v", "error", "-framerate", str(FPS),
        "-i", str(ep_dir / "%08d.png"),
        "-r", str(FPS), "-frames:v", str(n_frames), "-video_track_timescale", "24000",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-an", str(ep_vid),
    ])
    shutil.rmtree(ep_dir, ignore_errors=True)

    run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(AUDIO_PATH),
        "-af", "atrim=123.40:138.20,asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.6,afade=t=out:st=12.3:d=2.5",
        str(ep_aud),
    ])
    return ep_vid, ep_aud


def main() -> None:
    validate_timeline()
    segments = [render_segment(i, row) for i, row in enumerate(TIMELINE, start=1)]
    ep_vid, ep_aud = build_supporter_epilogue()

    concat_list = WORK_DIR / "concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{seg.as_posix()}'" for seg in [*segments, ep_vid]),
        encoding="utf-8",
    )

    full_audio = WORK_DIR / "full_audio.m4a"
    run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(AUDIO_PATH), "-i", str(ep_aud),
        "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1[a]",
        "-map", "[a]", "-c:a", "aac", "-b:a", "128k",
        str(full_audio),
    ])

    print(f"Muxing final MV v5 -> {OUT_PATH} ...")
    run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_list),
        "-i", str(full_audio),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "slow", "-crf", "24", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart", "-shortest",
        str(OUT_PATH),
    ])
    print(f"DONE: {OUT_PATH} ({OUT_PATH.stat().st_size / (1024 * 1024):.2f} MB)")


if __name__ == "__main__":
    main()
