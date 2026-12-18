---
name: novel-pack
description: >-
  Generates a self-contained, secret-free four-layer Markdown context packet
  (.novel/packs/chXXX-pack.md) for pasting or uploading into Gemini web chat (or
  other external models) for drafting, polishing, or brainstorming. Use when the
  user wants to collaborate on a chapter outside Antigravity.
---

# Novel Pack

## Steps

1. Determine the chapter number and task mode (`draft`, `polish`, or `brainstorm`; default `draft`).
2. Run [bin/novel-forge](../../bin/novel-forge):
   ```bash
   "<plugin_dir>/bin/novel-forge" pack <chapter> --task <task> --book "<book_dir>" --json
   ```
   - Unlike `novel-draft`, omit `--require-approved` unless requested so brainstorming works on draft beats too (still report `beat_status` clearly).
3. Report the packet path, `retrieval_mode`, included/truncated Codex IDs, RAG chunk count, total character count, and any warnings.
4. Provide a clickable link to the `.md` file so the user can preview it in Sidecar Studio or upload it to Gemini web chat. Remind the user that once they obtain a revised draft externally, they can paste it into `drafts/chXXX.md` and run `/novel-check` and `/novel-finalize`.
