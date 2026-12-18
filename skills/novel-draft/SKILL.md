---
name: novel-draft
description: >-
  Drafts a new chapter or rewrites selected scenes into drafts/chXXX.md by
  packing four-layer context (skeleton, exact Codex, hybrid RAG, approved beat
  sheet). Never writes to chapters/. Use when drafting or rewriting chapter
  prose in a Novel Forge book.
---

# Novel Draft

## Guardrails

- **Never** write directly to `chapters/`. All output goes to `drafts/chXXX.md`.
- **Beats first**: Run `pack` with `--require-approved` unless the user explicitly asks to bypass beat approval.

## Steps

1. Assemble the four-layer context packet via [bin/novel-forge](../../bin/novel-forge):
   ```bash
   "<plugin_dir>/bin/novel-forge" pack <chapter> --task draft --require-approved --book "<book_dir>" --json
   ```
   - For rewriting/polishing an existing draft, use `--task polish` (or omit `--require-approved` if only tweaking prose).
   - If the command reports `status != approved`, stop and ask the user to approve `beats/chXXX.md` first (or confirm skipping).
   - Note `retrieval_mode` (`hybrid` vs `fts_only`) and any truncated Codex warnings; read truncated entries manually if critical.
2. Read the generated packet at `pack_path` (`.novel/packs/chXXX-pack.md`).
3. Write (or revise) the chapter prose strictly following:
   - Each beat's POV information boundary, timeline anchor, goal, conflict, and turn.
   - Codex hard rules, character speech style, and current `arc_stage`.
   - Target word count and the profile's `draft_guidance`.
   - Avoid AI clichés and expository emotional summaries; show through action, concrete sensory detail, and subtext.
4. Save to `drafts/chXXX.md` with frontmatter (`chapter`, `volume`, `title`, `povs`, `timelines`, `status: draft`, `finalized_at: null`).
   - If doing a **partial rewrite**, preserve unaffected paragraphs in `drafts/chXXX.md` cleanly.
5. Refresh `DASHBOARD.md`, summarize any subtle creative choices or open questions, link `drafts/chXXX.md`, and suggest running `/novel-check`.
