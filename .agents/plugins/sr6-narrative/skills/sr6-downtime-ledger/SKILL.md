---
name: sr6-downtime-ledger
description: Manage SR6 downtime advancement, purchases, session recaps, and ledgers.
version: 1.4.0
---

# SR6 Downtime & Ledger Router

**Never edit `*_master.yaml` directly.** Mutate the Markdown Trio via deterministic CLI verbs:

| Task | Command |
| :--- | :--- |
| Log mission recap (+ duplicate guard & 2-SRM rent) | `uv run sr6 session log <char_id> --mission "<code>" --karma <K> --nuyen <Y> [--favors "Name:+N"] [--dry-run]` |
| Promote upgrade (`mechanical_plan.md` → `character_purchases.qmd`) | `uv run sr6 char promote <char_id> "<query>" [--price <Y>] [--dry-run]` |
| Ingest session video/audio transcript | `uv run sr6 session ingest "<media>" --char <id> --mission "<id>"` |
| Audit character & missions legality | `uv run sr6 char audit <char_id>` |
| Rebuild YAML, PDF, Roll20, XML & Astro site | `uv run sr6 build` |
| Check resource pressure & plan runway | `uv run sr6 char pressure <char_id>` / `uv run sr6 char plan <char_id>` |

- **SRMG v2.4 Downtime Taxonomy, Hooder Rules & Quad-Source Playbook:** [references/srm_downtime_manual.md](./references/srm_downtime_manual.md)
