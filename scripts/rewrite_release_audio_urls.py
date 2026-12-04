#!/usr/bin/env python3
"""
Rewrite relative <audio src="...mp3"> tags in rendered HTML pages (or verify markdown refs)
to point directly to GitHub Release assets on `narrative-audio-v1`.

Keeps local markdown sources using relative `audio/<file>.mp3` paths for offline preview,
while eliminating hundreds of megabytes of duplicate MP3 files from the GitHub Pages `_site/` bundle.
"""

import argparse
import json
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path
from typing import Dict, List, Optional, Tuple


RELEASE_TAG = "narrative-audio-v1"
FALLBACK_BASE_URL = (
    "https://github.com/zeshanrajput/sr6-core/releases/download/narrative-audio-v1"
)
AUDIO_TAG_RE = re.compile(
    r'(<(?:audio|source)\b[^>]*?\bsrc=)(?:"([^"]+\.mp3)"|\'([^\']+\.mp3)\')',
    re.IGNORECASE,
)


def _normalize_stem(name: str) -> str:
    """Normalizes an MP3 filename stem to lowercase ASCII alphanumerics for fuzzy release matching."""
    return re.sub(r"[^a-z0-9]+", "", Path(name).stem.lower())


def _load_release_assets(assets_json: Optional[Path]) -> List[Dict[str, str]]:
    if assets_json is not None:
        raw = json.loads(assets_json.read_text(encoding="utf-8"))
    else:
        proc = subprocess.run(
            ["gh", "release", "view", RELEASE_TAG, "--json", "assets"],
            capture_output=True,
            text=True,
            check=True,
        )
        raw = json.loads(proc.stdout)

    assets = raw.get("assets", raw) if isinstance(raw, dict) else raw
    result: List[Dict[str, str]] = []
    for asset in assets:
        name = asset.get("name", "")
        if not name.lower().endswith(".mp3"):
            continue
        url = asset.get("url") or f"{FALLBACK_BASE_URL}/{urllib.parse.quote(name)}"
        result.append({"name": name, "url": url})
    return result


def _build_asset_index(
    assets: List[Dict[str, str]],
) -> Tuple[Dict[str, str], Dict[str, List[str]]]:
    exact_map: Dict[str, str] = {}
    norm_map: Dict[str, List[str]] = {}
    for asset in assets:
        name = asset["name"]
        url = asset["url"]
        exact_map[name.lower()] = url
        key = _normalize_stem(name)
        if key:
            norm_map.setdefault(key, []).append(url)
    return exact_map, norm_map


def _infer_char_id(file_path: Path) -> Optional[str]:
    parts = file_path.parts
    for idx, part in enumerate(parts):
        if part == "characters" and idx + 1 < len(parts):
            nxt = parts[idx + 1]
            if nxt == "lab" and idx + 2 < len(parts):
                return parts[idx + 2]
            return nxt
    return None


def _resolve_asset_url(
    raw_src: str,
    char_id: Optional[str],
    exact_map: Dict[str, str],
    norm_map: Dict[str, List[str]],
) -> Optional[str]:
    filename = urllib.parse.unquote(raw_src.split("?")[0].split("#")[0].rsplit("/", 1)[-1])
    dot_name = filename.replace(" ", ".")

    candidates = [filename, dot_name]
    if char_id:
        for prefix in dict.fromkeys([char_id, char_id.lower()]):
            candidates.extend([f"{prefix}_{filename}", f"{prefix}_{dot_name}"])

    for cand in candidates:
        url = exact_map.get(cand.lower())
        if url:
            return url

    norm_candidates = [_normalize_stem(filename)]
    if char_id:
        norm_candidates.append(_normalize_stem(f"{char_id}_{filename}"))

    for nkey in norm_candidates:
        matches = norm_map.get(nkey, [])
        if len(matches) == 1:
            return matches[0]
    return None


def process_files(
    files: List[Path],
    exact_map: Dict[str, str],
    norm_map: Dict[str, List[str]],
    dry_run: bool = False,
) -> Tuple[int, int, List[str]]:
    rewritten = 0
    matched_urls = set()
    unresolved: List[str] = []

    for fpath in files:
        content = fpath.read_text(encoding="utf-8", errors="replace")
        char_id = _infer_char_id(fpath)
        file_changed = False

        def _replace(match: re.Match) -> str:
            nonlocal rewritten, file_changed
            prefix = match.group(1)
            if match.group(2) is not None:
                quote, src = '"', match.group(2)
            else:
                quote, src = "'", match.group(3)
            if src.lower().startswith(("http://", "https://")):
                return match.group(0)

            url = _resolve_asset_url(src, char_id, exact_map, norm_map)
            if not url:
                unresolved.append(f"{fpath}: {src}")
                return match.group(0)

            rewritten += 1
            matched_urls.add(url)
            file_changed = True
            return f"{prefix}{quote}{url}{quote}"

        updated = AUDIO_TAG_RE.sub(_replace, content)
        if file_changed and not dry_run:
            fpath.write_text(updated, encoding="utf-8")

    return rewritten, len(matched_urls), unresolved


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Rewrite local <audio src='...mp3'> tags to GitHub Release URLs."
    )
    parser.add_argument(
        "--site-dir",
        type=Path,
        default=Path("_site"),
        help="Rendered static site root containing HTML files (default: _site)",
    )
    parser.add_argument(
        "--assets-json",
        type=Path,
        default=None,
        help="Optional JSON file from `gh release view narrative-audio-v1 --json assets`",
    )
    parser.add_argument(
        "--dry-run-markdown",
        action="store_true",
        help="Verify resolution against characters/**/narrative/*.{md,qmd} without modifying files",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero if any local MP3 audio tag fails to resolve",
    )
    args = parser.parse_args()

    assets = _load_release_assets(args.assets_json)
    exact_map, norm_map = _build_asset_index(assets)

    if args.dry_run_markdown:
        targets: List[Path] = []
        for pattern in ("characters/*/narrative/**/*.md", "characters/*/narrative/**/*.qmd", "characters/lab/*/narrative/**/*.md", "characters/lab/*/narrative/**/*.qmd"):
            targets.extend(sorted(Path(".").glob(pattern)))
        rewritten, unique_urls, unresolved = process_files(
            targets, exact_map, norm_map, dry_run=True
        )
        mode = "DRY-RUN MARKDOWN"
    else:
        if not args.site_dir.exists():
            print(f"[ERROR] Site directory not found: {args.site_dir}", file=sys.stderr)
            return 1
        targets = sorted(args.site_dir.rglob("*.html"))
        rewritten, unique_urls, unresolved = process_files(
            targets, exact_map, norm_map, dry_run=False
        )
        mode = "REWRITE HTML"

    print(
        f"[{mode}] Rewrote/matched {rewritten} <audio> tag(s) across {len(targets)} file(s) "
        f"-> {unique_urls} unique release asset(s); {len(unresolved)} unresolved."
    )
    if unresolved:
        for item in unresolved:
            print(f"  [UNRESOLVED] {item}", file=sys.stderr)
        if args.strict:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
