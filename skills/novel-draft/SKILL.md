---
name: novel-draft
description: >-
  Drafts a new chapter or rewrites selected scenes into drafts/chXXX.md by
  packing four-layer context (skeleton, exact Codex, hybrid RAG, beat sheet,
  and recent pacing). Auto-creates missing beats without pausing. Use when
  drafting or rewriting chapter prose in a Novel Forge book.
---

# Novel Draft

## Steps

1. Check `book.yaml` for `workflow.mode` (`auto` or `semi`).
   - If `beats/chXXX.md` does not exist yet, create it immediately (following `novel-beat` with `status: auto`) instead of stopping.
   - Always write prose to `drafts/chXXX.md` first (never directly to `chapters/`).
2. Assemble the four-layer context packet via [bin/novel-forge](../../bin/novel-forge):
   ```bash
   "<plugin_dir>/bin/novel-forge" pack <chapter> --task draft --book "<book_dir>" --json
   ```
   (Use `--task polish` when revising/polishing an existing draft.)
3. Read `.novel/packs/chXXX-pack.md` (and any critical truncated Codex entry).
4. Write (or revise) the full chapter prose in `drafts/chXXX.md` with frontmatter (`chapter`, `volume`, `title`, `povs`, `timelines`, `pacing`, `status: draft`, `finalized_at: null`):
   - Honor each beat's POV information boundary, timeline anchor, pacing target, goal, conflict, and turn.
   - Obey Codex hard rules, character speech styles, and `arc_stage`.
   - Show through action, sensory detail, and subtext; avoid clichés and expository emotional summaries.
   - For partial rewrites, keep unaffected paragraphs intact.
5. Refresh `DASHBOARD.md`, then run `novel-check` (and self-revise if needed). Keep drafting and revisions in the primary AI (never delegate prose writing to a subagent). If `review.enabled` is true in `book.yaml`, run `novel-review` and apply valid fixes; if `polish.enabled` is true and the external skill is installed, run `novel-polish` and selectively apply its suggestions before moving on:
   - In **`semi`** mode, stop after the draft finishes these passes, and present `drafts/chXXX.md` (plus `.novel/reviews/chXXX.md` and `.novel/polishes/chXXX.md` if saved) for user review before finalizing.
   - In **`auto`** mode, proceed straight into `novel-finalize` (unless the user explicitly asked for "draft only").
