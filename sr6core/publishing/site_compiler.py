"""
Pure-Python Portfolio & Astro Data Compiler for SR6 Core (`sr6 site-data`).

Replaces the 5 slow Quarto + Jupyter + Pandoc book renders with a single <1.5s
in-process Python compilation pass that outputs pre-computed JSON datasets to
`web/src/generated/` and copies character static assets (`images`, `media`, `output`)
into `web/public/`.
"""

from __future__ import annotations

import contextlib
import html
import io
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import yaml
from markdown_it import MarkdownIt

from sr6core.character.ledger import reset_log_state
from sr6core.character.manager import CharacterManager
from sr6core.character.mechanical_plan import evaluate_mechanical_plan
from sr6core.publishing.campaign_roadmap import build_campaign_roadmap_data
from sr6core.publishing.virtual_character import discover_virtual_builds


def _slugify_heading(text: str) -> str:
    clean = re.sub(r"<[^>]+>", "", text)
    clean = re.sub(r"[`*_~]", "", clean)
    clean = re.sub(r"[^a-zA-Z0-9\s\-]", "", clean).strip().lower()
    return re.sub(r"[\s\-]+", "-", clean) or "section"


def _strip_frontmatter(text: str) -> Tuple[Dict[str, Any], str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    raw_fm = text[3:end]
    body = text[end + 4 :].lstrip("\r\n")
    try:
        fm = yaml.safe_load(raw_fm) or {}
    except Exception:
        fm = {}
    return (fm if isinstance(fm, dict) else {}), body


def _evaluate_qmd_python(markdown_text: str, file_dir: Path, ns: Dict[str, Any]) -> str:
    """
    Execute ```{python} ... ``` code blocks and inline `{python} expr` snippets
    inside `ns` with `cwd` & `sys.path` set to `file_dir`.
    """
    prev_cwd = Path.cwd()
    dir_str = str(file_dir.resolve())
    inserted_path = False
    if dir_str not in sys.path:
        sys.path.insert(0, dir_str)
        inserted_path = True

    block_re = re.compile(r"```\{python\}\s*\n(.*?)```", re.DOTALL)
    inline_re = re.compile(r"`\{python\}\s+([^`]+?)`")

    try:
        os.chdir(dir_str)

        def _run_block(match: re.Match[str]) -> str:
            code = match.group(1)
            include_out = True
            for line in code.splitlines():
                s = line.strip()
                if not s.startswith("#|"):
                    break
                if re.search(r"#\|\s*include:\s*false", s, re.I):
                    include_out = False
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    exec(compile(code, "<qmd_block>", "exec"), ns)
            except Exception as exc:
                return f"<!-- python block warning: {html.escape(str(exc))} -->"
            if not include_out:
                return ""
            out = buf.getvalue()
            return out

        step1 = block_re.sub(_run_block, markdown_text)

        def _run_inline(match: re.Match[str]) -> str:
            expr = match.group(1).strip()
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    val = eval(compile(expr, "<qmd_inline>", "eval"), ns)
            except Exception:
                try:
                    with contextlib.redirect_stdout(buf):
                        exec(compile(expr, "<qmd_inline_exec>", "exec"), ns)
                    val = buf.getvalue().strip()
                except Exception as exc:
                    return f"[{exc}]"
            printed = buf.getvalue().strip()
            if val is None:
                return printed
            return str(val)

        return inline_re.sub(_run_inline, step1)
    finally:
        os.chdir(prev_cwd)
        if inserted_path and dir_str in sys.path:
            sys.path.remove(dir_str)


def _transform_quarto_syntax(md_text: str) -> str:
    """
    Transform Quarto raw `{=html}` blocks and inline spans, `:::` fenced divs
    (callouts, grids, cyber-cards, panel-tabsets, inline `style`), Pandoc `{...}`
    image/link attributes, and `.qmd`/`.md` internal links.
    """
    # 1. Unwrap ```{=html} ... ``` into raw HTML blocks surrounded by blank lines
    md_text = re.sub(
        r"```\{=html\}\s*\n(.*?)```",
        lambda m: f"\n\n{m.group(1).strip()}\n\n",
        md_text,
        flags=re.DOTALL,
    )

    # 2. Unwrap inline Pandoc raw HTML spans (`<tag>...</tag>`{=html}) outside fenced code blocks
    inline_html_re = re.compile(r"`([^`\n]+)`\{=html\}")
    fence_split_re = re.compile(r"(^[ \t]{0,3}```[^\n]*\n[\s\S]*?^[ \t]{0,3}```[ \t\r]*$)", re.MULTILINE)
    md_parts = fence_split_re.split(md_text)
    for i in range(0, len(md_parts), 2):
        md_parts[i] = inline_html_re.sub(lambda m: m.group(1), md_parts[i])
    md_text = "".join(md_parts)

    # 3. Pandoc image attributes: ![alt](src){width="95%" fig-align="center"}
    def _replace_img_attrs(m: re.Match[str]) -> str:
        alt, src, attrs = m.group(1), m.group(2), m.group(3)
        w_m = re.search(r'width=["\']?([^"\'\s}]+)["\']?', attrs)
        if w_m:
            w_val = w_m.group(1)
            if re.fullmatch(r"\d+(?:\.\d+)?", w_val):
                w_val = f"{w_val}px"
            w_style = f"max-width:{w_val};width:100%;"
        else:
            w_style = "max-width:100%;"
        align_cls = " sr6-fig-center" if "center" in attrs else ""
        cap = f"<figcaption>{html.escape(alt)}</figcaption>" if alt and len(alt) < 140 else ""
        return (
            f'\n<figure class="sr6-figure{align_cls}">'
            f'<img src="{src}" alt="{html.escape(alt)}" style="{w_style}" loading="lazy" />'
            f"{cap}</figure>\n"
        )

    md_text = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)\{([^}]+)\}", _replace_img_attrs, md_text)

    # 4. Rewrite relative `.qmd` / `.md` hrefs (excluding `output/roll20/*_macros.md` & external URLs) to `.html`
    #    Run before link-attribute expansion so attributed links (`[Label](doc.md){.btn}`) are rewritten too.
    def _rewrite_md_link(m: re.Match[str]) -> str:
        prefix, path_part, anchor = m.group(1), m.group(2), m.group(3) or ""
        if path_part.startswith(("http://", "https://", "mailto:", "file:")):
            return m.group(0)
        if "output/roll20/" in path_part:
            return m.group(0)
        new_path = re.sub(r"\.(?:qmd|md)$", ".html", path_part)
        return f"{prefix}({new_path}{anchor})"

    md_text = re.sub(r"(\[[^\]]*\])\(([^)#\s]+\.(?:qmd|md))(#[^)\s]+)?\)", _rewrite_md_link, md_text)

    # 5. Pandoc link attributes: [Label](href){.btn .btn-primary target="_blank" download="..."}
    def _replace_link_attrs(m: re.Match[str]) -> str:
        label_md, href, attrs = m.group(1), m.group(2), m.group(3)
        classes = ["sr6-btn" if ".btn" in attrs else ""]
        if ".btn-primary" in attrs:
            classes.append("sr6-btn-primary")
        elif ".btn-outline" in attrs or ".btn-secondary" in attrs:
            classes.append("sr6-btn-secondary")
        cls_attr = f' class="{" ".join(c for c in classes if c)}"' if any(classes) else ""
        tgt_m = re.search(r'target=["\']([^"\']+)["\']', attrs)
        tgt_attr = f' target="{tgt_m.group(1)}" rel="noopener"' if tgt_m else ""
        dl_m = re.search(r'download(?:=["\']([^"\']*)["\'])?', attrs)
        dl_attr = f' download="{dl_m.group(1) or ""}"' if dl_m else ""
        clean_lbl = re.sub(r"`([^`]+)`", r"<code>\1</code>", label_md)
        return f'<a href="{href}"{cls_attr}{tgt_attr}{dl_attr}>{clean_lbl}</a>'

    md_text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)\{([^}]+)\}", _replace_link_attrs, md_text)

    # 6. Parse Quarto `:::` fenced divs with a stack
    lines = md_text.splitlines()
    out_lines: List[str] = []
    stack: List[str] = []
    in_code_fence = False

    open_re = re.compile(r"^(:{3,})\s*\{([^}]*)\}\s*$")
    close_re = re.compile(r"^(:{3,})\s*$")

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code_fence = not in_code_fence
            out_lines.append(line)
            continue
        if in_code_fence:
            out_lines.append(line)
            continue

        m_open = open_re.match(stripped)
        if m_open:
            spec = m_open.group(2)
            style_m = re.search(r'\bstyle=(?:"([^"]*)"|\'([^\']*)\')', spec)
            spec_no_attrs = re.sub(r'\b[a-zA-Z_:][\w:.-]*=(?:"[^"]*"|\'[^\']*\')', "", spec)
            classes = [c.lstrip(".") for c in re.findall(r"\.[a-zA-Z0-9_\-]+", spec_no_attrs)]
            div_cls = ["sr6-block"]
            if any(c.startswith("callout-") for c in classes):
                ctype = next(c.split("-", 1)[1] for c in classes if c.startswith("callout-"))
                div_cls.extend(["sr6-callout", f"sr6-callout-{ctype}"])
            if "cyber-card" in classes:
                div_cls.append("sr6-cyber-card")
            if "grid" in classes:
                div_cls.append("sr6-grid")
            for gc in classes:
                if gc.startswith("g-col-"):
                    div_cls.append(f"sr6-{gc}")
            if "panel-tabset" in classes:
                div_cls.append("sr6-tabset")
            if "mefeed-album" in classes:
                div_cls.append("sr6-mefeed-album")
            style_val = (style_m.group(1) if style_m.group(1) is not None else style_m.group(2)) if style_m else ""
            style_attr = f' style="{html.escape(style_val, quote=True)}"' if style_val else ""
            stack.append("div")
            out_lines.append(f'\n<div class="{" ".join(div_cls)}"{style_attr}>\n')
            continue

        m_close = close_re.match(stripped)
        if m_close and stack:
            stack.pop()
            out_lines.append("\n</div>\n")
            continue

        # Strip explicit `{#heading-id}` suffixes from Markdown headings and emit clean anchor IDs later
        out_lines.append(line)

    while stack:
        stack.pop()
        out_lines.append("\n</div>\n")

    return "\n".join(out_lines)


