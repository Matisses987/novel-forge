---
name: novel-query
description: >-
  Searches across a Novel Forge book's outline, Codex, summaries, and finalized
  chapters using exact Codex matching plus SQLite FTS5 (CJK bigram) and vector
  RAG (with automatic FTS5 fallback). Use to recall lore, past events, timelines,
  or character details.
---

# Novel Query

## Steps

1. Run [bin/novel-forge](../../bin/novel-forge):
   ```bash
   "<plugin_dir>/bin/novel-forge" query "<query>" --top-k 6 --book "<book_dir>" --json
   ```
   - Add `--no-vector` if the user wants fast keyword-only search or is temporarily bypassing a model mismatch.
   - If the command reports the index is missing or stale, offer to run `novel-forge index --book "<book_dir>"` first (or run it immediately since it is read-only toward book prose and only updates `.novel/index.sqlite`).
2. Synthesize a concise, grounded answer citing exact file paths and chapter numbers.
3. Explicitly mention the `retrieval_mode` (`hybrid` or `fts_only`) and any warnings returned by the CLI.
