---
name: novel-codex
description: >-
  Creates, inspects, or updates structured Codex lore cards (characters with
  arcs, world hard rules, factions, locations) and codex/timeline.md inside a
  Novel Forge book workspace, then refreshes the incremental search index. Use
  when adding or updating characters, worldbuilding rules, factions, locations,
  or timelines.
---

# Novel Codex

## Steps

1. Locate the book root (`book.yaml`) and use the active profile templates under [profiles](../../profiles/).
2. Create or update Codex cards and `codex/timeline.md` directly without pausing for confirmation (keep established canon consistent unless the user asked for a retcon; only pause if the user explicitly asked to confirm before editing).
3. Keep YAML frontmatter consistent:
   - `id` (unique lowercase kebab-case, e.g., `char-lin-yuan`, `world-star-gate`), `type`, `name`, `aliases`, `triggers` (distinctive >=2-char keywords), `status`, `always_include` (`false` except 1–2 book-wide laws), `updated_chapter`.
   - For characters, maintain `pov` and `arc_stage`.
4. Save to `codex/<category>/<slug>.md` or append rows to `codex/timeline.md`.
5. Refresh the index and dashboard via [bin/novel-forge](../../bin/novel-forge):
   ```bash
   "<plugin_dir>/bin/novel-forge" index --book "<book_dir>" --json
   "<plugin_dir>/bin/novel-forge" dashboard --book "<book_dir>"
   ```
6. Report created/updated files concisely with clickable links.
