"""Guardrail tests for `.agents/**/SKILL.md` budgets/links and CLI doc parity."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
MAX_SKILL_BYTES = 2000
MAX_SKILL_LINES = 35

_FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
_REL_LINK_RE = re.compile(r"\[[^\]]+\]\((\.{1,2}/[^)#]+)")


def _extract_subparser_names(cli_path: Path, var_name: str) -> set[str]:
    tree = ast.parse(cli_path.read_text(encoding="utf-8"), filename=str(cli_path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "add_parser"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == var_name
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            names.add(node.args[0].value)
    return names


def _extract_flags(cli_path: Path, var_name: str) -> set[str]:
    tree = ast.parse(cli_path.read_text(encoding="utf-8"), filename=str(cli_path))
    flags: set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "add_argument"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == var_name
        ):
            for arg in node.args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.startswith("--"):
                    flags.add(arg.value)
    return flags


def test_skill_md_frontmatter_budgets_and_links():
    skill_files = sorted(REPO_ROOT.glob(".agents/**/SKILL.md"))
    assert skill_files, "Expected at least one SKILL.md under .agents/"

    for skill_path in skill_files:
        raw = skill_path.read_text(encoding="utf-8")
        rel = skill_path.relative_to(REPO_ROOT)

        match = _FRONTMATTER_RE.match(raw)
        assert match is not None, f"{rel} is missing YAML frontmatter"
        frontmatter = yaml.safe_load(match.group(1))
        assert isinstance(frontmatter, dict), f"{rel} frontmatter must be a mapping"
        assert str(frontmatter.get("name", "")).strip(), f"{rel} frontmatter missing 'name'"
        assert str(frontmatter.get("description", "")).strip(), f"{rel} frontmatter missing 'description'"

        byte_count = len(raw.encode("utf-8"))
        line_count = len(raw.splitlines())
        assert byte_count <= MAX_SKILL_BYTES, (
            f"{rel} is {byte_count} bytes (max {MAX_SKILL_BYTES}); move bulky tables to references/*.md"
        )
        assert line_count <= MAX_SKILL_LINES, (
            f"{rel} is {line_count} lines (max {MAX_SKILL_LINES}); keep SKILL.md as a thin router"
        )

        for target in _REL_LINK_RE.findall(raw):
            resolved = (skill_path.parent / target).resolve()
            assert resolved.exists(), f"{rel} has broken relative link: {target}"


def test_agents_md_media_subcommands_match_cli_and_handler():
    cli_path = REPO_ROOT / "sr6core" / "cli.py"
    agents_path = REPO_ROOT / ".agents" / "AGENTS.md"
    handler_path = REPO_ROOT / "sr6core" / "media" / "cli_handlers.py"

    cli_media = _extract_subparser_names(cli_path, "media_sub")
    assert cli_media, "No media subparsers found in sr6core/cli.py"

    agents_text = agents_path.read_text(encoding="utf-8")
    m_agents = re.search(r"sr6 media \{([^}]+)\}", agents_text)
    assert m_agents is not None, "AGENTS.md missing 'sr6 media {...}' line"
    agents_media = {tok.strip() for tok in m_agents.group(1).split(",") if tok.strip()}
    assert agents_media == cli_media, (
        f"AGENTS.md media subcommands {sorted(agents_media)} != cli.py {sorted(cli_media)}"
    )

    handler_text = handler_path.read_text(encoding="utf-8")
    m_handler = re.search(r'Specify a media subcommand:\s*([^"]+)', handler_text)
    assert m_handler is not None, "cli_handlers.py missing media subcommand error message"
    handler_media = {tok.strip() for tok in m_handler.group(1).split(",") if tok.strip()}
    assert handler_media == cli_media, (
        f"cli_handlers.py error list {sorted(handler_media)} != cli.py {sorted(cli_media)}"
    )


def test_agents_md_mefeed_flags_match_cli():
    cli_path = REPO_ROOT / "sr6core" / "cli.py"
    agents_path = REPO_ROOT / ".agents" / "AGENTS.md"

    cli_flags = _extract_flags(cli_path, "s_mf")
    agents_text = agents_path.read_text(encoding="utf-8")
    m_line = re.search(r"sr6 story mefeed-add[^\n]*", agents_text)
    assert m_line is not None, "AGENTS.md missing 'sr6 story mefeed-add' line"
    mefeed_line = m_line.group(0)

    expected_documented = {
        "--char",
        "--title",
        "--posted-by",
        "--meta",
        "--image",
        "--image-width",
        "--audio",
        "--video",
        "--captions",
        "--body-file",
        "--dry-run",
    }
    assert expected_documented.issubset(cli_flags), (
        f"Expected flags missing from cli.py s_mf parser: {sorted(expected_documented - cli_flags)}"
    )
    missing_docs = sorted(flag for flag in expected_documented if flag not in mefeed_line)
    assert not missing_docs, f"AGENTS.md mefeed-add line missing CLI flags: {missing_docs}"
