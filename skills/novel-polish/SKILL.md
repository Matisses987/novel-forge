---
name: novel-polish
description: >-
  Delegates read-only prose de-AI-ification to the novel-polisher subagent
  using a user-installed external humanizer skill (e.g., master-humanizer-skill
  + genres/novel.md, or humanizer-zh) with fiction-safe guardrails. Saves the
  line-by-line suggestion sheet to .novel/polishes/chXXX.md and lets the
  primary writer AI selectively apply edits while preserving voice and canon.
  Skips gracefully if the configured skill is not installed.
---

# Novel Polish (Subagent De-AI-ification)

**Division of labor**: Run **after** `novel-review` and the reviewer's structural/continuity revisions are already applied. `novel-polisher` is strictly read-only and outputs a line-by-line rewrite sheet; the **primary AI** selectively applies edits so the book stays in one consistent voice.

Use the sibling CLI [bin/novel-forge](../../bin/novel-forge) (always quote paths with spaces).

## Steps

1. Inspect `polish` configuration and resolved skill paths via `status`:
   ```bash
   "<plugin_dir>/bin/novel-forge" status --book "<book_dir>" --json
   ```
   - Read `polish.enabled`, `polish.save_report`, and `polish.skill_resolved` (`found`, `skill`, `skill_md`, `genre_md`).
   - If `polish.enabled` is `false` and the user did not explicitly call `/novel-polish`, skip immediately.
   - If `polish.skill_resolved.found` is `false`, note briefly: `"未检测到外部润色 Skill '<skill>'，已自动跳过（安装至 ~/.gemini/config/skills/ 或在 book.yaml 修改 polish.skill 即可启用）。"` and **skip cleanly without failing**.
2. Launch **`novel-polisher`** via `invoke_subagent` with `TypeName: "novel-polisher"`, `Role: "Prose Polish Reviewer"`, `Model: "inherit"`, and `Workspace: "inherit"`. **Pass file paths—do not paste the chapter or external skill text into the prompt**:
   - External skill: `skill_md` (and `genre_md` if non-null)
   - Draft: `<book_dir>/drafts/chXXX.md`
   - Latest hard-check report: `<book_dir>/.novel/checks/chXXX.md` (if present)
   - Stop calling tools until the subagent reply arrives (do not poll).
   - *Fallback*: If `invoke_subagent` is unavailable or fails, state the fallback briefly and skip (or perform a light self-polish only if the user explicitly called `/novel-polish`).
3. When the reply arrives, if `polish.save_report` is true, save it to `<book_dir>/.novel/polishes/chXXX.md` (prepend timestamp, chapter slug, and loaded skill name).
4. **Primary AI selectively applies edits to `drafts/chXXX.md`** (unless the user asked for suggestions only):
   - Apply valid `High` suggestions and natural-sounding `Medium` suggestions while keeping the book's unified voice, character speech quirks, motifs, POV boundaries, and exact canon facts.
   - Reject any suggestion that alters facts/plot, flattens character dialogue, or reads like an argumentative essay.
   - Never modify YAML frontmatter (`---...---`) or the chapter heading (`# ...`).
   - If `drafts/chXXX.md` was modified, run one quick deterministic check to catch regressions (word count, clichés, repeated n-grams):
     ```bash
     "<plugin_dir>/bin/novel-forge" check <ch> --source draft --book "<book_dir>" --json
     ```
5. Summarize concisely how many suggestions were proposed vs. applied (and any notable guardrail skips), linking `.novel/polishes/chXXX.md`.