def _protect_math_spans(md_body: str) -> Tuple[str, List[str]]:
    """Replace LaTeX math spans outside fenced/inline code with placeholders so markdown-it won't mangle them."""
    placeholders: List[str] = []

    def _stash(raw: str) -> str:
        idx = len(placeholders)
        placeholders.append(raw)
        return f"SR6MATHBLOCK{idx}END"

    # Protect fenced code blocks and inline code spans while scanning outside them
    code_split_re = re.compile(r"(```[\s\S]*?```|`[^`\n]+`)")
    display_math_re = re.compile(r"\$\$[\s\S]+?\$\$")
    inline_math_re = re.compile(r"(?<!\\)\$(?!\s)([^\$\n]+?)(?<!\s)(?<!\\)\$(?!\d)")

    parts = code_split_re.split(md_body)
    for i in range(0, len(parts), 2):
        seg = parts[i]
        seg = display_math_re.sub(lambda m: _stash(m.group(0)), seg)
        seg = inline_math_re.sub(lambda m: _stash(m.group(0)), seg)
        parts[i] = seg

    return "".join(parts), placeholders


def _render_markdown_with_toc(md_body: str) -> Tuple[str, str, List[Dict[str, Any]]]:
    """Render Markdown to HTML via `markdown-it-py`, extract page H1 title, and inject H2/H3 anchor IDs for TOC."""
    protected_md, math_spans = _protect_math_spans(md_body)
    md = MarkdownIt("commonmark", {"html": True, "typographer": True}).enable("table").enable("strikethrough")
    raw_html = md.render(protected_md)
    for idx, raw_math in enumerate(math_spans):
        raw_html = raw_html.replace(f"SR6MATHBLOCK{idx}END", html.escape(raw_math, quote=False))

    toc: List[Dict[str, Any]] = []
    seen_ids: Dict[str, int] = {}
    page_title = ""

    def _inject_heading_id(m: re.Match[str]) -> str:
        nonlocal page_title
        lvl = int(m.group(1))
        inner = m.group(2).strip()
        # Extract explicit `{#custom-id}` if present
        custom_m = re.search(r"\s*\{#([a-zA-Z0-9_\-]+)\}\s*$", inner)
        if custom_m:
            hid = custom_m.group(1)
            inner = inner[: custom_m.start()].strip()
        else:
            hid = _slugify_heading(inner)

        count = seen_ids.get(hid, 0)
        seen_ids[hid] = count + 1
        if count > 0:
            hid = f"{hid}-{count}"

        plain_txt = html.unescape(re.sub(r"<[^>]+>", "", inner)).strip()
        if lvl == 1 and not page_title:
            page_title = plain_txt
        elif lvl in (2, 3) and plain_txt:
            toc.append({"level": lvl, "id": hid, "text": plain_txt})

        return f'<h{lvl} id="{hid}">{inner}</h{lvl}>'

    final_html = re.sub(r"<h([1-4])>(.*?)</h\1>", _inject_heading_id, raw_html, flags=re.DOTALL)
    return final_html, page_title, toc


