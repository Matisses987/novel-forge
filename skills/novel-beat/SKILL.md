---
name: novel-beat
description: >-
  Plans and writes a chapter beat sheet (beats/chXXX.md) with per-beat POV,
  timeline branch, location, goal/conflict/turn, and Codex cast references, then
  waits for author approval. Use when planning a chapter before drafting.
---

# Novel Beat

## Steps

1. Determine the target chapter number and read:
   - `book.yaml` and the active profile's `templates/beat.md`.
   - `outline/premise.md` and the current volume outline (if `use_volumes: true`).
   - Previous chapter's summary (`summaries/ch(XXX-1).md`) if `chapter > 1`.
   - Relevant Codex entries or earlier events via [bin/novel-forge](../../bin/novel-forge):
     ```bash
     "<plugin_dir>/bin/novel-forge" query "<user idea or chapter focus>" --book "<book_dir>" --json
     ```
2. Draft 2–5 concrete beats tailored to the user's goal. For each beat clearly label:
   - `POV`, `时间线` (timeline branch), and `地点`.
   - `目标` (goal), `冲突/阻碍` (conflict), `结果/转折` (turn/outcome), and optional motif/echo links.
3. Fill YAML frontmatter (`chapter`, `volume`, `title`, `status: draft`, `target_words`, `timelines`, `povs`, `cast`, `codex_refs`).
   - Populate `cast` and `codex_refs` with exact Codex IDs so `novel-draft` injects them reliably.
4. Save to `beats/chXXX.md` with **`status: draft`** by default (do **not** mark `approved` until the author approves).
5. Refresh the dashboard:
   ```bash
   "<plugin_dir>/bin/novel-forge" dashboard --book "<book_dir>"
   ```
6. Present the beat sheet concisely, link `beats/chXXX.md`, and ask the user whether to adjust anything or approve it (`status: approved`) so drafting can begin with `/novel-draft`.
