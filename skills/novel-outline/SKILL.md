---
name: novel-outline
description: >-
  Co-writes or revises the book premise (outline/premise.md) and volume outlines
  (outline/volumes/vol-XX.md) in a Novel Forge workspace. Use when the user
  wants to develop a story logline, theme, motifs, overall plot, or volume arc.
---

# Novel Outline

## Steps

1. Read `book.yaml`, `outline/premise.md`, and any existing `outline/volumes/*.md` plus relevant `codex/` entries.
2. Collaborate as a story editor:
   - For `speculative-drama`, sharpen the What-if premise, theme vs. antithesis, recurring motifs, hard-rule costs, POV arc intersections, and multi-line turning points.
   - Keep `use_volumes` in `book.yaml` respected (do not create volume files if `false`).
3. Present major structural changes as a clear draft before replacing existing outline sections.
4. Once agreed, write to `outline/premise.md` or `outline/volumes/vol-XX.md` (following the active profile's `templates/`).
5. Run incremental indexing so outline updates are searchable:
   ```bash
   "<plugin_dir>/bin/novel-forge" index --book "<book_dir>" --json
   ```
6. Link the updated outline files for review and offer to break down a chapter with `/novel-beat`.
