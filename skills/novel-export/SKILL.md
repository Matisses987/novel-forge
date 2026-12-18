---
name: novel-export
description: >-
  Exports finalized chapters (chapters/ only, skipping drafts) from a Novel
  Forge book into a single merged Markdown (.md) or plain text (.txt) file,
  optionally filtered by volume. Use when compiling or exporting a manuscript.
---

# Novel Export

## Steps

1. Pick format (`txt` if requested, otherwise `md`) and optional `--volume <n>` directly without asking unless ambiguous.
2. Run [bin/novel-forge](../../bin/novel-forge):
   ```bash
   "<plugin_dir>/bin/novel-forge" export --format <md|txt> [--volume <n>] --book "<book_dir>" --json
   ```
3. Report the output file path, chapter count, and total word count (noting unfinalized `drafts/` are excluded) with a clickable link.
