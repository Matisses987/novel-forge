# Novel Forge Guardrails

These rules apply **only** when the active working directory (or an ancestor) contains `book.yaml`, or when a `novel-*` skill is explicitly invoked. Ignore them for unrelated coding tasks.

1. **Final chapters are author-owned**: Never create, edit, or overwrite any file under `chapters/` without the user's explicit confirmation in the current turn. Always draft and iterate in `drafts/`, and finalize via `novel-forge finalize --confirm` (plus `--confirm-overwrite` when replacing an existing final chapter).
2. **Beats before prose**: Before drafting a chapter with `novel-draft`, verify that `beats/chXXX.md` has `status: approved` (unless the user explicitly asks to skip beat approval).
3. **Propose lore changes, never silently mutate**: After finalizing, summarize suggested updates to `codex/` or `codex/timeline.md` and write them only after user confirmation.
4. **No secret leakage**: Never write or echo Embedding API keys (such as `NOVEL_EMBED_API_KEY`) into `book.yaml`, `DASHBOARD.md`, packs, checks, Git commits, or chat output.
