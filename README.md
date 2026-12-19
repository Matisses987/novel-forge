<p align="center">
  <img src="./assets/logo.jpeg" alt="Novel Forge" width="128" />
</p>

# Novel Forge

本地优先的 **Google Antigravity 原生 AI 小说写作插件**。

以 **纯 Markdown / YAML / Git 书稿仓库** 为底层，结合 **Codex 精确词条**、**SQLite FTS5（CJK 2-gram）+ 外部 Embedding API 混合检索**、**节奏曲线控制** 与 **程序化硬校验**。提供**全自动（`auto`）**与**半自动（`semi`）**两种清晰模式——两种模式都不在大纲、节拍、设定等细碎步骤反复打断。

完整架构与设计说明见 [DESIGN.md](./DESIGN.md)。

---

## 核心特性

- **双模式创作（`/novel-auto`）**：
  - **`auto`（全自动，默认）**：人提供需求或梗概后，AI 自主完成**整本书**的策划与创作（总纲、跨卷续纲、初始 Codex、逐章节拍与 `pacing` 节奏曲线、起草、硬校验自改、摘要/设定沉淀、定稿与 Git 提交、完成后自动导出）。
  - **`semi`（半自动）**：同样跳过所有细碎确认，但**每完成一章（写入 `drafts/chXXX.md` 并自检修订完毕）停下来由你审阅**；提出修改意见后由 AI 改完再看，你同意后定稿提交 Git 并自动继续下一章。引擎层在 `semi` 模式下禁止 `--auto` 定稿，保证不会跳过审阅。
- **单执笔 + 独立审稿与去 AI 味润色子代理（`novel-reviewer` / `novel-polisher`）**：所有正文起草与修订始终由同一个主 AI 完成（保证全书文风、语气与人物口癖统一）；两个子代理均**严格只读**（仅 `read_file` + `send_message`）：
  - **`novel-reviewer`**：在硬校验后用独立上下文挑刺（设定/吃书、POV 越界、节奏结构与 AI 味），报告保存至 `.novel/reviews/chXXX.md`，由主 AI 修订。支持 `review.mode: "single"`（默认，1 个子代理）或 `"panel"`（3 个并行）。
  - **`novel-polisher`**：在审稿修改完成后，调用用户自行安装的外部去 AI 味 Skill（默认探测 `master-humanizer-skill` 及其 `genres/novel.md`，也可在 `book.yaml` 改为 `humanizer-zh` 或自定义路径），叠加 **3 条小说护栏**（禁联网搜索、禁改事实/剧情/POV 边界、禁硬塞议论文成语），输出逐句改写清单至 `.novel/polishes/chXXX.md`，由主 AI 择优落笔并复跑硬校验。**未安装该外部 Skill 时自动跳过，不影响使用。**
- **文件即数据库（零黑盒）**：每本书都是独立文件夹，所有大纲、设定、节拍、草稿、定稿均为可读 Markdown/YAML，自动初始化 Git 并忽略 `.novel/` 索引。
- **Git 快照兜底 + 防误覆盖**：每章定稿自动打一个最小范围 Git 提交（随时可回滚）；若检测到 `chapters/` 中存在**未提交的本地手改**，两种模式下都会主动拦截防丢稿。支持随时在 `book.yaml` 中切换 `workflow.mode`（`auto` ↔ `semi`）。
- **四层上下文召回与混合检索**：
  1. 必选骨架（总纲、当前卷纲、上章摘要、上章末尾片段）；
  2. 精确 Codex 词条（`always_include` → 显式 `cast`/`codex_refs` → 别名/触发词命中）；
  3. SQLite FTS5（CJK 2-gram 影子分词，无需 `jieba` 即可精准命中中文 2 字人名）；
  4. 本地向量语义 RAG（float32 BLOB + `numpy` 余弦相似度 + RRF 融合；切换模型/维度时拦截混检并提示 `reindex`；未配 Key 或断网自动降级为 `fts_only`）。
- **程序化硬校验（`/novel-check`）**：字数范围、高频重复 n-gram、连续句首重复、可定制 AI 套话黑名单、低置信度疑似未登记人名提示。
- **可切换体裁模板**：内置 `speculative-drama`（中长篇剧情 / 幻想 / 科幻：人物弧光、主题母题、硬设定、多线时间线）与 `custom` 空白模板。
- **看板与外部协作**：自动生成 `DASHBOARD.md` 供预览；`/novel-pack` 一键生成**不含任何 API Key** 的单文件上下文包，方便粘贴或上传至 Gemini 网页聊天协作。

---

## 安装

### 方式一：通过 Antigravity CLI 从 GitHub 安装

```bash
agy plugin install github:Matisses987/novel-forge
~/.gemini/config/plugins/novel-forge/scripts/setup-venv.sh
```

### 方式二：从源码或 Release 压缩包安装