def _compile_contacts_directory(char_id: str, char_data: Dict[str, Any]) -> Dict[str, Any]:
    """Build structured Contact Network, Favor Point (`FP`), and MUG/Coven Decay directory."""
    raw_contacts = char_data.get("contacts") or {}
    c_iter = raw_contacts.values() if isinstance(raw_contacts, dict) else raw_contacts

    pos_quals = {
        str(q.get("name", q) if isinstance(q, dict) else q).lower()
        for q in ((char_data.get("qualities") or {}).get("positive") or [])
    }
    has_candle = any("candle in the dark" in q for q in pos_quals)
    has_fast_friend = any("fast friend" in q for q in pos_quals)

    entries: List[Dict[str, Any]] = []
    regions_set = set()
    domains_set = set()
    total_fp = 0

    for c in c_iter:
        if not isinstance(c, dict):
            continue
        name = str(c.get("name") or c.get("canonical_name") or "").strip()
        if not name:
            continue
        role = str(c.get("type") or c.get("archetype") or "Contact").strip()
        region = str(c.get("region") or "GEN").strip()
        types = [str(t).strip() for t in (c.get("types") or []) if str(t).strip()]
        if not types:
            for guess in ("Matrix", "Corporate", "Government", "Criminal", "Magic", "Street", "Engineering", "Media"):
                if guess.lower() in role.lower():
                    types.append(guess)
        is_group = any(k in f"{name} {role}".lower() for k in ("mug", "conclave", "coven", "group", "network"))
        base_l = int(c.get("loyalty") or 1)
        eff_l = (base_l + 2) if (has_candle and not is_group) else base_l
        conn = int(c.get("connection") or c.get("influence") or 1)
        fp = int(c.get("favors") or 0)
        total_fp += fp
        regions_set.add(region)
        for t in types:
            domains_set.add(t)

        notes = str(c.get("notes") or c.get("description") or "").strip()
        clean_notes = " | ".join(
            p.strip()
            for p in notes.split("|")
            if p.strip() and not p.strip().lower().startswith(("uses:", "types:"))
        )

        entries.append(
            {
                "name": name,
                "role": role,
                "region": region,
                "domains": types,
                "is_group": is_group,
                "connection": conn,
                "base_loyalty": base_l,
                "effective_loyalty": eff_l,
                "social_dice_pool": conn + eff_l,
                "favors": fp,
                "notes": clean_notes,
                "history": [str(h) for h in (c.get("history") or [])],
            }
        )

    entries.sort(key=lambda x: (-x["favors"], -x["connection"], x["name"].lower()))
    return {
        "char_id": char_id,
        "total_contacts": len(entries),
        "total_favors": total_fp,
        "has_candle_in_the_darkness": has_candle,
        "has_fast_friend": has_fast_friend,
        "regions": sorted(regions_set),
        "domains": sorted(domains_set),
        "contacts": entries,
    }


