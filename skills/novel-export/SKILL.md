---
name: novel-export
description: >-
  Exports finalized chapters (chapters/ only, skipping drafts) from a Novel
  Forge book into a single merged Markdown (.md) or plain text (.txt) file,
  optionally filtered by volume. Use when the user wants to compile or export
  their manuscript.
---

# Novel Export

## Steps

1. Confirm export format (`md` or `txt`, default `md`) and optional `--volume <n>`.
2. Run [bin/novel-forge](../../bin/novel-forge):
   ```bash
   "<plugin_dir>/bin/novel-forge" export --format <md|txt> [--volume <n>] --book "<book_dir>" --json
   ```
3. Report the output file path, chapter count, and total word count, noting that unfinalized files in `drafts/` are intentionally excluded. Provide a clickable link to the exported file.