```bash
# 克隆仓库（或解压 Release 压缩包）
git clone https://github.com/Matisses987/novel-forge.git
cd novel-forge

# 链接到 Antigravity 全局插件目录
mkdir -p ~/.gemini/config/plugins
ln -sfn "$(pwd)" ~/.gemini/config/plugins/novel-forge

# 创建隔离的 Python 虚拟环境（默认位于 ~/.local/share/novel-forge/.venv，避免插件监听扫描依赖）
./scripts/setup-venv.sh
```

> **依赖说明**：需要 Python 3.10+（内置 SQLite FTS5）与 Git。`setup-venv.sh` 会自动兼容缺少 `python3-venv` 的 Debian/Ubuntu 环境（回退至 `python3 -m venv --without-pip` + `pip3 --python`）。

---

## 配置外部 Embedding API（可选）

正文起草与推理 100% 复用你的 Antigravity 订阅；向量语义检索仅调用外部 Embedding API（支持 **OpenAI 兼容接口** 与 **Gemini Embedding**）。**未配置时自动降级为 Codex + FTS5**，不影响写作。

创建 `~/.config/novel-forge/config.env`（`chmod 600`），或在 shell 环境变量中配置（**严禁将 API Key 写入 `book.yaml` 或 Git 仓库**）：

```bash
# OpenAI 兼容接口（默认）
NOVEL_EMBED_PROVIDER=openai
NOVEL_EMBED_BASE_URL=https://api.example.com/v1
NOVEL_EMBED_MODEL=your-embedding-model
NOVEL_EMBED_API_KEY=your_api_key_here
```

或使用 Gemini Embedding：

```bash
NOVEL_EMBED_PROVIDER=gemini
NOVEL_EMBED_MODEL=gemini-embedding-001
NOVEL_EMBED_API_KEY=your_gemini_api_key_here
```

检查环境与连通性：

```bash
~/.gemini/config/plugins/novel-forge/bin/novel-forge doctor --ping
```

---

## 工作流与 Skill 一览

| 指令 | 说明 |
| :--- | :--- |
| **`/novel-auto`** | **主力入口**：支持 `auto`（给需求后全自动完成全书）与 `semi`（每写完一章停下审阅，同意后继续下一章） |
| `/novel-init` | 按体裁模板与模式（`--mode auto\|semi`）初始化新书、`git init` 与 `DASHBOARD.md` |
| `/novel-codex` | 维护人物弧光卡、世界观硬设定、势力、地点与 `codex/timeline.md` |
| `/novel-outline` | 编写或修订总纲（`outline/premise.md`）、卷纲与节奏规划 |
| `/novel-beat` | 规划单章节拍与 `pacing` 档位（直接就绪，不阻塞） |
| `/novel-draft` | 四层上下文召回（含近 3 章节奏参考），起草或局部改写到 `drafts/` |
| `/novel-check` | 运行程序化硬校验；对草稿中的 `error`/明显 `warn` 自动修订（最多 `max_self_revisions` 轮） |
| `/novel-review` | 派发只读 `novel-reviewer` 子代理（`single` 单审或 `panel` 三路并行）审稿并由主 AI 修订 |
| `/novel-polish` | 派发只读 `novel-polisher` 子代理加载外部去 AI 味 Skill 输出逐句改写清单，由主 AI 择优落笔 |
| `/novel-finalize` | 写入 `chapters/`、生成摘要、更新 Codex、建索引并提交 Git 快照（`auto` 用 `--auto`，`semi` 经审阅同意后用 `--confirm`） |
| `/novel-query` | 跨书混合检索（精确 Codex + FTS5 + 向量 RAG） |
| `/novel-pack` | 生成不含任何 Key 的单文件上下文包，方便粘贴/上传至 Gemini 网页聊天 |
| `/novel-export` | 导出已定稿章节为合并版 `.md` 或 `.txt` |

---

## 常用 CLI 命令

```bash
NF="$HOME/.gemini/config/plugins/novel-forge/bin/novel-forge"

"$NF" doctor                                         # 环境体检
"$NF" doctor --ping                                  # 含 Embedding 连通性测试
"$NF" init ~/novels/demo --title "示例书名" --mode auto   # 初始化新书（可选 --mode semi）
"$NF" status --book ~/novels/demo                    # 状态总览
"$NF" index --book ~/novels/demo                     # 增量更新 FTS5 + 向量索引
"$NF" reindex --book ~/novels/demo                   # 切换 Embedding 模型/维度后重建
"$NF" query "林渊 观测站" --book ~/novels/demo        # 混合检索
"$NF" check 1 --book ~/novels/demo                   # 硬校验草稿
"$NF" pack 1 --task draft --book ~/novels/demo       # 导出上下文协作包
"$NF" finalize 1 --auto --book ~/novels/demo         # 全自动模式定稿（semi 模式经审阅同意后用 --confirm）
"$NF" export --format md --book ~/novels/demo        # 导出已定稿整书
```

---

## 运行测试

```bash
~/.local/share/novel-forge/.venv/bin/python -m pytest -v
```

## 许可证

[MIT](./LICENSE)
