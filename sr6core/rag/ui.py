"""
Rich Terminal User Interface for SR6 RAG Rules Engine.
Provides beautiful, colorized Markdown rendering, authority-level badges, citation tables, and interactive slash command sessions.
"""

import re
from typing import Dict, Any, List, Optional

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.markdown import Markdown
    from rich.table import Table
    from rich.text import Text
    from rich.box import ROUNDED, DOUBLE_EDGE
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False


AUTH_LEVEL_STYLES = {
    1: ("bold magenta", "Level 1: SRM Exception"),
    2: ("bold cyan", "Level 2: Supplement"),
    3: ("bold green", "Level 3: Core Rulebook"),
    4: ("bold yellow", "Level 4: Homebrew / Unofficial"),
}


def get_auth_badge(level: int) -> str:
    style, label = AUTH_LEVEL_STYLES.get(level, ("white", f"Level {level}"))
    return f"[{style}][{label}][/{style}]"


def print_search_results_rich(query: str, results: List[Dict[str, Any]], compact: bool = False):
    """Prints a styled Rich table or compact Markdown of rules vault search results."""
    if compact or not RICH_AVAILABLE:
        print(f"\n### Rules Vault Search Results: '{query}' ({len(results)} matches)")
        for r in results:
            auth_lvl = r.get("authority_level", 3)
            auth_str = format_authority_short(auth_lvl)
            topic = r.get("topic", r.get("id", "N/A"))
            source = r.get("source", "SR6")
            page = r.get("page", "")
            page_str = f", p. {page}" if page else ""
            cross = f" (Also: {', '.join(r['cross_references'])})" if r.get("cross_references") else ""
            stat_badge = " [⚔️ StatBlock]" if (r.get("statblock") or r.get("statblocks")) else ""
            
            snippet = r.get("snippet") or ""
            if not snippet:
                content = r.get("content", "").replace("\n", " ").strip()
                if content.startswith("---"):
                    parts = content.split("---", 2)
                    content = parts[2].strip() if len(parts) >= 3 else content
                snippet = content[:120] + ("..." if len(content) > 120 else "")
            
            clean_snip = re.sub(r"\[/?bold[^\]]*\]", "", snippet).strip()
            rid = r.get("id", "")
            id_prefix = f"[{rid}] " if rid and rid != topic else ""
            print(f"- **{id_prefix}{topic}**{cross}{stat_badge} — *{source}{page_str}* [{auth_str}]")
            if clean_snip:
                print(f"  > {clean_snip}")
        print()
        return

    console = Console()
    table = Table(title=f"Shadowrun 6e Rules Vault Search: '{query}'", box=ROUNDED, header_style="bold cyan")
    table.add_column("Auth Level", justify="left", style="bold", width=14)
    table.add_column("Topic / Rule", style="bold white", min_width=25)
    table.add_column("Source", style="green", min_width=20)
    table.add_column("Page", justify="right", style="yellow", width=8)
    table.add_column("Snippet / Context Match", style="dim", min_width=35)

    for r in results:
        auth_lvl = r.get("authority_level", 3)
        style, label = AUTH_LEVEL_STYLES.get(auth_lvl, ("white", f"Level {auth_lvl}"))
        auth_cell = Text(label, style=style)
        
        topic = r.get("topic", r.get("id", "N/A"))
        rid = r.get("id")
        id_prefix = f"[bold cyan][{rid}][/bold cyan] " if rid and rid != topic else ""
        if r.get("cross_references"):
            cross_str = "\n[dim cyan]+ Also in: " + ", ".join(r["cross_references"]) + "[/dim cyan]"
            topic_cell = id_prefix + topic + cross_str
        else:
            topic_cell = id_prefix + topic

        if r.get("statblock") or r.get("statblocks"):
            topic_cell += " [bold yellow]⚔️ [StatBlock][/bold yellow]"

        source = r.get("source", "SR6 Core")
        page = str(r.get("page", "N/A"))
        
        snippet = r.get("snippet")
        if snippet:
            snippet_str = snippet.replace("\n", " ").strip()
        else:
            cdata = r.get("commlink_data")
            if cdata:
                snippet_str = f"CommLink6: {cdata.get('name', '')} ({cdata.get('category', '')})"
            else:
                content = r.get("content", "").replace("\n", " ").strip()
                if content.startswith("---"):
                    parts = content.split("---", 2)
                    content = parts[2].strip() if len(parts) >= 3 else content
                snippet_str = content[:90] + ("..." if len(content) > 90 else "")
        
        table.add_row(auth_cell, topic_cell, source, page, snippet_str)

    console.print()
    console.print(table)
    console.print()


