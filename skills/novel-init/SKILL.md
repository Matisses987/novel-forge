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

1. Confirm three inputs with the user (only ask for missing ones):
   - Target directory (each book lives in its own folder, e.g., `~/novels/my-book`).
   - Book title (`--title`).
   - Genre profile (`speculative-drama` by default, or `custom`). Inspect available profiles in [profiles](../../profiles/) if asked.
2. Run the sibling CLI [bin/novel-forge](../../bin/novel-forge) (always quote paths with spaces):
   ```bash
   "<plugin_dir>/bin/novel-forge" init "<target_dir>" --title "<title>" --profile speculative-drama --json
   ```
   - Never overwrite an existing `book.yaml`.
   - If the command warns about missing Git `user.name` / `user.email`, relay the exact hint to the user.
3. Remind the user (briefly) where to configure the optional OpenAI-compatible or Gemini Embedding API key (`NOVEL_EMBED_API_KEY` env var or `~/.config/novel-forge/config.env`, never inside `book.yaml`).
4. Share clickable links to `book.yaml`, `outline/premise.md`, and `DASHBOARD.md`, and suggest starting with `/novel-outline` or `/novel-codex`.
