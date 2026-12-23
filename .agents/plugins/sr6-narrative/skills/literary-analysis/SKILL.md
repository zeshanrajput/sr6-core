---
name: literary-analysis
description: "Positive literary craft engine: 4 developmental craft axes, domain action choreography, and prose chisel refactoring."
version: 2.2.0
---

# Literary Analysis & Prose Chisel Router

| Mode / Task | Command / Reference |
| :--- | :--- |
| Single chapter lint & tier calibration | `uv run sr6 lint "<file>" --window 3 --char <id> --compact` |
| Batch anthology telemetry | `uv run sr6 lint "characters/<id>/narrative" --char <id> --fast --compact` |
| Full axes, action choreography, & 5-transform chisel manual | [references/craft_and_chisel.md](./references/craft_and_chisel.md) |

Key rules:
- Use `EnableMCPTools: false` on sub-agent audit/chisel workers.
- Hard gates: 0 Tier-0 buzzwords, 0 multi-speaker paragraphs, ellipses `<= 0.60`/300w, 0 `�`.
- Apply 3-Step Active Chisel (Lock Job → Evict `-5%` to `-8%` → Load-Bearing Readback).
