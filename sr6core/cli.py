"""
Command-Line Interface for SR6 Core Master Project.
Supports non-interactive script subcommands, ecosystem sync-all, and interactive console menu interface.
"""

import os
import sys
import argparse
from sr6core.rules.db import RulesDB
from sr6core.character.manager import CharacterManager
from sr6core.dataset_compiler import compile_commlink_datasets, get_dataset_info, find_latest_commlink_jar
from sr6core.character.audit import deep_audit_character
from sr6core.rules.advancement import search_catalog, purchase_item_for_character
from sr6core.publishing.enricher import expand_quarto_shortcodes


def _add_lint_arguments(parser: argparse.ArgumentParser, default_tier: int | None = None):
    """Registers unified prose-lint options across lint, story lint, and evaluate commands."""
    parser.add_argument("target", type=str, help="Path to chapter markdown/qmd file or directory")
    parser.add_argument("--window", type=int, default=3, help="Cross-chapter echo lookback window (default: 3)")
    parser.add_argument("--tier", type=int, choices=[1, 2, 3], default=default_tier, help="Chapter tier benchmark (auto-inferred from voice_spec.md when omitted)")
    parser.add_argument("--char", type=str, default=None, help="Character ID context for voice_spec calibration (auto-inferred from path when omitted)")
    parser.add_argument("--compact", action="store_true", help="Output compact token-lean diagnostics")
    parser.add_argument("--fast", action="store_true", help="Skip external markdownlint-cli subprocess for sub-second scans")
    parser.add_argument("--include-interludes", action="store_true", help="Include I0*.md interludes during directory scans")