def _compile_mefeed_data(ashe_dir: Path, ns: Dict[str, Any]) -> Dict[str, Any]:
    """Load structured `data/discography.yaml` and split `chapters/mefeed.qmd` into filterable feed post cards."""
    disco_path = ashe_dir / "data" / "discography.yaml"
    disco = yaml.safe_load(disco_path.read_text(encoding="utf-8")) if disco_path.is_file() else {"profile": {}, "tracks": []}

    mefeed_path = ashe_dir / "chapters" / "mefeed.qmd"
    posts: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    if mefeed_path.is_file():
        _, raw_body = _strip_frontmatter(mefeed_path.read_text(encoding="utf-8"))
        eval_body = _evaluate_qmd_python(raw_body, mefeed_path.parent, ns)
        # Split by `## ` top-level sections, skipping the Pinned tracklist table (rendered natively from discography.yaml!)
        chunks = re.split(r"(?m)^##\s+", eval_body)
        for idx, chunk in enumerate(chunks[1:], 1):
            lines = chunk.splitlines()
            raw_title = lines[0].strip()
            if "pinned:" in raw_title.lower() and "indigo & gold" in raw_title.lower():
                continue
            body_md = "\n".join(lines[1:]).strip()
            transformed = _transform_quarto_syntax(body_md)
            post_html, _, _ = _render_markdown_with_toc(transformed)
            plain_title = re.sub(r"[`*_]", "", raw_title).strip()
            low_blob = f"{plain_title} {body_md}".lower()
            tags: List[str] = []
            if "sr6-mefeed-album" in transformed:
                tags.append("Photo Album")
            if "<video" in low_blob or ".mp4" in low_blob:
                tags.append("Music Video")
            if "<audio" in low_blob or ".m4a" in low_blob or "single" in low_blob or "album cut" in low_blob:
                tags.append("Music")
            if "drama" in low_blob or "date" in low_blob:
                tags.append("ShadowSEA Drama")
            if any(code in low_blob for code in ("srm", "pm ", "cmp", "2081", "2083")):
                tags.append("Run Fallout")
            if "vault" in low_blob or "rei-oniisama" in low_blob:
                tags.append("From the Vault")
            if not tags:
                tags.append("Feed Update")

            base_id = _slugify_heading(plain_title) or f"post-{idx}"
            post_id = base_id
            n_dup = 2
            while post_id in seen_ids:
                post_id = f"{base_id}-{n_dup}"
                n_dup += 1
            seen_ids.add(post_id)

            posts.append(
                {
                    "id": post_id,
                    "title": plain_title,
                    "tags": tags,
                    "html": post_html,
                }
            )

    return {
        "profile": disco.get("profile") or {},
        "tracks": disco.get("tracks") or [],
        "posts": posts,
    }


