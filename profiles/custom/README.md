# 自定义体裁模板说明

如需新增自己的体裁模板（例如 `mystery`、`webnovel-long`、`short-story`）：

1. 复制本目录为 `profiles/<你的模板名>/`。
2. 修改 `profile.yaml` 中的 `name`、`display_name`、`use_volumes`、`chapter_defaults`、`codex_categories` 与 `draft_guidance`。
3. 按需修改 `templates/` 下的 Markdown 模板文件，或添加 `cliches.txt` 增补体裁专属套话黑名单。
4. 建书时运行：`novel-forge init <目录> --title "书名" --profile <你的模板名>`。
