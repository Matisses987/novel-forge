---
name: novel-outline
description: >-
  Writes or revises the book premise (outline/premise.md) and volume outlines
  (outline/volumes/vol-XX.md) including chapter plan and pacing curve in a
  Novel Forge workspace. Use when expanding a synopsis into an outline or
  planning/revising volume arcs.
---

# Novel Outline

## Steps

1. Read `book.yaml`, `outline/premise.md`, existing `outline/volumes/*.md`, and relevant `codex/` entries.
2. Build a cohesive outline directly from the user's requirements/premise without pausing for section-by-section confirmation:
   - For `speculative-drama`, include What-if premise, theme vs. antithesis, recurring motifs, hard-rule costs, POV arc table, multi-line turning points, total planned chapter scope, and a chapter-by-chapter plan annotated with intended `pacing` (`calm` / `rising` / `peak` / `fallout`).
   - Respect `use_volumes` in `book.yaml`.
   - Make decisive creative choices for any unspecified details (only pause if the user explicitly asked to review the outline before writing).
3. Write to `outline/premise.md` and `outline/volumes/vol-XX.md`, then refresh the index via [bin/novel-forge](../../bin/novel-forge):
   ```bash
   "<plugin_dir>/bin/novel-forge" index --book "<book_dir>" --json
   ```
4. Summarize the key outline/pacing choices concisely and link the updated files.
