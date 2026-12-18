---
name: novel-check
description: >-
  Runs the deterministic hard-check quality engine on a chapter draft or final
  file (word count, repeated n-grams, consecutive sentence openers, AI cliché
  blacklist, and low-confidence unregistered name hints). On drafts,
  automatically revises errors or significant warnings up to
  workflow.max_self_revisions unless the user asked for a read-only check.
---

# Novel Check

## Steps

1. Read `book.yaml` for `workflow.max_self_revisions` (default `2`).
2. Run [bin/novel-forge](../../bin/novel-forge):
   ```bash
   "<plugin_dir>/bin/novel-forge" check <chapter> --source draft --book "<book_dir>" --json
   ```
   (Use `--source final` when inspecting an already finalized chapter.)
3. When checking a **draft** (unless the user explicitly requested "只检查不修改"):
   - If there are `error` items or serious `warn` items (notably out of word-count range, dense clichés, repeated phrases, or consecutive openers), directly revise `drafts/chXXX.md` and re-run `check`, repeating up to `workflow.max_self_revisions` rounds without asking.
   - Ignore minor borderline warnings and low-confidence `info` hints unless they reveal a real mistake.
4. When checking `--source final` (or read-only mode), do not modify the file; only summarize findings.
5. Link the report at `.novel/checks/chXXX.md` (or `chXXX-final.md`) and briefly note what was fixed or remains.