def format_authority_short(level: int) -> str:
    labels = {
        1: "Level 1: SRM Exception",
        2: "Level 2: Supplement",
        3: "Level 3: Core Rulebook",
        4: "Level 4: Homebrew"
    }
    return labels.get(level, f"Level {level}")


def render_rule_chunk_markdown(rule: Dict[str, Any], compact: bool = False):
    """Renders a single atomic rule chunk in rich or clean Markdown format."""
    if not rule:
        print("[Notice] Rule not found.")
        return

    auth_lvl = rule.get("authority_level", 3)
    auth_str = format_authority_short(auth_lvl)
    topic = rule.get("topic", rule.get("id", "Rule Topic"))
    source = rule.get("source", "SR6")
    page = rule.get("page", "")
    page_str = f", Page {page}" if page else ""
    rid = rule.get("id", "")

    content = rule.get("content", "")
    if content.startswith("---"):
        parts = content.split("---", 2)
        content = parts[2].strip() if len(parts) >= 3 else content

    if compact or not RICH_AVAILABLE:
        print(f"\n## [{rid}] {topic}")
        print(f"> **Source**: {source}{page_str} | **Authority**: {auth_str}")
        if rule.get("cross_references"):
            print(f"> **Cross References**: {', '.join(rule['cross_references'])}")
        print()
        print(content)
        print()
        return

    console = Console()
    style, label = AUTH_LEVEL_STYLES.get(auth_lvl, ("white", f"Level {auth_lvl}"))
    header = f"[bold white]{topic}[/bold white] ([cyan]{source}{page_str}[/cyan]) | [{style}]{label}[/{style}]"
    
    console.print()
    console.print(Panel(Markdown(content), title=f"[bold magenta]{rid}: {header}[/bold magenta]", box=ROUNDED, border_style="cyan"))
    console.print()


def render_rag_result_rich(res: Dict[str, Any], show_context: bool = False, compact: bool = False):
    """Renders a complete RAG query answer with Rich header panel, Markdown body, and citation table."""
    prompt = res.get("query", "")
    ai_response = res.get("ai_response")
    error = res.get("error")
    rules = res.get("rules", [])

    if compact or not RICH_AVAILABLE:
        print(f"\n## Authoritative Rules Answer: {prompt}\n")
        if ai_response:
            print(ai_response)
        elif error:
            print(f"[AI Notice] {error}")

        if rules:
            print("\n### Citations & Authority Matrix")
            for r in rules:
                auth_lvl = r.get("authority_level", 3)
                auth_str = format_authority_short(auth_lvl)
                topic = r.get("topic", r.get("id", "N/A"))
                source = r.get("source", "SR6")
                page = r.get("page", "")
                page_str = f", p. {page}" if page else ""
                print(f"- **{topic}** — *{source}{page_str}* [{auth_str}]")
        print()
        return

    console = Console()
    provider = res.get("provider_name", "gemini").upper()
    model = res.get("model_name", "gemini-flash-latest")
    effort = res.get("effort_level") or "default"
    char_id = res.get("char_id")
    char_str = f" | Runner: [bold gold1]{char_id.upper()}[/bold gold1]" if char_id else ""

    header_text = f"[bold cyan]Provider:[/bold cyan] {provider} | [bold cyan]Model:[/bold cyan] {model} | [bold cyan]Thinking Effort:[/bold cyan] {effort}{char_str}"
    console.print()
    console.print(Panel(f"[bold white]{prompt}[/bold white]\n\n{header_text}", title="[bold magenta]SR6 RAG RULES VAULT QUERY[/bold magenta]", box=ROUNDED, border_style="cyan"))

    if ai_response:
        console.print()
        console.print(Panel(Markdown(ai_response), title="[bold green]AUTHORITATIVE RULES ANSWER[/bold green]", box=ROUNDED, border_style="green"))
    elif error:
        console.print()
        console.print(Panel(f"[bold red]AI Engine Notice:[/bold red] {error}", title="[bold red]NOTICE[/bold red]", box=ROUNDED, border_style="red"))

    if rules or show_context:
        table = Table(title="Retrieved Rules Vault Citations & Authority Matrix", box=ROUNDED, header_style="bold magenta")
        table.add_column("Authority Hierarchy", justify="left")
        table.add_column("Topic / Rule Section", style="bold white")
        table.add_column("Source Book", style="cyan")
        table.add_column("Page", justify="right", style="yellow")

        for r in rules:
            auth_lvl = r.get("authority_level", 3)
            style, label = AUTH_LEVEL_STYLES.get(auth_lvl, ("white", f"Level {auth_lvl}"))
            auth_cell = Text(label, style=style)

            topic = r.get("topic", r.get("id", "N/A"))
            source = r.get("source", "SR6 Core")
            page = str(r.get("page", "N/A"))
            table.add_row(auth_cell, topic, source, page)

        console.print()
        console.print(table)

    console.print()
