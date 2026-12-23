---
name: narrative-director
description: Orchestrate 6-stage SR6 narrative generation, writers' room story breaking, and editorial audits.
version: 2.1.0
---

# Narrative Director Router

| Stage / Task | Command / Reference |
| :--- | :--- |
| Compile clean-room JIT creative packet | `uv run sr6 story packet <char_id> <target_file> [--beat N] [--mission "<code>"] --output scratch/packet_<char_id>_beat_<N>.md` |
| Check financial & spiritual pressure | `uv run sr6 char pressure <char_id>` |
| Pre-flight lint gate (Editor's Hat) | `uv run sr6 lint "<file>" --window 3 --tier <1\|2\|3> --char <id> --fast --compact` |
| Full 6-stage Writers' Room & Context Firewall spec | [references/pipeline_stages.md](./references/pipeline_stages.md) |

Never mix slop lists/scorecards into the clean-room Writer's packet. Run max 1 automated chisel pass before stopping for human review.
