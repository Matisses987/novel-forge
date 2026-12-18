---
name: novel-init
description: >-
  Initializes a new Novel Forge book workspace from a genre profile
  (speculative-drama or custom), creates standard Markdown/YAML directories,
  runs git init with .gitignore, and generates DASHBOARD.md. Use when the user
  wants to start or create a new novel project.
---

# Novel Init

## Steps

1. Resolve three inputs without unnecessary back-and-forth:
   - Target directory: use the user's path if given; otherwise `./<slug>` (or `~/novels/<slug>` when appropriate). Only ask if no directory or premise is usable.
   - Book title (`--title`): use the user's title or invent a fitting working title from their premise.
   - Genre profile: default to `speculative-drama` (or `custom` if requested). See [profiles](../../profiles/).
   - Workflow mode: default to `auto` (full-auto whole book); pass `--mode semi` if the user asks for 半自动 (pause after each chapter for review).
2. Run the sibling CLI [bin/novel-forge](../../bin/novel-forge) (always quote paths with spaces):
   ```bash
   "<plugin_dir>/bin/novel-forge" init "<target_dir>" --title "<title>" --profile speculative-drama --mode auto --json
   ```
   - Never overwrite an existing `book.yaml`.
   - Relay any Git identity warning from the command output.
3. If the user also provided a premise/synopsis and wants writing to start, continue straight into `novel-auto` (or `novel-outline`) instead of stopping. Otherwise share clickable links to `book.yaml`, `outline/premise.md`, and `DASHBOARD.md`.
