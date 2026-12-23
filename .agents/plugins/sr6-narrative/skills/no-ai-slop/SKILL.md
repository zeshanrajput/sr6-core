---
name: no-ai-slop
description: Strip AI slop patterns and clichés from narrative drafts.
version: 1.1.0
---

# No AI Slop Router

| Task | Command / Reference |
| :--- | :--- |
| Run deterministic slop, echo & ellipses lint | `uv run sr6 lint "<file>" --window 3 --char <id> --compact` |
| 4-Tier lexical budgets & audit report format | [references/lexical_budgets.md](./references/lexical_budgets.md) |
| Full 32-pattern catalog with before/after examples | [references/slop-patterns.md](./references/slop-patterns.md) |

Core gates: 0 Tier-0 idioms, ellipses `<= 0.60`/300w, 1 speaker per paragraph, affirmative staging, no tabletop jargon (P30).