def _parse_book_manifest(book_dir: Path, url_prefix: str) -> Tuple[str, List[Dict[str, Any]]]:
    """Read `_quarto.yml` and return `(book_title, ordered_chapter_entries)`."""
    q_path = book_dir / "_quarto.yml"
    if not q_path.is_file():
        return book_dir.name, []
    cfg = yaml.safe_load(q_path.read_text(encoding="utf-8")) or {}
    book_cfg = cfg.get("book") or {}
    book_title = str(book_cfg.get("title") or book_dir.name)
    entries: List[Dict[str, Any]] = []

    def _add_file(rel_file: str, part_name: str) -> None:
        rel_norm = rel_file.replace("\\", "/")
        src = book_dir / rel_norm
        if not src.is_file():
            return
        route_rel = re.sub(r"\.(?:qmd|md)$", "", rel_norm)
        route = f"{url_prefix}/{route_rel}.html"
        entries.append(
            {
                "rel_file": rel_norm,
                "src_path": src,
                "part": part_name,
                "route": route,
                "route_slug": f"{url_prefix.strip('/')}/{route_rel}",
            }
        )

    for item in book_cfg.get("chapters") or []:
        if isinstance(item, str):
            _add_file(item, "Overview")
        elif isinstance(item, dict) and "part" in item:
            pname = str(item["part"])
            for sub in item.get("chapters") or []:
                if isinstance(sub, str):
                    _add_file(sub, pname)

    return book_title, entries


PUBLIC_MEDIA_EXTENSIONS = {".m4a", ".mp3", ".mp4", ".webm", ".ogg", ".webp", ".vtt"}


def _copy_tree_contents(src_dir: Path, dst_dir: Path, exclude_dirs: Optional[set[str]] = None) -> None:
    if not src_dir.is_dir():
        return
    dst_dir.mkdir(parents=True, exist_ok=True)
    skip = exclude_dirs or set()
    for item in src_dir.iterdir():
        if item.name in skip:
            continue
        target = dst_dir / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True)
        else:
            shutil.copy2(item, target)


def _copy_public_media_assets(src_dir: Path, dst_dir: Path) -> None:
    """Copy only top-level playable media deliverables to web/public (never scripts, .svp, or scratch dirs)."""
    if not src_dir.is_dir():
        return
    dst_dir.mkdir(parents=True, exist_ok=True)
    for item in src_dir.iterdir():
        if item.is_file() and item.suffix.lower() in PUBLIC_MEDIA_EXTENSIONS:
            shutil.copy2(item, dst_dir / item.name)


