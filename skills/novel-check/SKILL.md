---
name: novel-check
description: >-
  Runs the deterministic hard-check quality engine on a chapter draft or final
  file (word count, repeated n-grams, consecutive sentence openers, AI cliché
  blacklist, and low-confidence unregistered name hints). Use after drafting or
  before finalizing a chapter.
---

# Novel Check

## Steps

1. Run [bin/novel-forge](../../bin/novel-forge):
   ```bash
   "<plugin_dir>/bin/novel-forge" check <chapter> --source draft --book "<book_dir>" --json
   ```
   (Use `--source final` when inspecting an already finalized chapter.)
2. Do **not** blindly modify the chapter unless the user asks. First summarize:
   - Word count vs configured range (`min_words`–`max_words`).
   - Counts of `error`, `warn`, and `info`.
   - The most actionable warnings (clichés, repeated phrases, consecutive openers).
   - Low-confidence `unregistered_term` hints (ask whether each is a new character/term to record via `/novel-codex` or add to `checks.ignore_terms`).
3. Link the full report at `.novel/checks/chXXX.md`.
4. Offer either targeted revision of `drafts/chXXX.md` (via `/novel-draft`) or moving to `/novel-finalize` once the author is happy.
