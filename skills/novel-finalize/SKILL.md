---
name: novel-finalize
description: >-
  Promotes a draft to chapters/chXXX.md, writes a chapter summary, updates
  Codex and timeline, refreshes the hybrid index and DASHBOARD.md, and commits
  a minimal-scope Git snapshot. Runs directly in auto mode (--auto), or after
  the user approves the completed chapter draft in semi mode (--confirm).
---

# Novel Finalize

## Steps

1. Read `book.yaml` for `workflow.mode` (`auto` or `semi`) and `workflow.auto_update_codex` (default `true`).
2. Ensure `drafts/chXXX.md` has no `error` items via `check` (fix any error first).
3. **Mode check**:
   - **`semi` (半自动)**: Do **not** finalize until the user has reviewed `drafts/chXXX.md` and explicitly approved it (if not yet approved, present the draft summary and link to `drafts/chXXX.md` and wait). Once approved, proceed using `--confirm`.
   - **`auto` (全自动)**: Proceed directly using `--auto`.
4. Read `drafts/chXXX.md`, write `summaries/chXXX.md` (frontmatter: `chapter`, `volume`, `title`, `povs`, `timelines`, `pacing`; body: key events, ending state, unresolved threads, arc shifts), and—if `workflow.auto_update_codex` is true—apply any needed `codex/` and `codex/timeline.md` updates directly.
5. Run [bin/novel-forge](../../bin/novel-forge):
   - **`auto` mode**:
     ```bash
     "<plugin_dir>/bin/novel-forge" finalize <chapter> --auto [--confirm-overwrite] [--include-codex] --book "<book_dir>" --json
     ```
   - **`semi` mode** (after user approval):
     ```bash
     "<plugin_dir>/bin/novel-forge" finalize <chapter> --confirm [--confirm-overwrite] [--include-codex] --book "<book_dir>" --json
     ```
   - Pass `--include-codex` when `codex/` was updated.
   - Pass `--confirm-overwrite` only when replacing an existing chapter that was intentionally rewritten.
6. If `finalize` reports **uncommitted local manual edits** in `chapters/chXXX.md`, stop immediately in both modes, preserve `drafts/chXXX.md`, and explain how to inspect/commit the manual edits first.
7. Report the final path, word count, Git commit SHA/message, and link `chapters/chXXX.md`, `summaries/chXXX.md`, and `DASHBOARD.md`. (In `semi` mode during an active `/novel-auto` run, immediately proceed to draft the next chapter.)