def compile_astro_site_data(
    workspace_root: Optional[str] = None,
    generated_dir: Optional[str] = None,
    public_dir: Optional[str] = None,
    copy_public_assets: bool = True,
) -> Dict[str, Any]:
    """
    Compile all SR6 character portfolios, narrative chapters, mechanical plans,
    campaign roadmaps, contact directories, MeFeed tracks, and static assets for Astro.
    """
    root = Path(workspace_root or Path(__file__).resolve().parents[2])
    gen_out = Path(generated_dir or (root / "web" / "src" / "generated"))
    pub_out = Path(public_dir or (root / "web" / "public"))
    gen_out.mkdir(parents=True, exist_ok=True)
    if copy_public_assets:
        pub_out.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(pub_out / "characters", ignore_errors=True)

    cm = CharacterManager()
    discovered = cm.discover_characters()

    # Portfolio configuration (canonical URL prefixes matching GitHub Pages routes)
    portfolio_specs = [
        {"id": "AshE", "dir": root / "characters" / "AshE", "url_prefix": "/characters/AshE", "group": "active", "accent": "#a855f7"},
        {"id": "velvet", "dir": root / "characters" / "velvet", "url_prefix": "/characters/velvet", "group": "active", "accent": "#f59e0b"},
        {"id": "reiko", "dir": root / "characters" / "reiko", "url_prefix": "/characters/reiko", "group": "retired", "accent": "#06b6d4"},
        {"id": "venn", "dir": root / "characters" / "lab" / "venn", "url_prefix": "/characters/venn", "group": "lab", "accent": "#10b981"},
        {"id": "lab", "dir": root / "characters" / "lab", "url_prefix": "/characters/lab", "group": "lab", "accent": "#6366f1"},
    ]

    portfolios_out: List[Dict[str, Any]] = []
    all_pages: List[Dict[str, Any]] = []
    plans_out: Dict[str, Any] = {}
    roadmaps_out: Dict[str, Any] = {}
    contacts_out: Dict[str, Any] = {}
    mefeed_out: Dict[str, Any] = {}

    for pspec in portfolio_specs:
        pid = pspec["id"]
        bdir = pspec["dir"]
        url_prefix = pspec["url_prefix"]
        if not bdir.is_dir():
            continue

        cinfo = discovered.get(pid, {})
        cdata = (cinfo.get("data") or cm.get_character_data(pid) or {}) if pid != "lab" else {}
        ident = cdata.get("identity") or {}
        cfg_meta = cinfo.get("config") or {}

        # Pre-compute rich analytics for character portfolios
        has_plan = False
        if pid in ("AshE", "velvet"):
            try:
                plan_eval = evaluate_mechanical_plan(pid)
                if plan_eval.get("has_plan"):
                    plans_out[pid] = plan_eval
                    has_plan = True
            except Exception:
                pass

        has_roadmap = False
        if pid in ("AshE", "velvet", "reiko"):
            try:
                roadmaps_out[pid] = build_campaign_roadmap_data(pid)
                has_roadmap = True
            except Exception:
                pass

        has_contacts = False
        if cdata.get("contacts"):
            contacts_out[pid] = _compile_contacts_directory(pid, cdata)
            has_contacts = contacts_out[pid]["total_contacts"] > 0

        book_title, raw_entries = _parse_book_manifest(bdir, url_prefix)

        # Pre-warm Trio ledger state in order (`build` -> `purchases` -> `log`) so `state['Karma']` & `state['Nuyen']` are exact
        reset_log_state()
        shared_trio_ns: Dict[str, Any] = {"__name__": "__qmd__"}
        trio_rel_set = {"core/character_build.qmd", "core/character_purchases.qmd", "core/character_log.qmd"}
        trio_rendered_md: Dict[str, str] = {}
        for t_rel in ("core/character_build.qmd", "core/character_purchases.qmd", "core/character_log.qmd"):
            t_path = bdir / t_rel
            if t_path.is_file():
                _, t_body = _strip_frontmatter(t_path.read_text(encoding="utf-8"))
                trio_rendered_md[t_rel] = _evaluate_qmd_python(t_body, t_path.parent, shared_trio_ns)

        if pid == "AshE":
            mefeed_out["AshE"] = _compile_mefeed_data(bdir, {"__name__": "__qmd__"})

        # Build navigation & page entries (injecting Mechanical Plan & Contacts interactive pages into Core Character!)
        book_pages: List[Dict[str, Any]] = []
        inserted_specials = False

        for ent in raw_entries:
            rel_f = ent["rel_file"]
            src_p: Path = ent["src_path"]

            # Determine if this page uses a dedicated rich Astro view component
            special_view = ""
            if rel_f == "chapters/campaign_roadmap.qmd" and has_roadmap:
                special_view = "roadmap"
            elif rel_f == "chapters/mefeed.qmd" and pid == "AshE":
                special_view = "mefeed"

            fm, raw_md = _strip_frontmatter(src_p.read_text(encoding="utf-8"))
            if special_view:
                page_html = ""
                h1_title = "Campaign Roadmap & Missions" if special_view == "roadmap" else "@AshE_Official // MeFeed Hub"
                toc: List[Dict[str, Any]] = (
                    [{"level": 2, "id": p["id"], "text": p["title"]} for p in mefeed_out.get("AshE", {}).get("posts", [])]
                    if special_view == "mefeed"
                    else []
                )
            else:
                if rel_f in trio_rendered_md:
                    eval_md = trio_rendered_md[rel_f]
                elif src_p.suffix.lower() == ".qmd":
                    eval_md = _evaluate_qmd_python(raw_md, src_p.parent, {"__name__": "__qmd__"})
                else:
                    eval_md = raw_md
                clean_md = _transform_quarto_syntax(eval_md)
                page_html, h1_title, toc = _render_markdown_with_toc(clean_md)

            title_out = str(fm.get("title") or h1_title or Path(rel_f).stem.replace("_", " ").title())
            if rel_f == "index.qmd":
                title_out = "Dossier Overview" if pid != "lab" else "Character Lab Hub"

            book_pages.append(
                {
                    "char_id": pid,
                    "part": ent["part"],
                    "title": title_out,
                    "route": ent["route"],
                    "slug": ent["route_slug"],
                    "special_view": special_view,
                    "toc": toc,
                    "html": page_html,
                }
            )

            # Right after `character_sheet.qmd` (or `campaign_roadmap.qmd`), inject Mechanical Plan & Contacts views!
            anchor_rel = "chapters/campaign_roadmap.qmd" if any(e["rel_file"] == "chapters/campaign_roadmap.qmd" for e in raw_entries) else "chapters/character_sheet.qmd"
            if not inserted_specials and rel_f == anchor_rel:
                inserted_specials = True
                if has_plan:
                    book_pages.append(
                        {
                            "char_id": pid,
                            "part": ent["part"],
                            "title": "Mechanical Plan & Deltas",
                            "route": f"{url_prefix}/chapters/mechanical_plan.html",
                            "slug": f"{url_prefix.strip('/')}/chapters/mechanical_plan",
                            "special_view": "mechanical_plan",
                            "toc": [],
                            "html": "",
                        }
                    )
                if has_contacts:
                    book_pages.append(
                        {
                            "char_id": pid,
                            "part": ent["part"],
                            "title": f"Contact & Favor Network ({contacts_out[pid]['total_contacts']})",
                            "route": f"{url_prefix}/chapters/contacts.html",
                            "slug": f"{url_prefix.strip('/')}/chapters/contacts",
                            "special_view": "contacts",
                            "toc": [],
                            "html": "",
                        }
                    )

        # Attach prev / next chapter navigation across the book
        for i, bp in enumerate(book_pages):
            bp["prev"] = {"title": book_pages[i - 1]["title"], "route": book_pages[i - 1]["route"]} if i > 0 else None
            bp["next"] = {"title": book_pages[i + 1]["title"], "route": book_pages[i + 1]["route"]} if i + 1 < len(book_pages) else None

        # Session transcripts and Roll20 chat logs are kept local-only (not compiled or published)
        session_pages: List[Dict[str, Any]] = []

        # Point roadmap artifact `rel_path` links to `.html` pages
        if pid in roadmaps_out:
            for sec in roadmaps_out[pid]["sections"]:
                for arc in sec["arcs"]:
                    for m in arc["missions"]:
                        for art in m["artifacts"]:
                            art["html_route"] = f"{url_prefix}/{re.sub(r'\.md$', '.html', art['rel_path'])}"

        # Build sidebar navigation grouped by `part`
        nav_parts: List[Dict[str, Any]] = []
        part_map: Dict[str, List[Dict[str, str]]] = {}
        for bp in book_pages:
            if bp.get("unlisted"):
                continue
            p_key = bp["part"]
            if p_key not in part_map:
                part_map[p_key] = []
                nav_parts.append({"part": p_key, "items": part_map[p_key]})
            part_map[p_key].append({"title": bp["title"], "route": bp["route"], "special_view": bp["special_view"]})

        # Discover PDF & Roll20 download links
        virtuals = discover_virtual_builds(str(bdir))
        pdfs: List[Dict[str, str]] = []
        roll20s: List[Dict[str, str]] = []
        if virtuals:
            p_sheet = str(virtuals[0].get("primary_sheet_id") or "etain").lower()
            p_lbl = str(virtuals[0].get("primary_sheet_name") or "Étaín")
            v_ident = virtuals[0].get("identity") or {}
            v_sheet = str(v_ident.get("id") or "aisling").lower()
            v_lbl = str(v_ident.get("name") or "Aisling")
            pdfs = [
                {"label": f"{p_lbl} PDF", "href": f"{url_prefix}/output/pdf/{p_sheet}_sheet.pdf"},
                {"label": f"{v_lbl} PDF", "href": f"{url_prefix}/output/pdf/{v_sheet}_sheet.pdf"},
            ]
            roll20s = [
                {"label": f"{p_lbl} Roll20 JSON", "href": f"{url_prefix}/output/roll20/{p_sheet}_roll20.json"},
                {"label": f"{v_lbl} Roll20 JSON", "href": f"{url_prefix}/output/roll20/{v_sheet}_roll20.json"},
            ]
        elif pid != "lab":
            pdfs = [{"label": "PDF Sheet", "href": f"{url_prefix}/output/pdf/{pid}_sheet.pdf"}]
            roll20s = [{"label": "Roll20 JSON", "href": f"{url_prefix}/output/roll20/{pid}_roll20.json"}]

        portfolios_out.append(
            {
                "id": pid,
                "name": str(cfg_meta.get("name") or ident.get("name") or ("Character Lab" if pid == "lab" else pid.title())),
                "handle": str(cfg_meta.get("handle") or ident.get("handle") or pid),
                "book_title": book_title,
                "group": pspec["group"],
                "status": str(cfg_meta.get("status") or pspec["group"]),
                "role": str(cfg_meta.get("role") or ("Prototype Incubator & Benchmarks" if pid == "lab" else "")),
                "metatype": str(cfg_meta.get("metatype") or ident.get("metatype") or ""),
                "stream_or_tradition": str(cfg_meta.get("stream") or cfg_meta.get("tradition") or cfg_meta.get("mortype") or ""),
                "accent": pspec["accent"],
                "url_prefix": url_prefix,
                "home_route": f"{url_prefix}/index.html",
                "metrics": {
                    "karma": int(ident.get("karma") or 0),
                    "lifetime_karma": int(ident.get("lifetime_karma") or 0),
                    "nuyen": int(float(ident.get("nuyen") or 0)),
                    "lifetime_nuyen": int(float(ident.get("lifetime_nuyen") or 0)),
                    "grade": int(ident.get("submersion") or ident.get("initiation") or 0),
                    "grade_label": "Submersion" if ident.get("submersion") else ("Initiation" if ident.get("initiation") else ""),
                    "reputation": int(cdata.get("total_reputation") or 0),
                    "played_missions": roadmaps_out[pid]["played_count"] if pid in roadmaps_out else 0,
                    "core_plan_pct": plans_out[pid]["summary"]["core"]["overall_pct"] if pid in plans_out else None,
                    "narrative_chapters": sum(1 for bp in book_pages if "/narrative/" in bp["route"]),
                },
                "pdfs": pdfs,
                "roll20s": roll20s,
                "has_mefeed": pid == "AshE",
                "nav": nav_parts,
            }
        )

        all_pages.extend(book_pages)
        all_pages.extend(session_pages)

        # Copy static assets (`images`, `media`, `output`) into `web/public/<url_prefix>/`
        if copy_public_assets:
            target_pub = pub_out / url_prefix.strip("/")
            _copy_tree_contents(bdir / "images", target_pub / "images", exclude_dirs={"archive"})
            _copy_public_media_assets(bdir / "media", target_pub / "media")
            _copy_tree_contents(bdir / "output", target_pub / "output")
            if pid == "venn":
                _copy_tree_contents(bdir / "output", pub_out / "characters" / "lab" / "venn" / "output")
            if pid == "lab":
                for proto in ("cyber_monad", "mad_dalek"):
                    _copy_tree_contents(bdir / proto / "output", pub_out / "characters" / "lab" / proto / "output")

    # Compile standalone Reference Guide (`reference/anthrodrone_chassis_guide.md`)
    ref_guide = root / "reference" / "anthrodrone_chassis_guide.md"
    ref_page = None
    if ref_guide.is_file():
        _, ref_md = _strip_frontmatter(ref_guide.read_text(encoding="utf-8"))
        ref_html, ref_title, ref_toc = _render_markdown_with_toc(_transform_quarto_syntax(ref_md))
        ref_page = {
            "title": ref_title or "Anthrodrone Chassis Guide",
            "route": "/reference/anthrodrone_chassis_guide.html",
            "toc": ref_toc,
            "html": ref_html,
        }
        if copy_public_assets:
            (pub_out / "reference").mkdir(parents=True, exist_ok=True)
            shutil.copy2(ref_guide, pub_out / "reference" / "anthrodrone_chassis_guide.md")

    # Compile standalone Creative Reuse & AI Policy (`reference/creative_reuse_and_ai_policy.md`)
    policy_doc = root / "reference" / "creative_reuse_and_ai_policy.md"
    policy_page = None
    if policy_doc.is_file():
        _, pol_md = _strip_frontmatter(policy_doc.read_text(encoding="utf-8"))
        pol_html, pol_title, pol_toc = _render_markdown_with_toc(_transform_quarto_syntax(pol_md))
        policy_page = {
            "title": pol_title or "Use of Real World AI and My Creative Work",
            "route": "/reference/creative_reuse_and_ai_policy.html",
            "toc": pol_toc,
            "html": pol_html,
        }
        if copy_public_assets:
            (pub_out / "reference").mkdir(parents=True, exist_ok=True)
            shutil.copy2(policy_doc, pub_out / "reference" / "creative_reuse_and_ai_policy.md")

    # Write JSON datasets
    (gen_out / "portfolios.json").write_text(json.dumps(portfolios_out, indent=2, ensure_ascii=False), encoding="utf-8")
    (gen_out / "pages.json").write_text(json.dumps(all_pages, indent=2, ensure_ascii=False), encoding="utf-8")
    (gen_out / "plans.json").write_text(json.dumps(plans_out, indent=2, ensure_ascii=False), encoding="utf-8")
    (gen_out / "roadmaps.json").write_text(json.dumps(roadmaps_out, indent=2, ensure_ascii=False), encoding="utf-8")
    (gen_out / "contacts.json").write_text(json.dumps(contacts_out, indent=2, ensure_ascii=False), encoding="utf-8")
    (gen_out / "mefeed.json").write_text(json.dumps(mefeed_out, indent=2, ensure_ascii=False), encoding="utf-8")
    (gen_out / "reference.json").write_text(json.dumps(ref_page or {}, indent=2, ensure_ascii=False), encoding="utf-8")
    (gen_out / "reuse_policy.json").write_text(json.dumps(policy_page or {}, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "portfolios": len(portfolios_out),
        "pages": len(all_pages),
        "plans": list(plans_out.keys()),
        "roadmaps": list(roadmaps_out.keys()),
        "generated_dir": str(gen_out),
    }
