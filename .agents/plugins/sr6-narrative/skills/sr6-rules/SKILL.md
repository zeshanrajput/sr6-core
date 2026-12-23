---
name: sr6-rules
description: Verify Shadowrun 6e rules, mechanics, and item stats.
version: 1.1.0
---

# SR6 Rules & Mechanics Router

Use the **2-Step Fast Retrieval Protocol** (never ad-hoc `python -c` DB queries):

| Task | Command |
| :--- | :--- |
| Step 1: Search FTS5 vault (returns `[RULE_ID]`) | `uv run sr6 rag search "<topic>" --compact` |
| Step 2: Fetch full rule text (batch IDs) | `uv run sr6 rag get <ID1> <ID2> ... --compact` |
| Item / PACK / metamagic card | `uv run sr6 card "<item>"` |
| Cyberlimb / ware calculator | `uv run sr6 calc limb --limb cyberarm --grade used --adapsin --agi 4` |
| Verbatim sourcebook excerpt (`crb`, `srmg`, `sw`, `6wc`, ...) | `uv run sr6 source <book_code> "<query>"` |
| Read-only SQLite query / schema | `uv run sr6 db query "<SQL>" --compact` / `uv run sr6 db schema` |
| Subsystem cheatsheet | `uv run sr6 cheat <matrix\|actions\|monad\|combat\|metamagic>` |

- **Authority Hierarchy, DI/Monad Rules & Audit Format:** [references/rules_protocols.md](./references/rules_protocols.md)
