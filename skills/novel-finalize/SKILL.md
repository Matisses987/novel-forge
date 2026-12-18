---
name: novel-finalize
description: >-
  Promotes an approved draft to chapters/chXXX.md with explicit author
  confirmation, writes a chapter summary, proposes Codex and timeline updates
  for approval, refreshes the hybrid index and DASHBOARD.md, and commits a
  minimal-scope Git snapshot. Use only when the user asks to finalize a chapter.
---

# Novel Finalize

## Two-Gate Confirmation Rule

Never run `novel-forge finalize --confirm` or mutate `codex/` until the user explicitly confirms in this turn.

## Steps

1. Inspect `drafts/chXXX.md` and check whether `chapters/chXXX.md` already exists. If the draft has not been checked yet, run:
   ```bash
   "<plugin_dir>/bin/novel-forge" check <chapter> --source draft --book "<book_dir>" --json
   ```
   and surface any `error` items before continuing.
2. Read `drafts/chXXX.md` (plus relevant Codex cards) and prepare **in chat (do not write yet)**:
   - A concise **chapter summary** for `summaries/chXXX.md` (key events, POVs, timeline anchors, unresolved threads, ending state).
   - A bulleted list of **proposed Codex / timeline updates** (new characters/locations/rules, `arc_stage` shifts, relationship changes, new rows for `codex/timeline.md`), or state "无新增设定变动".
   - Whether `chapters/chXXX.md` is being created fresh or **overwritten** (warn explicitly if overwriting!).
3. Ask the user to confirm:
   - Gate 1: Promote `drafts/chXXX.md` to `chapters/chXXX.md` (and commit a Git snapshot).
   - Gate 2: Approve/edit the summary and which proposed Codex/timeline updates to apply.
4. Only **after** the user confirms:
   - Write `summaries/chXXX.md` (with frontmatter `chapter`, `volume`, `title`, `povs`, `timelines`).
   - Apply **only** the approved Codex / `codex/timeline.md` edits.
   - Run [bin/novel-forge](../../bin/novel-forge):
     ```bash
     "<plugin_dir>/bin/novel-forge" finalize <chapter> --confirm [--confirm-overwrite] [--include-codex] --book "<book_dir>" --json
     ```
     - Add `--confirm-overwrite` **only** if replacing an existing final chapter and the user confirmed it.
     - Add `--include-codex` **only** if approved Codex/timeline edits were applied in this step.
5. If the CLI reports uncommitted local edits in `chapters/chXXX.md`, stop immediately and explain how to inspect/commit them first. If `index` warns of an Embedding model/dimension mismatch, report that `novel-forge reindex` is needed (FTS5 is already updated).
6. Report the final path, word count, Git commit SHA/message, and link `chapters/chXXX.md`, `summaries/chXXX.md`, and `DASHBOARD.md`.
