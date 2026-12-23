"""
Unit tests for pure local RAGEngine retrieval and authority deduplication.
"""

import unittest
from sr6core.rag.engine import RAGEngine
from sr6core.rag.search import clean_query_terms, deduplicate_and_resolve_conflicts


class TestRAGEngineRetrieval(unittest.TestCase):
    def test_clean_query_terms_filters_stop_words(self):
        terms = clean_query_terms("What is the best rule for fading in Shadowrun?")
        self.assertIn("fading", terms)
        self.assertNotIn("the", terms)
        self.assertNotIn("shadowrun", terms)

    def test_deduplicate_prefers_higher_authority(self):
        sample = [
            {"id": "6WS-001", "topic": "Fading", "source": "SR6 Core City Edition Seattle", "authority_level": 3, "content": "Seattle"},
            {"id": "SR6H-001", "topic": "Fading", "source": "SR6 Core Rulebook Hong Kong", "authority_level": 3, "content": "Hong Kong"},
        ]
        res = deduplicate_and_resolve_conflicts(sample)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["id"], "SR6H-001")

    def test_engine_search_and_get_rule(self):
        engine = RAGEngine()
        hits = engine.search("fading", limit=3, enable_semantic=False)
        self.assertIsInstance(hits, list)


if __name__ == "__main__":
    unittest.main()
