"""
Unified RAGEngine coordinator for SR6 pure local rules retrieval.
Uses SQLite FTS5 BM25 + 4-Level Authority deduplication (no sub-LLM middleman).
"""

import os
from typing import Any, Dict, List, Optional

from sr6core.character.manager import CharacterManager
from sr6core.rag.search import (
    deduplicate_and_resolve_conflicts,
    format_context_for_llm,
    search_rules_db,
)
from sr6core.rules.db import DEFAULT_DB_PATH


class RAGEngine:
    def __init__(self, db_path: Optional[str] = None, **_ignored: Any):
        self.db_path = db_path if (db_path and os.path.exists(db_path)) else DEFAULT_DB_PATH

    def _build_char_context(self, char_id: str) -> str:
        try:
            cm = CharacterManager()
            char = cm.load_character(char_id)
            if not char or "data" not in char:
                return ""
            data = char["data"]
            identity = data.get("identity", {})
            name = identity.get("handle", data.get("name", char_id.title()))
            archetype = data.get("archetype", identity.get("role", "Shadowrunner"))
            metatype = identity.get("metatype", data.get("metatype", "Human"))
            attrs = data.get("attributes", {})
            attr_str = ", ".join(f"{k.upper()}: {v}" for k, v in attrs.items() if isinstance(v, (int, float)))
            return f"### ACTIVE RUNNER DOSSIER: {name} ({archetype}, {metatype})\n- Attributes: {attr_str}\n\n"
        except Exception:
            return ""

    def search(
        self,
        query: str,
        limit: int = 15,
        enable_semantic: Optional[bool] = None,
    ) -> List[Dict[str, Any]]:
        raw = search_rules_db(self.db_path, query, limit=limit, enable_semantic=enable_semantic)
        return deduplicate_and_resolve_conflicts(raw)

    def get_rule(self, identifier: str) -> Optional[Dict[str, Any]]:
        from sr6core.rules.db import RulesDB
        return RulesDB(db_path=self.db_path).get_rule_by_topic_or_id(identifier)

    def query(
        self,
        user_query: str,
        limit: int = 10,
        use_ai: bool = False,
        char_id: Optional[str] = None,
        enable_semantic: Optional[bool] = None,
        **_ignored: Any,
    ) -> Dict[str, Any]:
        """Retrieve ranked rules context directly (AI synthesis is performed by the calling agent)."""
        rules = self.search(user_query, limit=limit, enable_semantic=enable_semantic)
        rules_context = format_context_for_llm(rules)
        char_context = self._build_char_context(char_id) if char_id else ""
        return {
            "query": user_query,
            "rules": rules,
            "contexts": rules,
            "context": f"{char_context}{rules_context}",
            "ai_response": None,
            "error": None if not use_ai else "Sub-LLM RAG mode deprecated; use retrieved rules directly.",
        }
