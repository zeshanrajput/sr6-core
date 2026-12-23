---
name: continuity-tracker
description: Track story continuity, gear, damage, and ledger state.
version: 1.1.0
---

# Continuity & State Tracker Router

| Task | Command |
| :--- | :--- |
| Campaign timeline & continuity audit | `uv run sr6 continuity "characters/<char_id>"` |
| Parse ammo/damage/nuyen deltas from prose | `uv run sr6 ledger parse "characters/<char_id>/chapters/<file>.qmd"` |
| Verify item stats before state edits | `uv run sr6 card "<item_name>"` |
| Full firewall & causal audit format | [references/continuity_checklist.md](./references/continuity_checklist.md) |

Never edit `*_master.yaml` directly; always update the Markdown Trio and run `uv run sr6 build`.
