"""CLI dispatch handlers for `uv run sr6 media ...`."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def handle_media_command(args: argparse.Namespace) -> None:
    sub = getattr(args, "subcommand", None)
    if sub == "song-prep":
        from sr6core.media.song_prep import prep_song_package

        res = prep_song_package(
            Path(args.package),
            generate=args.generate,
            model=args.model,
            out_dir=Path(args.out_dir),
        )
        print(f"[OK] Song package validated -> {res['bundle_path']}")
        if res.get("generated_audio"):
            print(f"[OK] Generated audio -> {res['generated_audio']}")

    elif sub == "master-song":
        from sr6core.media.master_audio import master_song

        res = master_song(
            audio_path=Path(args.audio),
            char_id=args.char,
            pkg_path=Path(args.pkg) if args.pkg else None,
            title=args.title,
            album=args.album,
            preset=args.preset,
            cover_path=Path(args.cover) if args.cover else None,
            stems=args.stems,
            publish=args.publish,
            slug=args.slug,
            force_preset=getattr(args, "force_preset", False),
        )
        print(f"[OK] Mastered & tagged (2081) -> {res['output_m4a']}")
        print(f"     Embed: {res['embed_html']}")
        if res.get("stems_dir"):
            print(f"     Stems: {res['stems_dir']}")
        if res.get("published_asset"):
            print(f"     Published: {res['published_asset']}")

    elif sub == "triage":
        from sr6core.media.triage import triage_takes

        res = triage_takes(
            master_audio=Path(args.master_audio),
            takes_dir=Path(args.takes_dir),
            scene_thresh=args.scene_thresh,
            inset=args.inset,
            use_whisper=args.whisper,
            out_dir=Path(args.out_dir) if args.out_dir else None,
        )
        print(f"[OK] Triaged {len(res['reports'])} take(s)")
        print(f"     Catalog : {res['catalog_path']}")
        print(f"     Timeline: {res['timeline_path']}")

    elif sub == "build-mv":
        from sr6core.media.mv_builder import build_mv

        res = build_mv(
            timeline_path=Path(args.timeline),
            promo=args.promo,
            publish=args.publish,
            force=args.force,
            validate_only=args.validate_only,
            promo_captions=Path(args.promo_captions) if args.promo_captions else None,
        )
        if args.validate_only:
            print(f"[OK] Timeline valid: {res['clips']} clips, {res['duration']:.3f}s")
        else:
            print(f"[OK] Built MV -> {res['output_mp4']}")
            if res.get("promo_mp4"):
                print(f"     Promo: {res['promo_mp4']}")
            if res.get("published_asset"):
                print(f"     Published: {res['published_asset']}")

    elif sub == "lyrics-sync":
        from sr6core.media.lyrics_sync import sync_lyrics

        res = sync_lyrics(
            audio_path=Path(args.audio),
            lyrics_path=Path(args.lyrics) if args.lyrics else None,
            out_stem=Path(args.out_stem) if args.out_stem else None,
            model_size=args.model,
            max_duration=args.max_dur,
            emit_ass=args.ass,
            ass_path=Path(args.ass_out) if args.ass_out else None,
            vtt_karaoke=args.vtt_karaoke,
            save_json=args.json,
            from_json=Path(args.from_json) if args.from_json else None,
            title=args.title,
            initial_prompt=args.prompt,
        )
        print(f"[OK] Synced {res['cues']} cues (last end {res['last_cue_end_s']:.3f}s / {res['duration_s']:.3f}s)")
        print(f"     VTT: {res['vtt_path']}")
        print(f"     SRT: {res['srt_path']}")
        if res.get("ass_path"):
            print(f"     ASS: {res['ass_path']}")
        if res.get("json_path"):
            print(f"     JSON: {res['json_path']}")

    elif sub == "visual":
        from sr6core.media.models import VisualShotSpec
        from sr6core.media.visual import generate_visual_asset, run_visual_batch

        if args.batch:
            results = run_visual_batch(args.char, Path(args.batch), concurrency=args.concurrency)
            print(json.dumps(results, indent=2))
        else:
            if not args.prompt or not args.out:
                raise ValueError("--prompt and --out are required unless --batch is provided.")
            refs = [r.strip() for r in (args.refs or "").split(",") if r.strip()]
            shot = VisualShotSpec(
                prompt=args.prompt,
                refs=refs,
                video=args.video,
                first_frame=args.first_frame,
                last_frame=args.last_frame,
                aspect=args.aspect,
                res=args.res,
                duration=args.duration,
                out=args.out,
            )
            res = generate_visual_asset(args.char, shot)
            print(f"[OK] Generated {res['mode']} -> {res['output']}")
    elif sub == "repaint":
        from sr6core.media.repaint import run_repaint

        res = run_repaint(
            audio_path=Path(args.audio),
            spans=args.span,
            caption=args.caption,
            out_path=Path(args.out),
            lyrics_path=Path(args.lyrics) if args.lyrics else None,
            phonetic_subs=args.phonetic_subs,
            bpm=args.bpm,
            key_scale=args.key,
            vocal_language=args.vocal_language,
            ref_window=args.ref_window,
            checkpoint=args.checkpoint,
            steps=args.steps,
            cfg=args.cfg,
            shift=args.shift,
            repaint_mode=args.repaint_mode,
            repaint_strength=args.repaint_strength,
            crossfade_ms=args.crossfade_ms,
            match_rms=not args.no_match_rms,
            seeds=args.seeds,
            vocal_only=args.vocal_only,
            acestep_dir=Path(args.acestep_dir) if args.acestep_dir else None,
        )
        if res["mode"] == "audition":
            print(f"[OK] Generated {len(res['candidates'])} repaint candidate(s) -> {res['candidates_dir']}")
            for cand in res["candidates"]:
                print(f"     {cand}")
        else:
            print(f"[OK] Repainted & spliced {len(res['spans'])} span(s) -> {res['output']}")
    else:
        raise ValueError("Specify a media subcommand: song-prep, master-song, triage, build-mv, lyrics-sync, visual, repaint")
