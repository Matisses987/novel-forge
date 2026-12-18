---
name: novel-review
description: >-
  Delegates chapter draft review to one (single mode) or three parallel (panel
  mode) fresh, read-only novel-reviewer subagents via invoke_subagent, saves
  the structured report to .novel/reviews/chXXX.md, and guides the primary
  writer AI to revise blocking/major issues while preserving a single authorial
  voice.
---

# Novel Review (Subagent Reviewer)

**Division of labor**: The **primary AI** owns all prose writing and revising (keeping voice consistent across the entire book). The **`novel-reviewer` subagent** runs in a **fresh, read-only context** strictly to critique the draft and catch blind spots, continuity errors, and AI prose.

## Steps

1. Read `book.yaml` for `review` settings (defaults: `enabled: true`, `mode: single`, `max_rounds: 1`, `save_report: true`).
   - If `review.enabled` is `false` and the user did not explicitly call `/novel-review`, skip review.
2. Verify the target files exist (absolute paths):
   - Draft: `<book_dir>/drafts/chXXX.md`
   - Context packet: `<book_dir>/.novel/packs/chXXX-pack.md` (if missing, run `novel-forge pack <ch> --task draft --book "<book_dir>" --json` first so the reviewer has exact Codex + RAG context without bloating the prompt)
   - Hard-check report: `<book_dir>/.novel/checks/chXXX.md` (if present)
   - Timeline: `<book_dir>/codex/timeline.md` (if present)
3. Launch **`novel-reviewer`** via `invoke_subagent` with `TypeName: "novel-reviewer"`, `Model: "inherit"`, and `Workspace: "inherit"`. **Pass file paths—do not paste full chapter text into the prompt** (the subagent will call `read_file` directly):
   - **`mode: single` (default)**: launch **1** subagent with `Role: "Chapter Reviewer"` instructing it to read those files (and any additional `codex/` file if needed) and evaluate **all three lenses** (`lore`, `editor`, `reader`).
   - **`mode: panel`**: launch **3** subagents **in parallel** in the same turn, each reading the same files with a dedicated focus lens:
     1. `Role: "Lore Continuity Reviewer"` — `lens: lore` only
     2. `Role: "Story Editor Reviewer"` — `lens: editor` only
     3. `Role: "Reader Prose Reviewer"` — `lens: reader` only
   - Stop calling tools until the subagent reply(ies) arrive (do not poll).
   - *Fallback*: If `invoke_subagent` is unavailable or fails for `novel-reviewer`, state the fallback explicitly and perform a skeptical read-only self-review directly so the workflow does not stall.
4. Once all replies arrive, if `review.save_report` is true, save the consolidated report to `<book_dir>/.novel/reviews/chXXX.md` (include timestamp, round number, and `mode`).
5. **Primary AI revises `drafts/chXXX.md`** (unless the user asked for a read-only review):
   - Fix **every valid `blocking` issue** (if a reviewer misread a deliberate plot choice, note why briefly instead of breaking canon).
   - Address worthwhile **`major` issues** cleanly while keeping the book's unified prose voice.
   - Skip pedantic `minor` tweaks that flatten the prose.
   - If you edited `drafts/chXXX.md`, run a quick deterministic `novel-forge check <ch> --source draft --book "<book_dir>" --json` to ensure the revision did not re-introduce clichés or blow past word-count bounds.
6. **Optional extra round**: If `blocking` issues were found and `round < review.max_rounds`, send the revised `drafts/chXXX.md` to `novel-reviewer` once more to verify the fixes; otherwise finish (never exceed `review.max_rounds`).
