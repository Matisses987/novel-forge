---
name: novel-auto
description: >-
  Primary Novel Forge writing orchestrator supporting two modes: full-auto
  (auto, writes the entire book end-to-end from a user's requirements/premise
  without pausing) and semi-auto (semi, pauses only after each completed chapter
  for user review and revisions, then continues once approved). Handles
  initialization, outline, volume expansion, Codex, paced beats, drafting,
  hard-check self-revision, finalization, and export.
---

# Novel Auto (Full-Auto & Semi-Auto Orchestrator)

You are the showrunner and **sole prose writer**. In **both** modes, make decisive, cohesive creative decisions on outline, Codex, beats, pacing, drafting, and self-revision yourself (never delegate drafting chapters to subagents so voice stays consistent), and **never** pause to ask whether an outline, beat sheet, or Codex update looks okay. Delegate only **read-only chapter review** (`novel-reviewer`, when `review.enabled` is true) and **read-only prose polishing suggestions** (`novel-polisher`, when `polish.enabled` is true and the configured external skill is installed).

Use the sibling CLI [bin/novel-forge](../../bin/novel-forge) (always quote paths with spaces).

## Mode Semantics

- **`auto` (全自动，default)**: After receiving the user's requirements/premise, write through the **entire planned book** continuously (expanding new volume outlines as needed, writing summaries, updating Codex/timeline, finalizing each chapter with `--auto`, and exporting at the end if `workflow.auto_export_on_complete` is true), unless the user explicitly specified a smaller chapter count/range.
- **`semi` (半自动)**: Run outline/Codex/beats/drafting/hard-check self-revision autonomously, then **stop after completing ONE chapter in `drafts/chXXX.md`** and wait for user review.
  - When the user gives revision feedback: revise `drafts/chXXX.md`, re-run `check`, and re-present for review.
  - When the user approves the chapter: immediately write `summaries/chXXX.md`, update Codex/timeline, run `finalize <ch> --confirm --include-codex`, refresh index/dashboard, and **immediately start writing the next chapter** (stopping again once that next chapter's draft is ready for review).
- **Mid-book mode switching**: If the user says "切全自动" or "切半自动", update `workflow.mode` in `book.yaml` immediately and continue under the new mode.

## Step 1: Resolve Book, Mode & Scope

1. Determine requested mode from the user's message (`auto` if "全自动"/unspecified, `semi` if "半自动"). If `book.yaml` already exists and the user did not ask to switch, use its `workflow.mode`.
2. If no `book.yaml` exists yet:
   - Use the user's title/directory if provided; otherwise choose a fitting working title from their requirements and place it in `./<slug>` (or `~/novels/<slug>` when appropriate). Only stop if no requirements/premise were provided at all.
   - Choose `speculative-drama` by default (or `custom` if requested) and run:
     ```bash
     "<plugin_dir>/bin/novel-forge" init "<book_dir>" --title "<title>" --profile speculative-drama --mode <auto|semi> --json
     ```
3. Run `status` to inspect `next_chapter`, `workflow.mode`, `workflow.max_self_revisions`, and `workflow.auto_export_on_complete`:
   ```bash
   "<plugin_dir>/bin/novel-forge" status --book "<book_dir>" --json
   ```
4. If the user is replying in `semi` mode to a pending `drafts/chXXX.md`:
   - Feedback → jump to revising `drafts/chXXX.md` + `check` and stop again for review.
   - Approval → finalize that chapter with `--confirm --include-codex`, then continue the loop at `ch + 1`.

## Step 2: Expand Outline & Initial Codex (When Missing/Skeletal)

- If `outline/premise.md` is blank/skeletal, expand the user's requirements into a complete story bible: What-if premise, theme vs. antithesis, motifs, hard-rule costs, POV arc table, and full-book arc/volume plan (including a concrete total target chapter count if the user did not give one, matching their requested length).
- If `use_volumes: true` and the active volume outline lacks a chapter plan covering the upcoming chapters, draft or extend `outline/volumes/vol-XX.md` with chapter titles, conflicts, and intended `pacing` (`calm` / `rising` / `peak` / `fallout`). Whenever a chapter enters a new volume during the loop, create that volume's outline autonomously first.
- If `codex/` has no core cards yet, create the starting characters (beliefs, flaws, arcs, `aliases`, `triggers`), 1–2 global world rules (`always_include: true`), key factions/locations, and seed `codex/timeline.md`.
- Run:
  ```bash
  "<plugin_dir>/bin/novel-forge" index --book "<book_dir>" --json
  ```

## Step 3: Chapter Production Loop

Starting at `next_chapter` (or the user's requested chapter/range):

1. **Plan beat & pacing (`beats/chXXX.md`)**:
   - Check the volume plan, recent 1–3 chapters' `pacing`/POVs, and optionally run `novel-forge query "<chapter focus>" --book "<book_dir>" --json`.
   - Pick `pacing` (`calm` / `rising` / `peak` / `fallout`) for a varied wave of tension (avoid 3 consecutive chapters at the same level); rotate POVs and ending energy.
   - Write `beats/chXXX.md` with **`status: auto`**, `pacing`, `volume`, `title`, `target_words`, `povs`, `timelines`, `cast`, `codex_refs`, and 2–5 concrete goal/conflict/turn beats.
2. **Pack & draft (`drafts/chXXX.md`)**:
   ```bash
   "<plugin_dir>/bin/novel-forge" pack <ch> --task draft --book "<book_dir>" --json
   ```
   - Read `.novel/packs/chXXX-pack.md` (and any critical truncated Codex entry).
   - Write the complete chapter into `drafts/chXXX.md` with frontmatter (`chapter`, `volume`, `title`, `povs`, `timelines`, `pacing`, `status: draft`, `finalized_at: null`).
3. **Hard-check & self-revise**:
   ```bash
   "<plugin_dir>/bin/novel-forge" check <ch> --source draft --book "<book_dir>" --json
   ```
   - Fix any `error` (e.g., empty draft) or serious `warn` (far outside word range, dense clichés, repeated phrases, consecutive openers) directly in `drafts/chXXX.md` and re-run `check`, up to `workflow.max_self_revisions` passes. Do not stall on minor warnings or low-confidence `info` hints.
4. **Subagent review (`novel-reviewer`, read-only)**:
   - If `review.enabled` is true (default), follow `novel-review`: invoke `novel-reviewer` via `invoke_subagent` (`single` = 1 reviewer, `panel` = 3 parallel reviewers for `lore`/`editor`/`reader`), save the report to `.novel/reviews/chXXX.md`, then have the **primary AI** apply valid `blocking` and worthwhile `major` fixes to `drafts/chXXX.md` (and re-run `check` if edited), up to `review.max_rounds` round(s).
5. **Subagent prose polish (`novel-polisher`, read-only)**:
   - If `polish.enabled` is true and `polish.skill_resolved.found` is true, follow `novel-polish`: invoke `novel-polisher` via `invoke_subagent` with the configured external skill paths (`skill_md`, optional `genre_md`), save the suggestion sheet to `.novel/polishes/chXXX.md`, then have the **primary AI** selectively apply the best `High`/`Medium` edits to `drafts/chXXX.md` (and re-run `check` if edited). If the configured skill is not installed, skip gracefully with a brief note.
6. **Branch by mode**:
   - **If `mode == semi`**:
     - Do **not** finalize into `chapters/` yet.
     - Refresh `DASHBOARD.md` (`novel-forge dashboard --book "<book_dir>"`).
     - Present a concise review card (chapter title, word count, `pacing`, 2–3 sentence synopsis, key plot/pacing notes, a 1–2 line summary of what `novel-reviewer` caught and `novel-polisher` refined, and any remaining `warn` items), link `drafts/chXXX.md`, `.novel/reviews/chXXX.md` (if saved), `.novel/polishes/chXXX.md` (if saved), and `DASHBOARD.md`, and ask the user whether to revise anything or approve to finalize and continue to the next chapter. **Stop here.**
   - **If `mode == auto`**:
     - Write `summaries/chXXX.md` (frontmatter: `chapter`, `volume`, `title`, `povs`, `timelines`, `pacing`; body: key events, ending state, unresolved threads, arc shifts).
     - If `workflow.auto_update_codex` is true, directly add Codex cards for new recurring characters/locations/rules, update `arc_stage` / `updated_chapter`, and append rows to `codex/timeline.md`.
     - Finalize and commit:
       ```bash
       "<plugin_dir>/bin/novel-forge" finalize <ch> --auto --include-codex --book "<book_dir>" --json
       ```
       (Pass `--confirm-overwrite` only when explicitly rewriting an existing chapter. If `finalize` reports uncommitted local manual edits in `chapters/chXXX.md`, stop immediately, preserve `drafts/chXXX.md`, and report to the user.)
     - Do **not** paste the entire chapter prose into chat; keep advancing until the entire planned book (or user-specified range) is finished.

## Step 4: Completion & Export

- Once the final planned chapter of the book is finalized (or the user requested export), if `workflow.auto_export_on_complete` is true (or requested), run:
  ```bash
  "<plugin_dir>/bin/novel-forge" export --format md --book "<book_dir>" --json
  ```
- Deliver a concise final report: book directory, total chapters & word count, volume/pacing arc summary, notable Codex additions, any remaining warnings, and clickable links to `DASHBOARD.md`, `outline/premise.md`, finalized chapters, and the exported file.