def _execute_lint_command(args: argparse.Namespace):
    """Runs single-file or directory anthology linting with unified formatting."""
    from sr6core.narrative.linter import (
        analyze_prose,
        analyze_directory,
        print_prose_report,
        print_directory_report,
    )
    window = getattr(args, "window", 3)
    tier = getattr(args, "tier", None)
    char_id = getattr(args, "char", None)
    compact = getattr(args, "compact", False)
    fast = getattr(args, "fast", False)
    include_interludes = getattr(args, "include_interludes", False)

    if os.path.isdir(args.target):
        summary, err = analyze_directory(
            args.target,
            window=window,
            tier=tier,
            char_id=char_id,
            skip_markdownlint=fast,
            include_interludes=include_interludes,
        )
        if err:
            print(f"[Error] {err}")
        else:
            print_directory_report(summary, compact=compact)
    else:
        res, err = analyze_prose(
            args.target,
            window=window,
            tier=tier,
            char_id=char_id,
            skip_markdownlint=fast,
        )
        if err:
            print(f"[Error] {err}")
        else:
            print_prose_report(res, compact=compact)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="SR6 Core Master Project & Portfolio Manager CLI")
    subparsers = parser.add_subparsers(dest="command", help="Sub-command to execute")

    # -------------------------------------------------------------
    # 1. VERB: build (Primary single-source build pipeline)
    # -------------------------------------------------------------
    build_parser = subparsers.add_parser("build", aliases=["sync-all"], help="Rebuild master YAMLs, sync purchases, run audits, and export PDF/Roll20/CommLink6 sheets")
    build_parser.add_argument("--rebuild-yaml", action="store_true", default=True, help="Recompile master YAML files completely from Markdown Trio (default: True)")
    build_parser.add_argument("--skip-rebuild-yaml", action="store_false", dest="rebuild_yaml", help="Skip recompiling master YAML files")

    subparsers.add_parser("site-data", help="Compile pre-rendered JSON bundles and static assets for the Astro web portfolio")
    sd_p = subparsers._name_parser_map["site-data"]
    sd_p.add_argument("--rewrite-release-audio", action="store_true", help="Rewrite <audio src='...mp3'> tags in rendered HTML to GitHub Release URLs")
    sd_p.add_argument("--site-dir", type=str, default="_site", help="Rendered static site directory (default: _site)")
    sd_p.add_argument("--assets-json", type=str, default=None, help="Optional path to JSON from `gh release view narrative-audio-v1 --json assets`")
    sd_p.add_argument("--dry-run-markdown", action="store_true", help="Verify audio URL resolution against markdown sources")
    sd_p.add_argument("--strict", action="store_true", help="Exit non-zero if any local MP3 fails to resolve")

    # -------------------------------------------------------------
    # 2. VERB: char (Character portfolio management)
    # -------------------------------------------------------------
    char_parser = subparsers.add_parser("char", aliases=["characters"], help="Manage character portfolios (reiko, velvet, venn)")
    char_sub = char_parser.add_subparsers(dest="subcommand", help="Action to perform")
    char_sub.add_parser("list", help="List all configured character portfolios")
    show_parser = char_sub.add_parser("show", help="Show character dossier summary and pools")
    show_parser.add_argument("char_id", type=str, help="Character ID (reiko, velvet, venn)")
    sync_parser = char_sub.add_parser("sync", help="Recompile character master YAML from Markdown Trio")
    sync_parser.add_argument("char_id", type=str, nargs="?", help="Character ID (or omit to sync all)")
    audit_parser = char_sub.add_parser("audit", help="Audit character creation compliance")
    audit_parser.add_argument("char_id", type=str, nargs="?", help="Character ID (reiko, velvet, venn)")
    sheet_parser = char_sub.add_parser("sheet", help="Export official fillable PDF character sheet")
    sheet_parser.add_argument("char_id", type=str, help="Character ID (reiko, velvet, venn)")
    sheet_parser.add_argument("--output", type=str, default=None, help="Custom output filepath")
    adv_parser = char_sub.add_parser("advance", help="Purchase gear/qualities for character")
    adv_parser.add_argument("char_id", type=str, help="Character ID")
    adv_parser.add_argument("item_ref", type=str, help="CommLink6 item reference ID")
    pressure_parser = char_sub.add_parser("pressure", help="Calculate deterministic resource pressure telemetry")
    pressure_parser.add_argument("char_id", type=str, help="Character ID (reiko, velvet, venn, AshE)")
    pressure_parser.add_argument("--json", action="store_true", help="Output as JSON")
    pressure_parser.add_argument("--yaml", action="store_true", help="Output as prompt-ready YAML")

    plan_parser = char_sub.add_parser("plan", help="Evaluate mechanical plan progress, runway, slot budgets, and performance deltas")
    plan_parser.add_argument("char_id", type=str, help="Character ID (e.g. AshE, velvet)")
    plan_parser.add_argument("--json", action="store_true", help="Output as JSON")

    promote_parser = char_sub.add_parser("promote", help="Promote a pending upgrade from mechanical_plan.md to character_purchases.qmd")
    promote_parser.add_argument("char_id", type=str, help="Character ID")
    promote_parser.add_argument("step_query", type=str, help="Upgrade name or step ID to promote")
    promote_parser.add_argument("--price", type=int, default=None, help="Override Karma/Nuyen cost")
    promote_parser.add_argument("--resource", type=str, choices=["Karma", "Nuyen"], default=None, help="Override resource type")
    promote_parser.add_argument("--notes", type=str, default=None, help="Optional purchase note")
    promote_parser.add_argument("--dry-run", action="store_true", help="Preview without modifying files")

    # top-level pressure convenience command
    p_cmd = subparsers.add_parser("pressure", help="Calculate deterministic resource pressure telemetry for a character")
    p_cmd.add_argument("char_id", type=str, help="Character ID (reiko, velvet, venn)")
    p_cmd.add_argument("--json", action="store_true", help="Output as JSON")
    p_cmd.add_argument("--yaml", action="store_true", help="Output as prompt-ready YAML")

    # -------------------------------------------------------------
    # 3. VERB: rules (Rules lookup, cards, cheatsheets, query)
    # -------------------------------------------------------------
    rules_parser = subparsers.add_parser("rules", help="Rules lookup, cards, cheatsheets, and query")
    rules_sub = rules_parser.add_subparsers(dest="subcommand", help="Rules action to perform")
    r_search = rules_sub.add_parser("search", help="Search the rules vault database")
    r_search.add_argument("query", type=str, help="Search query string")
    r_card = rules_sub.add_parser("card", help="Display item reference card")
    r_card.add_argument("target", type=str, nargs="+", help="Item category and name, or just item name")
    r_card.add_argument("--plain", action="store_true", help="Display card as plaintext")
    r_cheat = rules_sub.add_parser("cheat", help="Display tabletop rules cheatsheet")
    r_cheat.add_argument("topic", type=str, nargs="?", default=None, help="Cheatsheet topic (matrix, actions, monad, combat, metamagic)")
    r_sql = rules_sub.add_parser("sql", aliases=["query"], help="Execute read-only SQL query")
    r_sql.add_argument("sql", type=str, help="SQL query to execute")
    r_sql.add_argument("--compact", action="store_true", help="Output as Markdown table")
    r_sql.add_argument("--json", action="store_true", help="Output as JSON")
    r_sql.add_argument("--csv", action="store_true", help="Output as CSV")
    r_get = rules_sub.add_parser("get", help="Retrieve full rule markdown chunk by ID or topic directly from SQLite")
    r_get.add_argument("identifiers", type=str, nargs="+", help="Rule ID(s) or Topic name(s)")
    r_get.add_argument("--compact", action="store_true", help="Output clean Markdown without ASCII box art")
    r_list = rules_sub.add_parser("list", help="List and browse rules catalog items by category (echoes, streams, forms, metamagics, qualities, actions)")
    r_list.add_argument("category", type=str, choices=["echoes", "echo", "streams", "stream", "forms", "form", "complex_forms", "metamagics", "metamagic", "qualities", "quality", "actions", "action"], help="Category to browse")
    r_list.add_argument("--filter", "-f", dest="filter_q", type=str, default=None, help="Filter results by keyword")
    r_list.add_argument("--json", action="store_true", help="Output results as JSON")
    r_schema = rules_sub.add_parser("schema", help="Inspect database schema")
    r_schema.add_argument("table", nargs="?", default=None, help="Table name to inspect")
    r_schema.add_argument("--compact", action="store_true", help="Output as clean Markdown table")

    # -------------------------------------------------------------
    # 4. VERB: story (Prose linting, continuity, narration)
    # -------------------------------------------------------------
    story_parser = subparsers.add_parser("story", help="Narrative prose linting, continuity, and audio narration")
    story_sub = story_parser.add_subparsers(dest="subcommand", help="Story action to perform")
    s_lint = story_sub.add_parser("lint", help="Lint chapter prose or directory for style, ellipses, and AI buzzwords")
    _add_lint_arguments(s_lint)
    s_cont = story_sub.add_parser("continuity", help="Run campaign timeline & story continuity audit")
    s_cont.add_argument("repo_path", type=str, help="Repository directory path")
    s_narrate = story_sub.add_parser("narrate", help="Generate or manage TTS audio narration")
    s_narrate.add_argument("target", type=str, nargs="?", default=".", help="Path to chapter file, directory, or audio file")
    s_narrate.add_argument("--char", type=str, default=None, help="Character identifier")
    s_narrate.add_argument("--retag", action="store_true", help="Update ID3 metadata tags without regenerating")
    s_narrate.add_argument("--list", action="store_true", help="List narrative audio files")
    s_narrate.add_argument("--voice", type=str, default="af_heart", help="Kokoro voice model")
    s_narrate.add_argument("--pacing", type=str, choices=["tight", "balanced", "spacious"], default="balanced", help="Pacing profile")
    s_sync = story_sub.add_parser("sync", help="Synchronize narrative chapters across _quarto.yml, index.qmd, and story_continuity.md")
    s_sync.add_argument("target", type=str, nargs="?", default=".", help="Character ID or directory path (e.g. velvet, characters/velvet, or .)")
    s_packet = story_sub.add_parser("packet", help="Compile a clean-room JIT creative packet for a character chapter/beat")
    s_packet.add_argument("char_id", type=str, help="Character ID (e.g. reiko, velvet, venn)")
    s_packet.add_argument("chapter_file", type=str, help="Path to target chapter markdown file")
    s_packet.add_argument("--beat", type=int, default=None, help="Target beat number to isolate")
    s_packet.add_argument("--callbacks", type=str, default=None, help="Comma-separated callback chapter numbers (e.g. 33,34)")
    s_packet.add_argument("--items", type=str, default=None, help="Comma-separated canonical SR6 items/rules to attach")
    s_packet.add_argument("--mission", type=str, default=None, help="Tabletop mission code or title from ref_missions (e.g. 'CMP 2083-02') to attach mission backdrop")
    s_packet.add_argument("--output", "-o", type=str, default=None, help="Write compiled packet to disk instead of printing full content to stdout")
    s_prep = story_sub.add_parser("prep-audio", help="Scan chapter prose for contextual heteronyms and unmapped proper nouns before Kokoro TTS")
    s_prep.add_argument("target", type=str, help="Path to chapter markdown/qmd file")

    s_fin = story_sub.add_parser("finalize", help="Run Stage 7 end-to-end (lint -> prep-audio -> narrate -> release upload -> sync -> build)")
    s_fin.add_argument("target", type=str, help="Path to chapter markdown/qmd file")
    s_fin.add_argument("--char", type=str, default=None, help="Character ID (auto-inferred from path if omitted)")
    s_fin.add_argument("--voice", type=str, default="af_heart", help="Kokoro voice model")
    s_fin.add_argument("--pacing", type=str, choices=["tight", "balanced", "spacious"], default="balanced", help="Pacing profile")
    s_fin.add_argument("--skip-upload", action="store_true", help="Skip GitHub Release upload")
    s_fin.add_argument("--dry-run", action="store_true", help="Run lint and prep-audio gates only")

    s_mf = story_sub.add_parser("mefeed-add", help="Insert a reverse-chronological post into chapters/mefeed.qmd")
    s_mf.add_argument("--char", required=True, type=str, help="Character ID (e.g. AshE)")
    s_mf.add_argument("--title", required=True, type=str, help="Post heading title")
    s_mf.add_argument("--date", type=str, default=None, help="In-universe or OOC date label")
    s_mf.add_argument("--mission", type=str, default=None, help="Mission tag (e.g. Post-SRM 2081-10)")
    s_mf.add_argument("--posted-by", type=str, default=None, help="Author handle for byline blockquote (e.g. @AshE_Official)")
    s_mf.add_argument("--meta", type=str, default=None, help="Italic metadata/hashtags after byline (e.g. 'Seattle Local Grid · #StudioHours')")
    s_mf.add_argument("--image", type=str, default=None, help="Relative WebP image src (e.g. ../images/still.webp)")
    s_mf.add_argument("--image-alt", type=str, default=None, help="Alt text for --image (defaults to post title)")
    s_mf.add_argument("--image-width", type=str, default=None, help="Optional image width attribute (e.g. 85%%, 55%%, 600px)")
    s_mf.add_argument("--audio", type=str, default=None, help="Relative audio src (e.g. ../media/track.m4a)")
    s_mf.add_argument("--video", type=str, default=None, help="Relative video src (e.g. ../media/track_mv.mp4)")
    s_mf.add_argument("--poster", type=str, default=None, help="Relative WebP poster src (e.g. ../images/cover.webp)")
    s_mf.add_argument("--captions", type=str, default=None, help="Relative WebVTT captions src (e.g. ../media/track_mv.vtt)")
    s_mf.add_argument("--body", type=str, default="", help="Post body text")
    s_mf.add_argument("--body-file", type=str, default=None, help="Read multi-line Markdown/HTML post body from a UTF-8 file")
    s_mf.add_argument("--dry-run", action="store_true", help="Preview inserted block without writing")

    story_sync_parser = subparsers.add_parser("story-sync", help="Synchronize narrative chapters across _quarto.yml, index.qmd, and story_continuity.md")
    story_sync_parser.add_argument("target", type=str, nargs="?", default=".", help="Character ID or directory path (e.g. velvet, characters/velvet, or .)")

    # Standalone shortcut subcommands for backward compatibility:
    search_parser = subparsers.add_parser("search", help="Search the rules vault database")
    search_parser.add_argument("query", type=str, help="Search query string")

    card_parser = subparsers.add_parser("card", help="Display item reference card")
    card_parser.add_argument("target", type=str, nargs="+", help="Item category and name, or just item name")
    card_parser.add_argument("--plain", action="store_true", help="Display card as plaintext")

    rule_parser = subparsers.add_parser("rule", aliases=["get"], help="Retrieve full rule markdown chunk by ID or topic directly from SQLite")
    rule_parser.add_argument("identifiers", type=str, nargs="+", help="Rule ID(s) or Topic name(s)")
    rule_parser.add_argument("--compact", action="store_true", help="Output clean Markdown without ASCII box art")

    list_parser = subparsers.add_parser("list", help="List and browse rules catalog items by category (echoes, streams, forms, metamagics, qualities, actions)")
    list_parser.add_argument("category", type=str, choices=["echoes", "echo", "streams", "stream", "forms", "form", "complex_forms", "metamagics", "metamagic", "qualities", "quality", "actions", "action"], help="Category to browse")
    list_parser.add_argument("--filter", "-f", dest="filter_q", type=str, default=None, help="Filter results by keyword")
    list_parser.add_argument("--json", action="store_true", help="Output results as JSON")

    contacts_parser = subparsers.add_parser("contacts", aliases=["contact"], help="Search and browse SRM canonical and character contacts by type, region, and ratings")
    contacts_parser.add_argument("query", nargs="?", default=None, help="Optional search text (name, job, uses, or description)")
    contacts_parser.add_argument("--type", "-t", dest="contact_type", default=None, help="Filter by contact type/archetype (e.g. Matrix, Street, Corporate, Magic, Criminal)")
    contacts_parser.add_argument("--region", "-r", dest="region", default=None, help="Filter by region (e.g. SEA, Seattle, NOLA, AMS, HK, KY, DW, GEN)")
    contacts_parser.add_argument("--char", "-c", dest="char_id", default=None, help="Scope search to a specific character's roster (reiko, velvet, venn)")
    contacts_parser.add_argument("--min-conn", type=int, default=None, help="Minimum Connection rating")
    contacts_parser.add_argument("--min-loy", type=int, default=None, help="Minimum Loyalty rating")
    contacts_parser.add_argument("--json", action="store_true", help="Output results in JSON format")

    # match subcommand
    match_parser = subparsers.add_parser("match", help="Match an announced mission against all character rosters")
    match_parser.add_argument("query", type=str, help="Mission code or title (e.g. 2081-14, 'Death of a Fixer', 'CMP 2083-05')")
    match_parser.add_argument("--chars", "-c", type=str, default=None, help="Comma-separated character IDs to check (default: all)")
    match_parser.add_argument("--json", action="store_true", help="Output results in JSON format")

    # missions subcommand
    missions_parser = subparsers.add_parser("missions", aliases=["mission"], help="Manage SRM missions registry, audits, runway, and search")
    missions_sub = missions_parser.add_subparsers(dest="subcommand", help="Missions subcommands")

    m_list = missions_sub.add_parser("list", help="List canonical SRM missions")
    m_list.add_argument("--season", "-s", type=str, default=None, help="Filter by season (2081, 2083, GEN)")
    m_list.add_argument("--arc", "-a", type=str, default=None, help="Filter by arc")
    m_list.add_argument("--json", action="store_true", help="Output in JSON format")

    m_avail = missions_sub.add_parser("available", help="List unplayed missions for a character across 2081 and 2083")
    m_avail.add_argument("char_id", type=str, help="Character ID (reiko, velvet, venn)")
    m_avail.add_argument("--json", action="store_true", help="Output in JSON format")

    m_run = missions_sub.add_parser("runway", help="Calculate career runway, projected karma/nuyen, and plan feasibility")
    m_run.add_argument("char_id", type=str, help="Character ID (reiko, velvet, venn)")
    m_run.add_argument("--json", action="store_true", help="Output in JSON format")

    m_aud = missions_sub.add_parser("audit", help="Audit character log for duplicate missions and 2-SRM rent cadence")
    m_aud.add_argument("char_id", nargs="?", default=None, help="Character ID (or all characters if omitted)")
    m_aud.add_argument("--json", action="store_true", help="Output in JSON format")

    m_ingest = missions_sub.add_parser("ingest", help="Extract and ingest all mission ebook text into SQLite database")
    m_ingest.add_argument("--force", action="store_true", help="Force re-extraction of already ingested files")

    m_search = missions_sub.add_parser("search", help="Full-text search across mission briefs and text in database")
    m_search.add_argument("query", type=str, help="Search text query")
    m_search.add_argument("--limit", type=int, default=10, help="Max results (default: 10)")

    m_get = missions_sub.add_parser("get", help="Retrieve mission record and synopsis by ID or code")
    m_get.add_argument("id", type=str, help="Mission ID or code")
    m_get.add_argument("--json", action="store_true", help="Output in JSON format")

    lint_parser = subparsers.add_parser("lint", help="Lint Quarto chapter prose or narrative directory")
    _add_lint_arguments(lint_parser)

    cont_parser = subparsers.add_parser("continuity", help="Run campaign timeline & story continuity audit")
    cont_parser.add_argument("repo_path", type=str, help="Repository directory path")

    narrate_parser = subparsers.add_parser("narrate", help="Generate or manage TTS audio narration")
    narrate_parser.add_argument("target", type=str, nargs="?", default=".", help="Path to chapter file, directory, or audio file")
    narrate_parser.add_argument("--char", type=str, default=None, help="Character identifier")
    narrate_parser.add_argument("--retag", action="store_true", help="Update ID3 metadata tags")
    narrate_parser.add_argument("--list", action="store_true", help="List narrative audio files")
    narrate_parser.add_argument("--voice", type=str, default="af_heart", help="Kokoro voice model")
    narrate_parser.add_argument("--pacing", type=str, choices=["tight", "balanced", "spacious"], default="balanced", help="Pacing profile")

    export_parser = subparsers.add_parser("export", help="Export character to Fillable PDF, Roll20 JSON, CommLink 6 XML, or derived JSON bundle")
    export_parser.add_argument("char_id", type=str, help="Character ID (reiko, velvet, venn)")
    export_parser.add_argument("--format", type=str, choices=["pdf", "fillable_pdf", "roll20", "roll20_json", "commlink", "xml", "mobile_json"], default="pdf", help="Export format (pdf, roll20, commlink, mobile_json)")
    export_parser.add_argument("--output", "-o", type=str, default=None, help="Custom output filepath")

    # transcribe subcommand
    trans_parser = subparsers.add_parser("transcribe", help="Transcribe tabletop session audio using faster-whisper on CUDA")
    trans_parser.add_argument("target", type=str, help="Path to audio file (mp3, wav, m4a)")
    trans_parser.add_argument("--model", type=str, default="small.en", help="Whisper model (tiny.en, base.en, small.en, medium.en, distil-large-v3)")
    trans_parser.add_argument("--device", type=str, choices=["cuda", "cpu"], default=None, help="Compute device (default: auto-detect CUDA)")
    trans_parser.add_argument("--char", type=str, default=None, help="Character portfolio ID")
    trans_parser.add_argument("--title", type=str, default=None, help="Session title")
    trans_parser.add_argument("--output", type=str, default=None, help="Output directory for transcript.md and transcript.json")

    # session subcommand
    session_parser = subparsers.add_parser("session", help="Manage tabletop game sessions, audio recordings, and transcription")
    session_sub = session_parser.add_subparsers(dest="subcommand", help="Session action")
    s_trans = session_sub.add_parser("transcribe", help="Transcribe session recording")
    s_trans.add_argument("target", type=str, help="Path to audio file")
    s_trans.add_argument("--model", type=str, default="small.en", help="Whisper model (tiny.en, base.en, small.en, medium.en, distil-large-v3)")
    s_trans.add_argument("--device", type=str, choices=["cuda", "cpu"], default=None, help="Compute device")
    s_trans.add_argument("--char", type=str, default=None, help="Character portfolio ID")
    s_trans.add_argument("--title", type=str, default=None, help="Session title")
    s_trans.add_argument("--output", type=str, default=None, help="Output directory")

    s_down = session_sub.add_parser("download", help="Download stream audio from URL via yt-dlp")
    s_down.add_argument("url", type=str, help="Stream URL (YouTube, Twitch, Discord, etc.)")
    s_down.add_argument("--output", "-o", type=str, default=".", help="Output directory")
    s_down.add_argument("--name", type=str, default=None, help="Filename stem")

    s_ingest = session_sub.add_parser("ingest", help="Extract audio from video/audio and transcribe into character session folder")
    s_ingest.add_argument("target", type=str, help="Path to session video (.mkv/.mp4) or audio file")
    s_ingest.add_argument("--char", required=True, type=str, help="Character portfolio ID")
    s_ingest.add_argument("--mission", required=True, type=str, help="Mission / session folder ID (e.g. SRM_2081-19)")
    s_ingest.add_argument("--title", type=str, default=None, help="Session title")
    s_ingest.add_argument("--model", type=str, default="small.en", help="Whisper model (default: small.en)")
    s_ingest.add_argument("--device", type=str, choices=["cuda", "cpu"], default=None, help="Compute device")

    s_audit = session_sub.add_parser("audit-rolls", help="Audit Roll20 session chat log rolls and chat-spam hygiene against exported sheets")
    s_audit.add_argument("char_id", type=str, help="Character ID (e.g. AshE, velvet)")
    s_audit.add_argument("chat_log", type=str, help="Path to roll20_chat_log.md")
    s_audit.add_argument("--json", action="store_true", help="Output as JSON")

    s_log = session_sub.add_parser("log", help="Append a canonical mission entry to character_log.qmd with duplicate guard and 2-SRM rent detection")
    s_log.add_argument("char_id", type=str, help="Character ID")
    s_log.add_argument("--mission", required=True, type=str, help="Mission code (e.g. SRM 2081-23)")
    s_log.add_argument("--karma", required=True, type=int, help="Karma awarded")
    s_log.add_argument("--nuyen", required=True, type=int, help="Nuyen awarded")
    s_log.add_argument("--date", type=str, default=None, help="Session date (YYYY-MM-DD)")
    s_log.add_argument("--gm", type=str, default=None, help="GM handle/name")
    s_log.add_argument("--difficulty", type=str, default="Veteran", help="Difficulty tier (default: Veteran)")
    s_log.add_argument("--rep", type=int, default=None, help="Reputation delta")
    s_log.add_argument("--gm-credit", action="store_true", help="Mark entry as GM Credit")
    s_log.add_argument("--favors", type=str, default=None, help="Comma-separated contact favors (e.g. 'Brynne Taggart:+2')")
    s_log.add_argument("--notes", type=str, default=None, help="Short session summary")
    s_log.add_argument("--allow-replay", action="store_true", help="Allow logging an already-recorded mission code")
    s_log.add_argument("--dry-run", action="store_true", help="Preview entry without modifying character_log.qmd")

    # db subcommand
    db_parser = subparsers.add_parser("db", help="Manage rules database & CommLink6 dataset imports")
    db_sub = db_parser.add_subparsers(dest="subcommand", help="Database action to perform")
    import_parser = db_sub.add_parser("import-commlink", help="Extract and index CommLink6 JAR XML datasets")
    import_parser.add_argument("--jar", type=str, help="Path to CommLink6 JAR file (optional)")
    db_sub.add_parser("compile-vault", help="Re-index Shadowrun Rules Vault markdown files into SQLite")
    db_sub.add_parser("embed-vault", help="Precompute local 384-d dense vector embeddings for all SQLite vault rules into vec_rules / rule_embeddings")
    db_sub.add_parser("info", help="Display rules database status and CommLink6 dataset statistics")

    # db query / sql subcommand
    query_parser = db_sub.add_parser("query", aliases=["sql"], help="Execute a read-only SQL query against ~/.sr6/rules_index.db")
    query_parser.add_argument("sql", type=str, help="SQL SELECT query to execute")
    query_parser.add_argument("--json", action="store_true", help="Output results as JSON")
    query_parser.add_argument("--csv", action="store_true", help="Output results as CSV")
    query_parser.add_argument("--compact", action="store_true", help="Output as clean Markdown table")

    # db schema subcommand
    schema_parser = db_sub.add_parser("schema", help="Inspect database schema and column definitions")
    schema_parser.add_argument("table", nargs="?", default=None, help="Table name to inspect (or omit to list all tables)")
    schema_parser.add_argument("--compact", action="store_true", help="Output as clean Markdown table")

    # rag subcommand
    rag_parser = subparsers.add_parser("rag", help="Query or search rules using the RAG subsystem")
    rag_sub = rag_parser.add_subparsers(dest="subcommand", help="RAG action to perform")
    rag_query_parser = rag_sub.add_parser("query", help="Query rules AI reference assistant")
    rag_query_parser.add_argument("prompt", type=str, help="Rules question / prompt")
    rag_query_parser.add_argument("--no-ai", action="store_true", help="Retrieve context only without AI response")
    rag_query_parser.add_argument("--provider", type=str, choices=["gemini", "llama"], default="gemini", help="LLM Provider (gemini or llama)")
    rag_query_parser.add_argument("--model", type=str, default="gemini-flash-latest", help="Model choice (gemini-flash-latest, gemma-2-9b-it)")
    rag_query_parser.add_argument("--url", type=str, default=None, help="Local llama.cpp URL")
    rag_query_parser.add_argument("--char", type=str, default=None, help="Active character dossier context ID (reiko, velvet, venn)")
    rag_query_parser.add_argument("--effort", type=str, choices=["high", "medium", "low"], default=None, help="Thinking effort level")
    rag_query_parser.add_argument("--semantic", action="store_true", help="Enable local dense vector embedding search + RRF hybrid ranking")
    rag_query_parser.add_argument("--compact", action="store_true", help="Output clean Markdown without ASCII box art")

    rag_search_parser = rag_sub.add_parser("search", help="Perform FTS rules search with authority ranking")
    rag_search_parser.add_argument("query", type=str, help="Search terms")
    rag_search_parser.add_argument("--semantic", action="store_true", help="Enable local dense vector embedding search + RRF hybrid ranking")
    rag_search_parser.add_argument("--compact", action="store_true", help="Output clean Markdown without ASCII box art")

    rag_get_parser = rag_sub.add_parser("get", help="Retrieve full rule markdown chunk by ID or topic directly from SQLite")
    rag_get_parser.add_argument("identifiers", type=str, nargs="+", help="Rule ID(s) (e.g. BS-005, HnS-0205) or Topic name(s)")
    rag_get_parser.add_argument("--compact", action="store_true", help="Output clean Markdown without ASCII box art")

    # source subcommand
    source_parser = subparsers.add_parser("source", help="Search raw sourcebook text in converted_md/ using short book codes")
    source_parser.add_argument("book", type=str, help="Book acronym or code (e.g. 6wc, bs, crb, hns, dc, fs, sw, cn, pp)")
    source_parser.add_argument("query", type=str, help="Item name, heading, or keyword to search for")
    source_parser.add_argument("--context", type=int, default=12, help="Lines of context before and after matches (default: 12)")
    source_parser.add_argument("--json", action="store_true", help="Output results as JSON")
    source_parser.add_argument("--compact", action="store_true", help="Output clean Markdown table/block")

    # calc subcommand
    calc_parser = subparsers.add_parser("calc", help="Cyberlimb and augmentation cost, capacity, and essence calculator")
    calc_sub = calc_parser.add_subparsers(dest="subcommand", help="Calculation mode")

    c_limb = calc_sub.add_parser("limb", help="Calculate cyberlimb capacity, enhancements, and final costs")
    c_limb.add_argument("--limb", type=str, default="cyberarm", choices=["cyberarm", "arm", "cyberleg", "leg", "cybertorso", "torso", "cyberskull", "skull"], help="Limb type")
    c_limb.add_argument("--obvious", action="store_true", help="Obvious cyberlimb (defaults to Synthetic)")
    c_limb.add_argument("--grade", type=str, default="standard", choices=["standard", "used", "alphaware", "alpha", "betaware", "beta", "deltaware", "delta"], help="Cyberware grade")
    c_limb.add_argument("--adapsin", action="store_true", help="Apply Adapsin 10% post-grade Essence reduction")
    c_limb.add_argument("--agi", type=int, default=0, help="Agility enhancement rating (0-4)")
    c_limb.add_argument("--str", type=int, default=0, help="Strength enhancement rating (0-4)")
    c_limb.add_argument("--armor", type=int, default=0, help="Armor enhancement rating (0-4)")
    c_limb.add_argument("--bulk", type=int, default=0, help="Bulk Modification rating (0-4, adds capacity)")

    c_ware = calc_sub.add_parser("ware", help="Calculate general cyberware/bioware grade scaling and Adapsin interaction")
    c_ware.add_argument("name", type=str, help="Augmentation name")
    c_ware.add_argument("--cost", type=int, required=True, help="Base Nuyen cost")
    c_ware.add_argument("--essence", type=float, required=True, help="Base Essence cost")
    c_ware.add_argument("--grade", type=str, default="standard", choices=["standard", "used", "alphaware", "alpha", "betaware", "beta", "deltaware", "delta"], help="Augmentation grade")
    c_ware.add_argument("--bioware", action="store_true", help="Item is Bioware (Adapsin discount is exempt)")
    c_ware.add_argument("--adapsin", action="store_true", help="Apply Adapsin therapy discount if eligible")

    c_eff = calc_sub.add_parser("efficiency", aliases=["eff", "tek"], help="Calculate Total Equivalent Karma (TEK), Skillwire Dividend, and validate unspent resources")
    c_eff.add_argument("target", type=str, help="Character ID or path (AshE, velvet, reiko, venn, cyber_monad, mad_dalek, or path)")

    # cheat subcommand
    cheat_parser = subparsers.add_parser("cheat", help="Display tabletop rules cheatsheets (matrix, actions, monad, combat, metamagic, echoes, streams)")
    cheat_parser.add_argument("topic", type=str, nargs="?", default=None, help="Subsystem topic (or omit to list all available)")

    # plugin subcommand
    plugin_parser = subparsers.add_parser("plugin", help="Manage SR6 Antigravity Agent Plugin")
    plugin_sub = plugin_parser.add_subparsers(dest="subcommand", help="Plugin action to perform")
    plugin_sub.add_parser("status", help="Show status of SR6 Antigravity Agent Plugin")
    p_install = plugin_sub.add_parser("install", help="Install SR6 plugin to ~/.gemini/config/plugins/")
    p_install.add_argument("--symlink", action="store_true", help="Create symlink/junction instead of directory copy")
    p_install.add_argument("--force", action="store_true", default=True, help="Overwrite existing installation")
    p_init = plugin_sub.add_parser("init-repo", help="Configure .agents/plugins.json inheritance in a character repo")
    p_init.add_argument("path", type=str, help="Path to character repository")

    # ci subcommand
    ci_parser = subparsers.add_parser("ci", help="Watch or query GitHub Actions workflow runs")
    ci_parser.add_argument("action", nargs="?", default="wait", choices=["wait", "status", "list"], help="CI action (wait, status, list)")
    ci_parser.add_argument("--commit", type=str, default=None, help="Commit SHA (defaults to HEAD)")
    ci_parser.add_argument("--timeout", type=int, default=600, help="Maximum seconds to wait (default: 600)")
    ci_parser.add_argument("--interval", type=int, default=10, help="Poll interval in seconds (default: 10)")

    # evaluate subcommand
    eval_parser = subparsers.add_parser("evaluate", help="Perform unified 7-axis narrative audit with tier-calibrated scoring")
    _add_lint_arguments(eval_parser, default_tier=None)

    # validate-dossier subcommand
    val_parser = subparsers.add_parser("validate-dossier", help="Validate character YAML items against SQLite catalog keys")
    val_parser.add_argument("char_id", type=str, nargs="?", default=None, help="Character ID (reiko, velvet, venn) or omit to validate all")
    val_parser.add_argument("--strict", action="store_true", help="Exit with non-zero code on any unresolved catalog keys")

    # ledger subcommand
    ledger_parser = subparsers.add_parser("ledger", help="Tabletop automation & combat ledger parsing")
    ledger_sub = ledger_parser.add_subparsers(dest="subcommand", help="Ledger action")
    l_parse = ledger_sub.add_parser("parse", help="Extract ammo, damage, and financial deltas from chapter prose")
    l_parse.add_argument("target", type=str, help="Path to chapter .qmd file or prose text")

    # vault subcommand
    vault_parser = subparsers.add_parser("vault", help="Manage Shadowrun Rules Vault, atomization, and auditing")
    vault_sub = vault_parser.add_subparsers(dest="subcommand", help="Vault action to perform")
    v_import = vault_sub.add_parser("import-faq", help="Import & atomize official web FAQ into converted_md and vault (Auth Level 2)")
    v_import.add_argument("--url", type=str, default="https://shadowrunsixthworld.com/shadowrun-sixth-world-faq/", help="FAQ URL to fetch")
    v_import.add_argument("--html", type=str, default=None, help="Local HTML file path (optional)")

    v_atomize = vault_sub.add_parser("atomize", help="Atomize converted markdown rulebooks into individual rule chunks")
    v_atomize.add_argument("--single", type=str, default=None, help="Single file in converted_md to atomize")
    v_atomize.add_argument("--clear", action="store_true", help="Clear destination vault directory before atomizing")

    v_audit = vault_sub.add_parser("audit", help="Audit vault markdown chunks for integrity, dangling thoughts, and sizing anomalies")
    v_audit.add_argument("--report", type=str, default=None, help="Path to save markdown audit report")

    vault_sub.add_parser("status", help="Show summary of local rules vault and SQLite index")

    v_pdf = vault_sub.add_parser("convert-pdf", help="Convert PDF rulebooks to clean markdown files in converted_md")
    v_pdf.add_argument("--single", type=str, default=None, help="Single PDF filename in input directory")
    v_pdf.add_argument("--regenerate", action="store_true", help="Force regenerate existing markdown files")
    v_pdf.add_argument("--engine", type=str, choices=["docling", "pymupdf", "auto"], default="auto", help="Conversion engine (docling with GPU/CUDA or pymupdf)")
    v_pdf.add_argument("--cuda", action="store_true", default=True, help="Enable CUDA acceleration for Docling (default: True)")
    v_pdf.add_argument("--cpu", dest="cuda", action="store_false", help="Disable CUDA and force CPU for Docling")
    v_pdf.add_argument("--curated-core", action="store_true", help="Curate core rulebooks: prioritize Hong Kong edition and skip redundant older core revisions")
    v_pdf.add_argument("--no-post-process", dest="post_process", action="store_false", default=True, help="Disable Shadowrun domain post-processing")
    v_pdf.add_argument("--input-dir", type=str, default=None, help="Input directory containing PDFs")
    v_pdf.add_argument("--output-dir", type=str, default=None, help="Output directory for markdown files")

    # media subcommand
    media_parser = subparsers.add_parser("media", help="Deterministic multimedia production pipeline (song-prep, master-song, triage, build-mv, visual)")
    media_sub = media_parser.add_subparsers(dest="subcommand", help="Media action to perform")

    m_sp = media_sub.add_parser("song-prep", help="Validate lyric-craft Song Package and optionally generate via official Lyria API")
    m_sp.add_argument("package", type=str, help="Path to coupled Song Package markdown file")
    m_sp.add_argument("--generate", action="store_true", help="Generate audio directly via official google-genai API (Lyria)")
    m_sp.add_argument("--model", type=str, default="lyria-4", help="Gemini music model (default: lyria-4)")
    m_sp.add_argument("--out-dir", type=str, default="scratch", help="Output directory for bundle JSON / generated audio")

    m_ms = media_sub.add_parser("master-song", help="Master audio, scrub leaky metadata to 2081 atoms, optionally split GPU stems and publish")
    m_ms.add_argument("audio", type=str, help="Path to input audio file (.wav/.m4a/.mp3)")
    m_ms.add_argument("--char", required=True, type=str, help="Character portfolio ID")
    m_ms.add_argument("--pkg", type=str, default=None, help="Optional Song Package markdown file for title/genre/lyrics metadata")
    m_ms.add_argument("--title", type=str, default=None, help="Override track title")
    m_ms.add_argument("--album", type=str, default=None, help="Override album title")
    m_ms.add_argument("--preset", type=str, choices=["none", "diaphragm_warm", "cyberpunk"], default="none", help="SynthV raw .wav vocal preset only (FlowMusic .m4a tracks must use none)")
    m_ms.add_argument("--force-preset", action="store_true", help="Override guardrail blocking DSP presets on .m4a / flowmusic inputs")
    m_ms.add_argument("--cover", type=str, default=None, help="Optional cover image (.webp/.png/.jpg) embedded as JPEG covr atom")
    m_ms.add_argument("--stems", action="store_true", help="Split offline GPU stems via demucs (htdemucs_ft)")
    m_ms.add_argument("--publish", action="store_true", help="Upload <char>_<slug>.m4a to character-media-v1 GitHub Release")
    m_ms.add_argument("--slug", type=str, default=None, help="Output filename slug (defaults to normalized audio stem)")

    m_tr = media_sub.add_parser("triage", help="FFT audio sync, scene-cut/strobe triage, contact sheets, and starter timeline.yaml")
    m_tr.add_argument("master_audio", type=str, help="Path to master audio file (.m4a/.wav/.mp3)")
    m_tr.add_argument("takes_dir", type=str, help="Directory containing downloaded .mp4 takes")
    m_tr.add_argument("--scene-thresh", type=float, default=0.22, help="FFmpeg scene cut threshold (default: 0.22)")
    m_tr.add_argument("--inset", type=float, default=0.15, help="Boundary inset seconds for clean cuts (default: 0.15)")
    m_tr.add_argument("--whisper", action="store_true", help="Align active lyric lines with local faster-whisper")
    m_tr.add_argument("--out-dir", type=str, default=None, help="Output directory for triage/SHOT_CATALOG.md/timeline.yaml")

    m_mv = media_sub.add_parser("build-mv", help="Build a music video deterministically from a declarative timeline.yaml")
    m_mv.add_argument("timeline", type=str, help="Path to timeline.yaml")
    m_mv.add_argument("--promo", action="store_true", help="Also encode a <10MB 720p Discord promo cut")
    m_mv.add_argument("--promo-captions", type=str, default=None, help="Optional .ass karaoke subtitle file to burn into --promo cut only")
    m_mv.add_argument("--publish", action="store_true", help="Upload rendered MV to character-media-v1 GitHub Release")
    m_mv.add_argument("--force", action="store_true", help="Rebuild all segments ignoring cache")
    m_mv.add_argument("--validate-only", action="store_true", help="Validate timeline invariants without rendering")

    m_ls = media_sub.add_parser("lyrics-sync", help="Align canonical lyrics with speaker tags to master audio (.vtt/.srt/.ass)")
    m_ls.add_argument("audio", type=str, help="Path to master audio file (.m4a/.wav/.mp3)")
    m_ls.add_argument("--lyrics", type=str, default=None, help="Path to Song Package markdown or plain lyrics file")
    m_ls.add_argument("--out-stem", type=str, default=None, help="Output filename stem (e.g. characters/AshE/media/nemawashi_mv)")
    m_ls.add_argument("--model", type=str, default="small", help="faster-whisper model size (default: small)")
    m_ls.add_argument("--max-dur", type=float, default=None, help="Optional max caption duration cap in seconds")
    m_ls.add_argument("--ass", action="store_true", help="Also emit styled .ass karaoke subtitle file")
    m_ls.add_argument("--ass-out", type=str, default=None, help="Optional explicit output path for .ass file")
    m_ls.add_argument("--vtt-karaoke", action="store_true", help="Include inline WebVTT word-level timestamps")
    m_ls.add_argument("--json", action="store_true", help="Save editable <stem>.lyrics.json cue manifest")
    m_ls.add_argument("--from-json", type=str, default=None, help="Re-export .vtt/.srt/.ass from edited JSON without running Whisper")
    m_ls.add_argument("--prompt", type=str, default="", help="Optional short Whisper initial_prompt vocabulary hint (e.g. 'Nemawashi, obi, sake')")
    m_ls.add_argument("--title", type=str, default=None, help="Optional title metadata for ASS script info")

    m_vis = media_sub.add_parser("visual", help="Generate WebP stills (Nano Banana 3) or video (Omni 1.2 Flash) with @Reference anchor resolution")
    m_vis.add_argument("--char", required=True, type=str, help="Character portfolio ID")
    m_vis.add_argument("--prompt", type=str, default=None, help="Visual generation prompt")
    m_vis.add_argument("--refs", type=str, default=None, help="Comma-separated @Reference handles from visual_anchors.md")
    m_vis.add_argument("--batch", type=str, default=None, help="Optional YAML batch file of shot specs")
    m_vis.add_argument("--concurrency", type=int, default=4, help="Max concurrent API calls in batch mode (default: 4)")
    m_vis.add_argument("--video", action="store_true", help="Generate video with gemini-omni-1.2-flash instead of still image")
    m_vis.add_argument("--first-frame", type=str, default=None, help="Optional starting keyframe image path")
    m_vis.add_argument("--last-frame", type=str, default=None, help="Optional ending keyframe image path")
    m_vis.add_argument("--aspect", type=str, default="16:9", help="Aspect ratio (default: 16:9)")
    m_vis.add_argument("--res", type=str, default="2K", help="Output resolution (1K/2K/4K for image, 360p/720p/1080p/4k for video)")
    m_vis.add_argument("--duration", type=int, default=8, help="Video duration in seconds (default: 8)")
    m_vis.add_argument("--out", type=str, default=None, help="Output file path")

    m_rp = media_sub.add_parser("repaint", help="Surgical local audio inpainting via ACE-Step 1.5 with lossless non-repaint preservation")
    m_rp.add_argument("audio", type=str, help="Source audio file (.m4a/.wav/.mp3)")
    m_rp.add_argument("--span", action="append", required=True, help="Time span 'START:END' in seconds (repeatable)")
    m_rp.add_argument("--caption", required=True, type=str, help="Positive style/mix prompt for ACE-Step")
    m_rp.add_argument("--lyrics", type=str, default=None, help="Path to canonical lyrics text file")
    m_rp.add_argument("--phonetic-sub", action="append", default=[], dest="phonetic_subs", help="Conditioning-only substitution 'ORIG=PHONETIC' (repeatable; never alters MP4 ©lyr)")
    m_rp.add_argument("--bpm", type=int, default=None, help="Track BPM")
    m_rp.add_argument("--key", type=str, default="", help="Track key scale (optional)")
    m_rp.add_argument("--vocal-language", type=str, default="en", help="Vocal language code (default: en)")
    m_rp.add_argument("--ref-window", type=str, default=None, help="Clean reference slice 'START:END' from source audio for vocal timbre anchoring")
    m_rp.add_argument("--checkpoint", type=str, default="acestep-v15-sft", help="ACE-Step DiT checkpoint (default: acestep-v15-sft)")
    m_rp.add_argument("--steps", type=int, default=40, help="Diffusion steps (default: 40)")
    m_rp.add_argument("--cfg", type=float, default=7.0, help="CFG guidance scale (default: 7.0)")
    m_rp.add_argument("--shift", type=float, default=3.0, help="Timestep shift (default: 3.0)")
    m_rp.add_argument("--repaint-mode", type=str, choices=["conservative", "balanced", "aggressive"], default="balanced", help="Repaint boundary mode (default: balanced)")
    m_rp.add_argument("--repaint-strength", type=float, default=0.6, help="Repaint strength 0..1 (default: 0.6)")
    m_rp.add_argument("--crossfade-ms", type=float, default=30.0, help="Raised-cosine splice crossfade in ms (default: 30)")
    m_rp.add_argument("--no-match-rms", action="store_true", help="Disable per-span RMS loudness matching")
    m_rp.add_argument("--vocal-only", action="store_true", help="Isolate vocals with Demucs (htdemucs_ft) and splice only the repainted vocal stem over original backing")
    m_rp.add_argument("--seeds", type=str, default="42", help="Single seed (master mode) or comma-separated seeds (audition mode)")
    m_rp.add_argument("--acestep-dir", type=str, default=None, help="Path to standalone ACE-Step 1.5 checkout")
    m_rp.add_argument("--out", required=True, type=str, help="Output file path (.wav/.m4a) or directory in multi-seed audition mode")

    # serve subcommand
    args = parser.parse_args()
    cm = CharacterManager()

    if args.command == "media":
        from sr6core.media.cli_handlers import handle_media_command
        handle_media_command(args)
        return

    if not args.command:
        parser.print_help()
        return

    if args.command in ("build", "sync-all"):
        from sr6core.publishing.builder import build_ecosystem
        res = build_ecosystem(
            rebuild_yaml=getattr(args, "rebuild_yaml", True),
            include_site=True,
        )
        for cr in res["characters"]:
            status = cr.get("status", "ok").upper()
            print(f"  [{status}] {cr['char_id']}: {len(cr.get('messages', []))} step(s), {len(cr.get('warnings', []))} warning(s)")
            for w in cr.get("warnings", []):
                print(f"      - {w}")
        if res.get("site"):
            s = res["site"]
            print(f"  [Astro Bundles] Compiled {s['portfolios']} portfolios ({s['pages']} pages) -> {s['generated_dir']}")
        print("[OK] Unified SR6 build completed.")
        return

    elif args.command == "site-data":
        from pathlib import Path as _Path
        if getattr(args, "rewrite_release_audio", False):
            from sr6core.publishing.release_audio import rewrite_release_audio_urls
            a_json = _Path(args.assets_json) if getattr(args, "assets_json", None) else None
            r = rewrite_release_audio_urls(
                site_dir=_Path(getattr(args, "site_dir", "_site")),
                assets_json=a_json,
                dry_run_markdown=getattr(args, "dry_run_markdown", False),
                strict=getattr(args, "strict", False),
            )
            print(f"[OK] Rewrote {r['rewritten']} audio tags ({r['unique_urls']} unique URLs, {len(r['unresolved'])} unresolved)")
            return
        from sr6core.publishing.site_compiler import compile_astro_site_data
        res = compile_astro_site_data()
        print(f"[OK] Compiled {res['portfolios']} portfolios ({res['pages']} pages) into {res['generated_dir']}")
        return

    elif args.command == "search":
        db = RulesDB()
        enriched = db.get_enriched_item(args.query)
        if enriched:
            print(f"\n=== ENRICHED RULE & DATASET CARD: '{enriched['name']}' ===")
            print(f" ID        : {enriched['id']}")
            print(f" Type      : {enriched['item_type'].upper()}")
            if enriched.get("commlink_data"):
                cdata = enriched["commlink_data"]
                stats = [f"{k}={v}" for k, v in cdata.items() if k not in ["raw_xml"] and v is not None]
                print(f" CommLink6 : {', '.join(stats)}")
            if enriched.get("rules_vault"):
                v = enriched["rules_vault"]
                print(f" Rulebook  : {v.get('source', 'SR6')} (Page: {v.get('page', 'N/A')}) [Auth Level {v.get('authority_level', 3)}]")
            print()
        else:
            results = db.search_rules(args.query)
            print(f"Rules search results for '{args.query}':")
            for r in results:
                print(f"- [{r.get('id')}] {r.get('topic')} ({r.get('source')} p.{r.get('page')})")

    elif args.command == "card":
        from sr6core.rules.cards import get_item_card
        known_cats = {"quality", "qualities", "spell", "spells", "complex_form", "complexform", "weapon", "weapons", "cyberware", "bioware", "vehicle", "drone", "gear", "program", "contact", "contacts", "echo", "meta_echo", "pack", "packs", "metamagic", "metamagics", "initiation"}
        if len(args.target) == 1:
            cat, item_name = "auto", args.target[0]
        else:
            first = args.target[0].lower().strip()
            if first in known_cats:
                cat = first
                item_name = " ".join(args.target[1:])
            else:
                cat = "auto"
                item_name = " ".join(args.target)
        card_info = get_item_card(cat, item_name)
        if getattr(args, "plain", False):
            from sr6core.rules.cards import format_card
            print(f"\n{format_card(card_info, fmt='plain')}\n")
        else:
            print(f"\n{card_info['markdown']}\n")

    elif args.command == "list":
        from sr6core.rules.browser import list_rules_category
        print(f"\n{list_rules_category(args.category, filter_query=getattr(args, 'filter_q', None), json_output=getattr(args, 'json', False))}\n")

    elif args.command in ["rule", "get"]:
        from sr6core.rag.ui import render_rule_chunk_markdown
        from sr6core.rules.db import RulesDB
        rdb = RulesDB()
        idents = getattr(args, "identifiers", [])
        if isinstance(idents, str):
            idents = [idents]
        compact = getattr(args, "compact", False)
        for ident in idents:
            rule = rdb.get_rule_by_topic_or_id(ident)
            if not rule:
                print(f"[Notice] Rule not found: '{ident}'")
            else:
                render_rule_chunk_markdown(rule, compact=compact)

    elif args.command in ["contacts", "contact"]:
        from sr6core.character.contacts import search_contacts, format_contacts_table, STANDARD_CONTACT_TYPES, REGION_MAP
        import json

        results = search_contacts(
            char_id=args.char_id,
            contact_type=args.contact_type,
            region=args.region,
            query=args.query,
            min_connection=args.min_conn,
            min_loyalty=args.min_loy,
        )

        if getattr(args, "json", False):
            print(json.dumps(results, indent=2))
        else:
            scope = f"Character: {args.char_id.upper()}" if args.char_id else "Global SRM & Campaign Catalog"
            filters = []
            if args.region:
                filters.append(f"Region: {args.region.upper()}")
            if args.contact_type:
                filters.append(f"Type: {args.contact_type}")
            if args.query:
                filters.append(f"Query: '{args.query}'")
            if args.min_conn:
                filters.append(f"Min Conn: {args.min_conn}")
            if args.min_loy:
                filters.append(f"Min Loy: {args.min_loy}")
            filter_str = f" ({', '.join(filters)})" if filters else ""

            title = f"Contacts [{scope}]{filter_str} — {len(results)} found"
            print(f"\n{format_contacts_table(results, title=title)}\n")
            if not results:
                print("Available Types  : " + ", ".join(STANDARD_CONTACT_TYPES))
                print("Available Regions: " + ", ".join(f"{k} ({v})" for k, v in REGION_MAP.items()))
                print()

    elif args.command == "match":
        from sr6core.character.mission_match import match_mission
        import json

        cids = [c.strip() for c in args.chars.split(",")] if getattr(args, "chars", None) else None
        res = match_mission(args.query, char_ids=cids)

        if getattr(args, "json", False):
            print(json.dumps(res, indent=2))
            return

        m = res["mission"]
        print("=" * 75)
        print(f"  {m.get('code', res['norm_id'])}: {m.get('title', args.query)}")
        print(f"  Arc: {m.get('arc', 'N/A')} | Season: {m.get('season', 'N/A')} | Type: {m.get('type', 'SRM')} | Region: {m.get('region', 'GEN')}")
        print("=" * 75)
        print("  CHARACTER ELIGIBILITY ROSTER:")
        for cid, cdata in res["characters"].items():
            cname = cdata.get("name", cid).upper()
            if cdata["available"]:
                print(f"  • {cname:<14}: [AVAILABLE] (0 runs logged)")
            else:
                run = cdata["runs"][0] if cdata["runs"] else {}
                r_date = run.get("date", "Unknown date")
                r_k = run.get("karma", 0)
                r_n = run.get("nuyen", 0)
                r_gm = f" | GM: {run['gm']}" if run.get("gm") else ""
                r_line = f" | Line {run['line']}" if run.get("line") else ""
                print(f"  • {cname:<14}: [ALREADY PLAYED] on {r_date} (+{r_k}K, +{r_n:,}¥{r_gm}{r_line})")

        syn = m.get("synopsis")
        if syn:
            print("-" * 75)
            print("  BRIEFING / SYNOPSIS:")
            for p in syn.strip().split("\n\n")[:3]:
                print(f"  {p}")

        scenes = m.get("scenes")
        if scenes:
            print("-" * 75)
            print(f"  SCENES OUTLINE ({len(scenes)}):")
            for sc in scenes[:5]:
                print(f"  - {sc}")

        fpath = m.get("file_path")
        if fpath:
            print("-" * 75)
            print(f"  LOCAL EBOOK:\n  {fpath}")
        print("=" * 75 + "\n")

    elif args.command in ["missions", "mission"]:
        from sr6core.character.mission_registry import (
            CANONICAL_MISSIONS,
            ingest_all_missions,
            search_missions,
            get_mission_record
        )
        from sr6core.character.mission_match import (
            get_available_missions,
            calculate_runway,
            audit_character_missions
        )
        import json

        sub = getattr(args, "subcommand", None)

        if sub == "list" or not sub:
            season_filter = getattr(args, "season", None)
            arc_filter = getattr(args, "arc", None)
            missions_list = []
            for mid, m in CANONICAL_MISSIONS.items():
                if season_filter and str(m.get("season")) != str(season_filter):
                    continue
                if arc_filter and arc_filter.lower() not in m.get("arc", "").lower():
                    continue
                missions_list.append(m)

            if getattr(args, "json", False):
                print(json.dumps(missions_list, indent=2))
                return

            print(f"\n=== Canonical Shadowrun Missions ({len(missions_list)} found) ===")
            print(f"{'Code':<15} {'Title':<35} {'Season':<8} {'Arc':<25} {'Type':<8}")
            print("-" * 95)
            for m in missions_list:
                print(f"{m.get('code', m['id']):<15} {m.get('title', '')[:34]:<35} {str(m.get('season', '')):<8} {m.get('arc', '')[:24]:<25} {m.get('type', ''):<8}")
            print()

        elif sub == "available":
            avail = get_available_missions(args.char_id)
            if getattr(args, "json", False):
                print(json.dumps(avail, indent=2))
                return

            print("=" * 75)
            print(f"  AVAILABLE MISSIONS: {avail['name'].upper()} ({avail['char_id']})")
            print(f"  Progress: {avail['played_count']} / {avail['total_missions']} Missions Played ({avail['completion_pct']}%)")
            print("=" * 75)
            for arc, m_list in avail["arcs"].items():
                unplayed = [m for m in m_list if not m["played"]]
                played_arc = len(m_list) - len(unplayed)
                pct = round((played_arc / len(m_list)) * 100, 1) if m_list else 0
                print(f"\n  [{arc}] — {played_arc}/{len(m_list)} Played ({pct}% complete)")
                for m in m_list:
                    status = "[✓] PLAYED   " if m["played"] else "[ ] AVAILABLE"
                    print(f"    {status} {m['code']:<14} : {m['title']}")
            print("\n" + "=" * 75 + "\n")

        elif sub == "runway":
            runway = calculate_runway(args.char_id)
            if getattr(args, "json", False):
                print(json.dumps(runway, indent=2))
                return

            print("=" * 75)
            print(f"  CAREER RUNWAY TELEMETRY: {runway['name'].upper()} ({runway['char_id']})")
            print("=" * 75)
            print(f"  Missions Completed : {runway['played_missions']}")
            print(f"  Missions Remaining : {runway['remaining_missions']} ({runway['remaining_srms']} SRMs, {runway['remaining_cmps']} CMPs, {runway['remaining_pms']} Prime Missions)")
            print("-" * 75)
            print("  PROJECTED REMAINING KARMA:")
            print(f"  • Conservative (Base ~7K/run)   : {runway['projected_karma']['conservative']} Karma")
            print(f"  • Expected (Veteran ~8.5K/run)  : {runway['projected_karma']['expected_veteran']} Karma")
            print(f"  • Maximum (w/ Hooder +1K/run)   : {runway['projected_karma']['max_with_work_for_people']} Karma")
            print("-" * 75)
            print("  PROJECTED REMAINING NUYEN & LIVING COSTS:")
            print(f"  • Gross Earnings (Conservative) : ¥{runway['projected_nuyen']['gross_conservative']:,}")
            print(f"  • Gross Earnings (Veteran)      : ¥{runway['projected_nuyen']['gross_veteran']:,}")
            print(f"  • Mandatory Rent Drag           : -¥{runway['projected_nuyen']['rent_drag']:,} ({runway['projected_nuyen']['rent_cycles']} bi-monthly Low payments)")
            print(f"  • Net Spendable Runway (Veteran): ¥{runway['projected_nuyen']['net_veteran']:,}")

            mp = runway["mechanical_plan"]
            if mp["has_plan"]:
                print("-" * 75)
                print("  MECHANICAL PLAN FEASIBILITY (mechanical_plan.md):")
                print(f"  • Total Karma Queued In Pipeline : {mp['total_karma_queued']} Karma")
                achieve_str = f"YES (Consumes {mp['runway_consumption_pct']}% of remaining runway)" if mp["achievable"] else "DEFICIT (Exceeds projected runway)"
                print(f"  • Pipeline Achievable            : {achieve_str}")
                print("  • Upcoming Progression Steps:")
                for step in mp["pending_steps"]:
                    print(f"    - Step {step['step']}: {step['name']} ({step['karma']} Karma)")
            print("=" * 75 + "\n")

        elif sub == "audit":
            if getattr(args, "char_id", None):
                char_ids = [args.char_id]
            else:
                discovered = cm.discover_characters()
                char_ids = [
                    cid for cid, cinfo in discovered.items()
                    if cinfo.get("config", {}).get("status") == "active" and "lab" not in str(cinfo.get("repo_dir", "")).lower()
                ]
            all_reports = []
            for cid in char_ids:
                try:
                    rep = audit_character_missions(cid)
                    all_reports.append(rep)
                except Exception as e:
                    all_reports.append({"char_id": cid, "valid": False, "errors": [str(e)], "warnings": []})

            if getattr(args, "json", False):
                print(json.dumps(all_reports, indent=2))
                return

            for rep in all_reports:
                print("=" * 75)
                print(f"  SRM CAMPAIGN AUDIT: {rep.get('name', rep['char_id']).upper()} ({rep['char_id']})")
                print("=" * 75)
                print(f"  Missions Logged     : {rep.get('total_missions', 0)} ({rep.get('srm_count', 0)} SRMs, {rep.get('cmp_count', 0)} CMPs)")
                print(f"  Lifestyle Payments  : {rep.get('rent_payments', 0)}")
                print(f"  Expected Rent Cycles: {rep.get('expected_rent_cycles', 0)} (paid every 2nd SRM)")

                if rep.get("errors"):
                    print("\n  [✗] AUDIT ERRORS:")
                    for err in rep["errors"]:
                        print(f"      • {err}")
                else:
                    print("\n  [✓] ZERO DUPLICATE MISSIONS DETECTED")
                    print("  [✓] 2-SRM RENT CADENCE COMPLIANT")

                if rep.get("warnings"):
                    print("\n  [!] AUDIT WARNINGS:")
                    for w in rep["warnings"]:
                        print(f"      • {w}")

                status_str = "PASS" if rep["valid"] else "FAIL (DEFICITS DETECTED)"
                print(f"\n  AUDIT RESULT: {status_str}")
                print("=" * 75 + "\n")

        elif sub == "ingest":
            res = ingest_all_missions(force=getattr(args, "force", False))
            print("\n=== SRM Mission Ebook Ingestion Complete ===")
            print(f"  Ingested / Updated : {res['ingested']} new, {res['updated']} updated")
            print(f"  Total Canonical    : {res['total_canonical']} legal missions")
            print("  SQLite Database    : ~/.sr6/rules_index.db (table ref_missions & missions_fts)\n")

        elif sub == "search":
            results = search_missions(args.query, limit=args.limit)
            print(f"\n=== Mission Text Search: '{args.query}' ({len(results)} matches) ===")
            for r in results:
                print(f"• [{r['code']}] {r['title']} ({r['season']} | {r['arc']})")
                if r.get("snippet"):
                    print(f"  Snippet: {r['snippet']}\n")
            print()

        elif sub == "get":
            rec = get_mission_record(args.id)
            if not rec:
                print(f"Mission '{args.id}' not found.")
            else:
                if getattr(args, "json", False):
                    print(json.dumps(rec, indent=2))
                else:
                    print(f"\n=== {rec.get('code', rec['id'])}: {rec.get('title')} ===")
                    print(f"Arc: {rec.get('arc')} | Season: {rec.get('season')} | Type: {rec.get('type')}")
                    if rec.get("synopsis"):
                        print(f"\nSynopsis:\n{rec['synopsis']}")
                    if rec.get("file_path"):
                        print(f"\nFile: {rec['file_path']}")
                    print()

    elif args.command in ["char", "characters"]:
        if args.subcommand == "list" or not args.subcommand:
            print("\n=== Configured SR6 Character Portfolios ===")
            for char in cm.list_characters():
                portfolio_status = str(char.get("status", "active")).upper()
                exists_str = "EXISTS" if char["exists"] else "MISSING"
                print(f"- [{char['id']}] {char['name']} | Metatype: {char['metatype']} | Role: {char['role']} | Status: {portfolio_status} ({exists_str})")
            print()

        elif args.subcommand == "show":
            from sr6core.character import load_character
            char = load_character(args.char_id)
            print(f"\n=== CHARACTER DOSSIER: {char.name.upper()} ({char.id}) ===")
            print(f"  Metatype  : {char.metatype}")
            print(f"  Nuyen     : {char.nuyen:,}¥ (Lifetime: {char.lifetime_nuyen:,}¥)")
            print(f"  Karma     : {char.karma} (Lifetime: {char.lifetime_karma})")
            print(f"  Heat      : {char.heat}")
            print(f"  Attributes: {', '.join(f'{k.upper()}:{v}' for k, v in char.attributes.items())}")
            print(f"  Key Pools : {', '.join(f'{k}:{v}d6' for k, v in list(char.pools.items())[:6])}")
            print(f"  Inventory : {len(char.weapons)} weapons, {len(char.gear)} gear items, {len(char.cyberware)} augmentations")
            print(f"  Contacts  : {len(char.contacts)} active contacts")
            if char.custom_mechanics:
                print(f"  Mechanics : {', '.join(char.custom_mechanics.keys())}")
            print()

        elif args.subcommand == "sync":
            from sr6core.character import load_character
            char_ids = [args.char_id] if getattr(args, "char_id", None) else [c["id"] for c in cm.list_characters()]
            for cid in char_ids:
                char = load_character(cid)
                path = char.sync()
                print(f"[OK] Rebuilt and synced master YAML for '{cid}': {path}")

        elif args.subcommand == "sheet":
            from sr6core.character import load_character
            char = load_character(args.char_id)
            out_p = getattr(args, "output", None)
            pdf_path = char.export_fillable_pdf(output_path=out_p)
            print(f"[OK] Exported fillable PDF sheet for '{args.char_id}' to {pdf_path}")

        elif args.subcommand == "audit":
            from sr6core.character.mission_match import audit_character_missions
            char_ids = [args.char_id] if args.char_id else [c["id"] for c in cm.list_characters()]
            for cid in char_ids:
                report = deep_audit_character(cid)
                m_audit = audit_character_missions(cid)
                is_valid = report["valid"] and m_audit["valid"]
                print(f"\n--- Deep Audit Report for '{cid}' ---")
                print(f"  Overall Valid      : {'PASS' if is_valid else 'DEFICITS / WARNINGS'}")
                print(f"  Positive Qualities : {report['total_pos_karma']} Karma")
                print(f"  Negative Qualities : {report['total_neg_karma']} Karma")
                print(f"  Missions Logged    : {m_audit['total_missions']} ({m_audit['srm_count']} SRMs, {m_audit['cmp_count']} CMPs)")
                print(f"  Missions Legality  : {'PASS (0 duplicates, rent valid)' if m_audit['valid'] else 'FAIL (Deficits detected)'}")
                if m_audit.get("errors"):
                    for err in m_audit["errors"]:
                        print(f"   [✗] Mission Error : {err}")
                if report.get("warnings"):
                    print("  Character Warnings:")
                    for w in report["warnings"]:
                        print(f"   - {w}")
                if m_audit.get("warnings"):
                    print("  Mission Warnings:")
                    for mw in m_audit["warnings"]:
                        print(f"   - {mw}")
            print()

        elif args.subcommand == "advance":
            ok, msg = purchase_item_for_character(args.char_id, args.item_ref)
            print(f"\n{msg}\n")

        elif args.subcommand == "pressure":
            from sr6core.character.resource_pressure import calculate_resource_pressure, format_resource_pressure_card, format_resource_pressure_yaml
            import json
            telemetry = calculate_resource_pressure(args.char_id)
            if getattr(args, "json", False):
                print(json.dumps(telemetry, indent=2))
            elif getattr(args, "yaml", False):
                print(format_resource_pressure_yaml(telemetry))
            else:
                print(format_resource_pressure_card(telemetry))

        elif args.subcommand == "plan":
            from sr6core.character.mechanical_plan import evaluate_mechanical_plan, format_mechanical_plan_cli
            import json
            plan_res = evaluate_mechanical_plan(args.char_id)
            if getattr(args, "json", False):
                print(json.dumps(plan_res, indent=2))
            else:
                print(format_mechanical_plan_cli(plan_res))

        elif args.subcommand == "promote":
            from sr6core.character.plan_promoter import promote_plan_item
            res = promote_plan_item(
                args.char_id,
                args.step_query,
                price=args.price,
                resource=args.resource,
                notes=args.notes,
                dry_run=args.dry_run,
            )
            tag = "[DRY RUN]" if res["dry_run"] else "[OK]"
            print(f"{tag} Promoted '{res['item_name']}' -> {res['purchase_snippet']}")
            if res.get("visual_anchor_check"):
                print("[VISUAL ANCHOR CHECK] Physical gear/augmentation detected — update reference/visual_anchors.md!")
            if res.get("rebuilt_yaml"):
                print(f"[OK] Rebuilt YAML: {res['rebuilt_yaml']}")

    elif args.command == "pressure":
        from sr6core.character.resource_pressure import calculate_resource_pressure, format_resource_pressure_card, format_resource_pressure_yaml
        import json
        telemetry = calculate_resource_pressure(args.char_id)
        if getattr(args, "json", False):
            print(json.dumps(telemetry, indent=2))
        elif getattr(args, "yaml", False):
            print(format_resource_pressure_yaml(telemetry))
        else:
            print(format_resource_pressure_card(telemetry))

    elif args.command == "rules":
        if args.subcommand == "search":
            db = RulesDB()
            results = db.search_rules(args.query)
            print(f"Rules search results for '{args.query}':")
            for r in results:
                print(f"- [{r.get('id')}] {r.get('topic')} ({r.get('source')} p.{r.get('page')})")

        elif args.subcommand == "card":
            from sr6core.rules.cards import get_item_card
            known_cats = {"quality", "qualities", "spell", "spells", "complex_form", "complexform", "weapon", "weapons", "cyberware", "bioware", "vehicle", "drone", "gear", "program", "contact", "contacts", "echo", "meta_echo", "pack", "packs", "metamagic", "metamagics", "initiation"}
            if len(args.target) == 1:
                cat, item_name = "auto", args.target[0]
            else:
                first = args.target[0].lower().strip()
                if first in known_cats:
                    cat = first
                    item_name = " ".join(args.target[1:])
                else:
                    cat = "auto"
                    item_name = " ".join(args.target)
            card_info = get_item_card(cat, item_name)
            if getattr(args, "plain", False):
                from sr6core.rules.cards import format_card
                print(f"\n{format_card(card_info, fmt='plain')}\n")
            else:
                print(f"\n{card_info['markdown']}\n")

        elif args.subcommand == "cheat":
            from sr6core.rules.cheatsheets import get_cheatsheet, format_cheatsheets_index
            if not getattr(args, "topic", None):
                print(format_cheatsheets_index())
            else:
                cs = get_cheatsheet(args.topic)
                if cs:
                    print(cs["content"])
                else:
                    print(f"[Error] Unknown cheatsheet topic '{args.topic}'. Available: matrix, actions, monad, combat")

        elif args.subcommand in ["sql", "query"]:
            from sr6core.rules.db import execute_db_query, format_query_results
            try:
                cols, rows = execute_db_query(args.sql)
                fmt = "json" if getattr(args, "json", False) else ("csv" if getattr(args, "csv", False) else "markdown")
                print(format_query_results(cols, rows, fmt=fmt))
            except Exception as e:
                print(f"[SQL Error] {e}")

        elif args.subcommand == "get":
            from sr6core.rag.ui import render_rule_chunk_markdown
            from sr6core.rules.db import RulesDB
            rdb = RulesDB()
            idents = getattr(args, "identifiers", [])
            if isinstance(idents, str):
                idents = [idents]
            compact = getattr(args, "compact", False)
            for ident in idents:
                rule = rdb.get_rule_by_topic_or_id(ident)
                if not rule:
                    print(f"[Notice] Rule not found: '{ident}'")
                else:
                    render_rule_chunk_markdown(rule, compact=compact)

        elif args.subcommand == "list":
            from sr6core.rules.browser import list_rules_category
            print(f"\n{list_rules_category(args.category, filter_query=getattr(args, 'filter_q', None), json_output=getattr(args, 'json', False))}\n")

        elif args.subcommand == "schema":
            from sr6core.rules.db import get_db_schema, format_db_schema
            schema_info = get_db_schema(getattr(args, "table", None))
            print(format_db_schema(schema_info, fmt="markdown"))

    elif args.command == "story":
        if args.subcommand == "lint":
            _execute_lint_command(args)

        elif args.subcommand == "continuity":
            from sr6core.narrative.continuity import build_continuity_report, print_continuity_report
            rep, err = build_continuity_report(args.repo_path)
            if err:
                print(f"[Error] {err}")
            else:
                print_continuity_report(rep)

        elif args.subcommand == "narrate":
            from sr6core.narrative.narration import generate_narration, batch_generate_narrations, retag_narratives, list_narratives
            if getattr(args, "retag", False):
                retag_narratives(args.target, char_id=getattr(args, "char", None))
            elif getattr(args, "list", False):
                list_narratives(args.target, char_id=getattr(args, "char", None))
            elif os.path.isdir(args.target):
                batch_generate_narrations(
                    args.target,
                    pacing=getattr(args, "pacing", "balanced"),
                    voice=getattr(args, "voice", "af_heart"),
                    char_id=getattr(args, "char", None)
                )
            else:
                generate_narration(
                    args.target,
                    pacing=getattr(args, "pacing", "balanced"),
                    voice=getattr(args, "voice", "af_heart"),
                    char_id=getattr(args, "char", None)
                )

        elif args.subcommand == "sync":
            from sr6core.narrative.sync import sync_narrative_context, print_sync_report
            rep, err = sync_narrative_context(args.target)
            if err:
                print(f"[Error] {err}")
            else:
                print_sync_report(rep)

        elif args.subcommand == "packet":
            from sr6core.narrative.packet import build_story_packet
            callbacks = [c.strip() for c in args.callbacks.split(",") if c.strip()] if getattr(args, "callbacks", None) else None
            items = [i.strip() for i in args.items.split(",") if i.strip()] if getattr(args, "items", None) else None
            packet_md, err = build_story_packet(
                args.char_id,
                args.chapter_file,
                beat=getattr(args, "beat", None),
                callbacks=callbacks,
                items=items,
                mission=getattr(args, "mission", None),
            )
            if err:
                print(f"[Error] {err}")
            elif getattr(args, "output", None):
                out_dir = os.path.dirname(os.path.abspath(args.output))
                if out_dir:
                    os.makedirs(out_dir, exist_ok=True)
                with open(args.output, "w", encoding="utf-8") as f:
                    f.write(packet_md)
                print(f"[OK] Wrote JIT creative packet ({len(packet_md):,} chars) to {args.output}")
            else:
                print(packet_md)

        elif args.subcommand == "prep-audio":
            from sr6core.narrative.prep_audio import scan_audio_prep, print_audio_prep_report
            rep, err = scan_audio_prep(args.target)
            if err:
                print(f"[Error] {err}")
            else:
                print_audio_prep_report(rep)

        elif args.subcommand == "finalize":
            from pathlib import Path as _Path
            from sr6core.narrative.finalize import finalize_chapter
            res = finalize_chapter(
                _Path(args.target),
                char_id=args.char,
                voice=args.voice,
                pacing=args.pacing,
                skip_upload=args.skip_upload,
                dry_run=args.dry_run,
            )
            tag = "[DRY RUN]" if res["dry_run"] else "[OK]"
            print(f"{tag} Finalized {res['chapter']} (char={res['char_id']}, words={res['word_count']}, gates_passed={res['gates_passed']})")
            if res.get("audio_file"):
                print(f"     Audio: {res['audio_file']} (uploaded={res['uploaded']})")

        elif args.subcommand == "mefeed-add":
            from pathlib import Path
            from sr6core.narrative.mefeed import add_mefeed_post
            res = add_mefeed_post(
                char_id=args.char,
                title=args.title,
                date_label=args.date,
                mission=args.mission,
                posted_by=args.posted_by,
                meta_line=args.meta,
                image_src=args.image,
                image_alt=args.image_alt,
                image_width=args.image_width,
                audio_src=args.audio,
                video_src=args.video,
                poster_src=args.poster,
                captions_src=args.captions,
                body=args.body,
                body_file=Path(args.body_file) if args.body_file else None,
                dry_run=args.dry_run,
            )
            tag = "[DRY RUN]" if res["dry_run"] else "[OK]"
            print(f"{tag} Inserted MeFeed post '{res['title']}' in {res['mefeed_path']}")
            if res["dry_run"]:
                print(res["post_block"])

    elif args.command == "story-sync":
        from sr6core.narrative.sync import sync_narrative_context, print_sync_report
        rep, err = sync_narrative_context(args.target)
        if err:
            print(f"[Error] {err}")
        else:
            print_sync_report(rep)

    elif args.command == "export":
        try:
            out_path = getattr(args, "output", None)
            output = cm.export_character(
                args.char_id,
                fmt=args.format,
                output_path=out_path
            )
            if out_path:
                print(f"[OK] Exported '{args.char_id}' ({args.format.upper()}) to {out_path}")
            elif args.format.lower() in ("roll20", "roll20_json"):
                print(output)
            elif args.format.lower() in ("commlink", "xml", "commlink_xml"):
                print(f"[OK] {output}")
            elif args.format.lower() in ("pdf", "fillable_pdf", "sheet_pdf"):
                print(f"[OK] Exported '{args.char_id}' (PDF) to {output}")
            else:
                print(f"\n--- Export for '{args.char_id}' ({args.format.upper()}) ---")
                if isinstance(output, dict):
                    for fname, content in output.items():
                        print(f"\n>>> {fname}:\n{content[:300]}...\n")
                else:
                    print(output)
        except Exception as e:
            print(f"Export failed: {e}")

    elif args.command == "db":
        if args.subcommand == "import-commlink":
            jar_path = getattr(args, "jar", None) or find_latest_commlink_jar()
            print(f"Importing CommLink6 datasets from '{jar_path}'...")
            ok, msg = compile_commlink_datasets(jar_path=jar_path)
            print(msg)
        elif args.subcommand == "compile-vault":
            print(f"Re-indexing rules vault from 'C:\\Users\\zesha\\OneDrive\\Desktop\\SR6\\ebooks\\shadowrun_rules_vault'...")
            db = RulesDB()
            count, msg = db.compile_vault(force=True)
        elif args.subcommand == "embed-vault":
            import sqlite3
            from sr6core.rag.embeddings import VectorVault
            from sr6core.rules.db import DEFAULT_DB_PATH
            print(f"Precomputing local dense vector embeddings for vault rules into '{DEFAULT_DB_PATH}'...")
            conn = sqlite3.connect(DEFAULT_DB_PATH)
            def progress(current, total):
                print(f"\r  Indexed {current}/{total} rules...", end="", flush=True)
            total = VectorVault.index_vault(conn, batch_size=64, progress_callback=progress)
            conn.close()
            print(f"\n[OK] Successfully indexed {total} rules into local vector vault.")
        elif args.subcommand == "info" or not args.subcommand:
            info = get_dataset_info()
            print("\n=== Rules Database Status & CommLink6 Datasets ===")
            print(f" Database Exists : {info.get('exists')}")
            print(f" CommLink6 JAR   : {info.get('commlink_jar', 'Not imported yet')}")
            print(f" Import Date     : {info.get('import_date', 'N/A')}")
            if "counts" in info:
                print("\n Dataset Record Counts:")
                for tbl, cnt in info["counts"].items():
                    print(f"  - {tbl:<20}: {cnt:,}")
            print()
        elif args.subcommand in ("query", "sql"):
            from sr6core.rules.db import execute_db_query, format_query_results
            fmt = "json" if getattr(args, "json", False) else ("csv" if getattr(args, "csv", False) else ("compact" if getattr(args, "compact", False) else "table"))
            try:
                columns, rows = execute_db_query(args.sql)
                print(format_query_results(columns, rows, fmt=fmt))
            except Exception as e:
                print(f"[Error] SQL query failed: {e}")
        elif args.subcommand == "schema":
            from sr6core.rules.db import get_db_schema, format_db_schema
            fmt = "compact" if getattr(args, "compact", False) else "table"
            try:
                schema_info = get_db_schema(args.table)
                print(format_db_schema(schema_info, fmt=fmt))
            except Exception as e:
                print(f"[Error] Schema lookup failed: {e}")

    elif args.command == "lint":
        _execute_lint_command(args)

    elif args.command == "continuity":
        from sr6core.narrative.continuity import build_continuity_report, print_continuity_report
        report, err = build_continuity_report(args.repo_path)
        if err:
            print(f"[Error] {err}")
        else:
            print_continuity_report(report)


    elif args.command == "narrate":
        from sr6core.narrative.narration import generate_narration, batch_generate_narrations, retag_narratives, list_narratives
        if args.list or args.target == "list":
            target = "." if args.target == "list" else args.target
            items = list_narratives(target, char_id=args.char)
            if not items:
                print(f"[Notice] No narrative MP3 files found in '{target}'" + (f" for character '{args.char}'" if args.char else ""))
            else:
                from rich.console import Console
                from rich.table import Table
                console = Console()
                char_heading = f" (Character: {args.char.upper()})" if args.char else ""
                table = Table(title=f"🎙️ Shadowrun 6e Audio Narratives ({len(items)} tracks){char_heading}")
                table.add_column("Trk", justify="right", style="cyan")
                table.add_column("Character", style="magenta")
                table.add_column("Title", style="bold white")
                table.add_column("Artist / Lead", style="green")
                table.add_column("Album / Source", style="dim")
                table.add_column("File", style="blue")

                for it in items:
                    table.add_row(
                        it.get("track") or "-",
                        it.get("character_id") or it.get("handle") or "-",
                        it.get("title") or it.get("filename") or "-",
                        it.get("artist") or "-",
                        it.get("album") or "-",
                        it.get("filename") or "-"
                    )
                console.print(table)

        elif args.retag:
            tagged = retag_narratives(args.target, char_id=args.char)
            if not tagged:
                print(f"[Notice] No audio files found to retag in '{args.target}'.")
            else:
                print(f"[OK] Successfully updated ID3 metadata tags on {len(tagged)} audio files:")
                for t in tagged:
                    print(f"  • [{t.get('character_id', 'Unknown')}] Track {t.get('track_num', '-')}: {t.get('title', 'Chapter')} -> {t.get('artist', '')} ({t.get('album', '')})")

        else:
            abs_t = os.path.abspath(args.target)
            if os.path.isdir(abs_t):
                results = batch_generate_narrations(args.target, pacing=args.pacing, voice=args.voice, char_id=args.char)
                success_cnt = sum(1 for p, err in results if not err)
                print(f"\n[OK] Batch narration complete: {success_cnt}/{len(results)} chapters generated successfully.")
            else:
                out_file, err = generate_narration(args.target, pacing=args.pacing, voice=args.voice, char_id=args.char)
                if err:
                    print(f"[Notice] {err}")
                else:
                    print(f"[OK] Audio narration output target: {out_file}")

    elif args.command == "rag":
        from sr6core.rag.ui import print_search_results_rich, render_rag_result_rich, render_rule_chunk_markdown
        from sr6core.rag.engine import RAGEngine
        rag_engine = RAGEngine()

        if args.subcommand == "get":
            idents = getattr(args, "identifiers", [])
            if isinstance(idents, str):
                idents = [idents]
            compact = getattr(args, "compact", False)
            for ident in idents:
                rule = rag_engine.get_rule(ident)
                if not rule:
                    print(f"[Notice] Rule not found: '{ident}'")
                else:
                    render_rule_chunk_markdown(rule, compact=compact)

        elif args.subcommand == "search" or (not args.subcommand and hasattr(args, "query")):
            q = getattr(args, "query", "")
            compact = getattr(args, "compact", False)
            semantic = getattr(args, "semantic", False)
            results = rag_engine.search(q, limit=10, enable_semantic=semantic)
            print_search_results_rich(q, results, compact=compact)

        elif args.subcommand == "query" or hasattr(args, "prompt"):
            prompt = getattr(args, "prompt", "")
            use_ai = not getattr(args, "no_ai", False)
            provider_choice = getattr(args, "provider", "gemini")
            model_choice = getattr(args, "model", "gemini-flash-latest")
            llama_url = getattr(args, "url", None)
            char_choice = getattr(args, "char", None)
            effort_choice = getattr(args, "effort", None)
            compact = getattr(args, "compact", False)
            semantic = getattr(args, "semantic", False)

            res = rag_engine.query(
                prompt,
                use_ai=use_ai,
                provider_name=provider_choice,
                model_name=model_choice,
                llama_url=llama_url,
                char_id=char_choice,
                effort_level=effort_choice,
                enable_semantic=semantic
            )
            render_rag_result_rich(res, show_context=True, compact=compact)

    elif args.command == "plugin":
        from sr6core.plugin import print_plugin_status_rich, install_global_plugin, configure_repo_plugin_inheritance
        if args.subcommand == "install":
            ok, msg = install_global_plugin(symlink=args.symlink, force=args.force)
            if ok:
                print(f"[OK] {msg}")
            else:
                print(f"[Error] {msg}")
        elif args.subcommand == "init-repo":
            ok, msg = configure_repo_plugin_inheritance(args.path)
            if ok:
                print(f"[OK] {msg}")
            else:
                print(f"[Error] {msg}")
        else:
            print_plugin_status_rich()

    elif args.command == "evaluate":
        _execute_lint_command(args)

    elif args.command == "validate-dossier":
        from sr6core.validation import DossierValidator
        validator = DossierValidator()
        target_chars = [args.char_id] if args.char_id else [c["id"] for c in cm.list_characters() if c.get("exists")]
        has_errors = False
        for cid in target_chars:
            res = validator.validate_character(cid)
            print(validator.format_cli_report(res))
            if not res.get("valid", False):
                has_errors = True
        if args.strict and has_errors:
            sys.exit(1)

    elif args.command == "ledger":
        from sr6core.ledger.parser import parse_combat_ledger_prose, format_ledger_patch_markdown
        if args.subcommand == "parse" or not args.subcommand:
            report = parse_combat_ledger_prose(args.target)
            print(f"\n{format_ledger_patch_markdown(report)}\n")

    elif args.command == "vault":
        from sr6core.vault import (
            atomize_vault,
            audit_vault,
            import_web_faq,
        )
        from sr6core.vault.pdf_converter import batch_convert_pdfs, convert_pdf_to_md
        from sr6core.rules.db import DEFAULT_VAULT_DIR, DEFAULT_CONVERTED_DIR, DEFAULT_DB_PATH, DEFAULT_PDF_DIR

        if args.subcommand == "import-faq":
            print(f"Importing FAQ from '{args.url}' (or local source: {args.html})...")
            try:
                cnt, full_md, vault_d = import_web_faq(url=args.url, html_source=args.html)
                print(f"[OK] Ingested & atomized {cnt} FAQ rules into '{vault_d}'")
                print(f"     Full document saved: '{full_md}'")
            except Exception as e:
                print(f"[Error] FAQ import failed: {e}")

        elif args.subcommand == "atomize":
            print(f"Atomizing rulebooks from '{DEFAULT_CONVERTED_DIR}' to '{DEFAULT_VAULT_DIR}'...")
            n_files, n_chunks = atomize_vault(single_file=args.single, clear_output=args.clear)
            print(f"[OK] Processed {n_files} files, generated {n_chunks} atomic rules.")

        elif args.subcommand == "audit":
            print(f"Auditing vault at '{DEFAULT_VAULT_DIR}'...")
            res = audit_vault(report_path=args.report)
            print(f"\n=== Vault Audit Results ===")
            print(f"  Valid Status        : {'PASS' if res['valid'] else 'FAIL'}")
            print(f"  Total Chunks        : {res['total_files']}")
            print(f"  Dangling Thoughts   : {res['dangling_thoughts_count']}")
            print(f"  Dangling Hyphens    : {res['dangling_hyphens_count']}")
            print(f"  Header-Only Chunks  : {res['header_only_count']}")
            print(f"  Isolated Entities   : {res['isolated_entities_count']}")
            print(f"  Micro Chunks (<100) : {res['micro_chunks_count']}")
            print(f"  Monolith Chunks     : {res['monolith_chunks_count']}")
            if args.report:
                print(f"  Report Written To   : {args.report}")
            print()

        elif args.subcommand == "convert-pdf":
            in_dir = args.input_dir or DEFAULT_PDF_DIR
            out_dir = args.output_dir or DEFAULT_CONVERTED_DIR
            if args.single:
                pdf_p = os.path.join(in_dir, args.single)
                md_p = os.path.join(out_dir, os.path.splitext(args.single)[0] + ".md")
                ok, err = convert_pdf_to_md(
                    pdf_p,
                    md_p,
                    engine=args.engine,
                    use_cuda=args.cuda,
                    post_process=args.post_process
                )
                if ok:
                    print(f"[OK] Converted {args.single} -> {md_p} (engine: {args.engine}, cuda: {args.cuda})")
                else:
                    print(f"[Error] {err}")
            else:
                print(f"Converting PDFs from '{in_dir}' to '{out_dir}' (engine: {args.engine}, cuda: {args.cuda})...")
                succ, tot, errs = batch_convert_pdfs(
                    in_dir,
                    out_dir,
                    regenerate=args.regenerate,
                    engine=args.engine,
                    use_cuda=args.cuda,
                    curated_core_only=args.curated_core
                )
                print(f"[OK] Converted {succ}/{tot} PDF files.")
                for err in errs:
                    print(f"  - {err}")

        elif args.subcommand == "status" or not args.subcommand:
            import glob
            local_vault_count = len(glob.glob(os.path.join(DEFAULT_VAULT_DIR, "*.md"))) if os.path.exists(DEFAULT_VAULT_DIR) else 0
            local_conv_count = len(glob.glob(os.path.join(DEFAULT_CONVERTED_DIR, "*.md"))) if os.path.exists(DEFAULT_CONVERTED_DIR) else 0

            print("\n=== Shadowrun Rules Vault Status ===")
            print(f" Local Vault Path     : {DEFAULT_VAULT_DIR} ({local_vault_count:,} chunks)")
            print(f" Converted MD Path    : {DEFAULT_CONVERTED_DIR} ({local_conv_count:,} sourcebooks)")
            print(f" SQLite Index DB Path : {DEFAULT_DB_PATH} ({'EXISTS' if os.path.exists(DEFAULT_DB_PATH) else 'MISSING'})")
            print()

    elif args.command == "source":
        from sr6core.rules.source_explorer import search_source_book, format_source_results
        res = search_source_book(args.book, args.query, context_lines=args.context)
        if getattr(args, "json", False):
            import json
            print(json.dumps(res, indent=2))
        else:
            fmt = "compact" if getattr(args, "compact", False) else "markdown"
            print(format_source_results(res, fmt=fmt))

    elif args.command == "calc":
        from sr6core.rules.calculator import calculate_cyberlimb, calculate_ware, format_limb_calculation, format_ware_calculation
        if args.subcommand == "limb" or not args.subcommand:
            calc = calculate_cyberlimb(
                limb=args.limb,
                synthetic=not getattr(args, "obvious", False),
                grade=args.grade,
                adapsin=args.adapsin,
                agi_enhancement=args.agi,
                str_enhancement=args.str,
                armor_enhancement=args.armor,
                bulk_mod=args.bulk
            )
            print(format_limb_calculation(calc))
        elif args.subcommand == "ware":
            calc = calculate_ware(
                name=args.name,
                base_cost=args.cost,
                base_essence=args.essence,
                grade=args.grade,
                is_bioware=args.bioware,
                adapsin=args.adapsin
            )
            print(format_ware_calculation(calc))

        elif args.subcommand in ["efficiency", "eff", "tek"]:
            from sr6core.creation.efficiency import calculate_build_efficiency, format_efficiency_report
            res = calculate_build_efficiency(args.target)
            print(format_efficiency_report(res))

    elif args.command == "cheat":
        from sr6core.rules.cheatsheets import get_cheatsheet, format_cheatsheets_index
        if not args.topic:
            print(format_cheatsheets_index())
        else:
            cs = get_cheatsheet(args.topic)
            if cs:
                print(cs["content"])
            else:
                print(f"[Error] Unknown cheatsheet topic '{args.topic}'. Available: matrix, actions, monad, combat")

    elif args.command == "ci":
        import subprocess
        import json
        import time

        commit_sha = args.commit
        if not commit_sha:
            try:
                commit_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
            except Exception:
                commit_sha = ""

        short_sha = commit_sha[:7] if commit_sha else "latest"
        print(f"Monitoring GitHub Actions for commit: {short_sha}")

        start_time = time.time()
        timeout = args.timeout
        interval = args.interval

        while True:
            cmd = ["gh", "run", "list"]
            if commit_sha:
                cmd.extend(["--commit", commit_sha])
            cmd.extend(["--json", "databaseId,name,status,conclusion,url"])

            try:
                out = subprocess.check_output(cmd, text=True)
                runs = json.loads(out)
            except Exception as e:
                print(f"[Warning] Failed to fetch GitHub Actions runs: {e}")
                runs = []

            if not runs:
                print("No workflow runs found yet for this commit. Waiting...")
            else:
                completed = [r for r in runs if r.get("status") == "completed"]
                in_progress = [r for r in runs if r.get("status") != "completed"]

                for r in runs:
                    status = r.get("status")
                    conc = r.get("conclusion") or "running"
                    name = r.get("name")
                    print(f"  • {name}: {status} ({conc})")

                if args.action != "wait" or not in_progress:
                    failed = [r for r in completed if r.get("conclusion") not in ["success", "skipped"]]
                    if failed:
                        print(f"\n[CI FAILURE] {len(failed)} workflow(s) failed.")
                        sys.exit(1)
                    elif not in_progress:
                        print("\n[CI SUCCESS] All workflows completed successfully!")
                        sys.exit(0)
                    else:
                        sys.exit(0)

            elapsed = time.time() - start_time
            if elapsed >= timeout:
                print(f"\n[Timeout] Exceeded {timeout}s waiting for CI runs.")
                sys.exit(1)

            time.sleep(interval)

    elif args.command in ["transcribe", "session"]:
        from sr6core.session import transcribe_session_audio, download_session_audio, ingest_session_recording
        if args.command == "transcribe" or getattr(args, "subcommand", None) == "transcribe":
            transcribe_session_audio(
                audio_path=args.target,
                model_size=args.model,
                device=args.device,
                char_id=getattr(args, "char", None),
                session_title=getattr(args, "title", None),
                output_dir=getattr(args, "output", None)
            )
        elif getattr(args, "subcommand", None) == "ingest":
            ingest_session_recording(
                media_path=args.target,
                char_id=args.char,
                mission_id=args.mission,
                title=getattr(args, "title", None),
                model_size=args.model,
                device=args.device,
            )
        elif getattr(args, "subcommand", None) == "download":
            download_session_audio(
                url=args.url,
                output_dir=args.output,
                filename_stem=getattr(args, "name", None)
            )
        elif getattr(args, "subcommand", None) == "audit-rolls":
            from sr6core.publishing.roll_auditor import audit_roll20_chat_log, format_roll_audit_markdown
            import json
            res = audit_roll20_chat_log(args.char_id, args.chat_log)
            if getattr(args, "json", False):
                print(json.dumps(res, indent=2))
            else:
                print(format_roll_audit_markdown(res))

        elif getattr(args, "subcommand", None) == "log":
            from sr6core.character.session_logger import log_session_entry
            res = log_session_entry(
                char_id=args.char_id,
                mission_code=args.mission,
                karma=args.karma,
                nuyen=args.nuyen,
                date_str=args.date,
                gm=args.gm,
                difficulty=args.difficulty,
                rep=args.rep,
                gm_credit=args.gm_credit,
                favors=args.favors,
                notes=args.notes,
                allow_replay=args.allow_replay,
                dry_run=args.dry_run,
            )
            tag = "[DRY RUN]" if res["dry_run"] else "[OK]"
            print(f"{tag} Logged {res['mission_code']} -> {res['log_path']} (rent_due={res['rent_due']})")
            if res["dry_run"]:
                print(res["block"])



if __name__ == "__main__":
    main()
