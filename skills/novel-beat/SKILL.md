---
name: novel-beat
description: >-
  Plans and writes a chapter beat sheet (beats/chXXX.md) with pacing level,
  per-beat POV, timeline branch, location, goal/conflict/turn, and Codex cast
  references, marked status: auto without blocking for beat approval. Use when
  planning a chapter.
---

# Novel Beat

## Steps

1. Read `book.yaml`, the active profile's `templates/beat.md`, `outline/premise.md`, current volume outline (if `use_volumes: true`), and the previous 1–3 chapters' summaries/beats (for pacing continuity).
2. Query relevant lore/history via [bin/novel-forge](../../bin/novel-forge):
   ```bash
   "<plugin_dir>/bin/novel-forge" query "<chapter focus or outline line>" --book "<book_dir>" --json
   ```
3. Choose an intentional `pacing` (`calm` / `rising` / `peak` / `fallout`) so tension ebbs and flows (avoid 3 consecutive chapters at the same level), and design 2–5 concrete beats labeling `POV`, `时间线`, `地点`, `目标`, `冲突/阻碍`, `结果/转折`, and echoes/foreshadowing.
4. Fill YAML frontmatter (`chapter`, `volume`, `title`, `status: auto`, `pacing`, `target_words`, `timelines`, `povs`, `cast`, `codex_refs`). Do **not** stop waiting for beat approval (even in `semi` mode, review happens after the chapter draft is finished; only pause if the user explicitly asked to inspect beats alone).
5. Save to `beats/chXXX.md` and refresh the dashboard:
   ```bash
   "<plugin_dir>/bin/novel-forge" dashboard --book "<book_dir>"
   ```
