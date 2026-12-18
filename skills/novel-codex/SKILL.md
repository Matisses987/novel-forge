---
name: novel-codex
description: >-
  Creates, inspects, or updates structured Codex lore cards (characters with
  arcs, world hard rules, factions, locations) and codex/timeline.md inside a
  Novel Forge book workspace, then refreshes the incremental search index. Use
  when the user wants to add or edit characters, worldbuilding rules, factions,
  locations, or timelines.
---

# Novel Codex

## Steps

1. Locate the book root (`book.yaml`) and check the active profile templates under [profiles](../../profiles/) (e.g., `speculative-drama/templates/character.md`, `world.md`, `faction.md`, `location.md`).
2. Before editing an **existing** hard-rule (`codex/world/`) or character card, briefly summarize the proposed change and ask the user to confirm if it alters established canon.
3. Keep YAML frontmatter consistent and machine-readable:
   - `id` (unique lowercase kebab-case, e.g., `char-lin-yuan`, `world-star-gate`)
   - `type`, `name`, `aliases` (include nicknames/titles used in prose), `triggers` (distinctive >=2-char keywords that should pull this card into context), `status`, `always_include` (keep `false` except for core book-wide laws), `updated_chapter`.
   - For characters, maintain `pov` and `arc_stage`.
4. Use a clean lowercase filename under `codex/<category>/<slug>.md` (e.g., `codex/characters/lin-yuan.md`), or append chronological rows to `codex/timeline.md`.
5. Refresh the index and dashboard using [bin/novel-forge](../../bin/novel-forge):
   ```bash
   "<plugin_dir>/bin/novel-forge" index --book "<book_dir>" --json
   "<plugin_dir>/bin/novel-forge" dashboard --book "<book_dir>"
   ```
6. Report created/updated files with clickable links and note any newly added `aliases` or `triggers`.
