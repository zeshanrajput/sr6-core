"""
SR6 RAG Subsystem Package.
Pure local retrieval engine (SQLite FTS5 + 4-Level Authority hierarchy + optional dense embeddings).
"""

from sr6core.rag.search import (
    search_rules_db,
    format_context_for_llm,
    deduplicate_and_resolve_conflicts,
)
from sr6core.rag.engine import RAGEngine
from sr6core.rag.ui import print_search_results_rich, render_rule_chunk_markdown

__all__ = [
    "RAGEngine",
    "search_rules_db",
    "format_context_for_llm",
    "deduplicate_and_resolve_conflicts",
    "print_search_results_rich",
    "render_rule_chunk_markdown",
]
