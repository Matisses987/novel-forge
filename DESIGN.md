# Novel Forge 设计文档（MVP）

> 面向个人创作的 **Antigravity 原生 AI 写小说插件**。  
> 以“纯 Markdown/JSON 书稿仓库 + 精确 Codex + 本地混合检索 RAG + 导演-执笔人机协作”为核心，原生复用 Antigravity 的模型、工具与 Sidecar Studio 预览能力。

---

## 1. 概述与设计原则

### 1.1 背景与取舍
结合对主流开源与商业 AI 写作项目的调研（如 `webnovel-writer`、`chinese-novelist-skill`、`oh-story-claudecode`、`AI_NovelGenerator`、Novelcrafter、Sudowrite、NovelAI），本项目采取以下取舍：

- **文件即数据库（零黑盒）**：借鉴 Skill 挂载流（`webnovel-writer` 等），所有大纲、设定、节拍、草稿、定稿均为可读的 Markdown/JSON，可用任意编辑器查看与 Git 版本管理。
- **把写作工具长在 Antigravity 里**：不重写重型 Electron 编辑器，不通过反代/提取 Token 绕过 Antigravity 或 Gemini 网页聊天认证（完全遵循 Antigravity 服务条款）；通过原生插件复用现有模型与工具。
- **Codex + 混合检索，而非纯 RAG**：单纯向量检索容易丢失精确人名、硬设定和全局因果链，因此采用“分层摘要 + Codex 精确触发 + SQLite FTS5 + 向量语义 RAG”的四层召回。
- **节拍（Beats）桥梁与人类定稿权**：借鉴 Sudowrite 与 Novelcrafter，在“章纲 → 正文”之间引入需作者确认的节拍层；所有正文最终定稿权严格保留在作者手中。
- **内核与体裁解耦**：先做精简通用内核，不同体裁的目录脚手架、字段、字数与节奏要求由可切换的 `Genre Profile` 提供。

### 1.2 非目标（MVP 不做）
- 不做独立桌面/Web 前端编辑器（直接使用 Antigravity 对话 + Sidecar Studio 预览 + 你顺手的本地文本编辑器）。
- 不做多用户/对外分发打包/权限体系。
- 不做全自动“一键挂机写整本”流水线。
- 不接入非官方 Gemini 网页聊天逆向接口（改为提供 `novel-pack` 一键上下文打包，方便手动粘贴/上传协作）。
- 不在 MVP 中引入本地大模型/Ollama/PyTorch 或重型向量数据库服务。

---

## 2. 已确认的设计决策

| 维度 | 最终决策 |
| :--- | :--- |
| **目标用户** | 纯自用，追求趁手与高质量 |
| **产品形态与模型** | 标准 **Antigravity 全局插件**，开发于本仓库并挂载到 `~/.gemini/config/plugins/novel-forge` |
| **体裁与架构** | 精简通用内核 + 可切换体裁模板；MVP 预置 **`speculative-drama`**（中长篇剧情 / 幻想 / 科幻）+ **`custom`** 空白模板 |
| **人机分工** | **导演-执笔共创**：作者定大纲与节拍，AI 写初稿与局部改写，作者精修并掌握定稿权；绝不未经确认覆盖 `chapters/` |
| **章节粒度** | 卷/部（可按模板关闭）→ 章 → **节拍清单**（节拍块可标 POV 视角与时间线分支）→ 单文件正文 |
| **记忆与防吃书** | 分层摘要（书/卷/章）+ Codex 精确词条/别名 + 本地单文件 SQLite（FTS5 全文 + 向量 RAG 混合检索） |
| **Embedding 方案** | 外部 API，默认 **OpenAI 兼容接口**（同时支持 **Gemini Embedding**）；未配 Key 或断网时自动降级为 **Codex + FTS5** |
| **MVP 质量控制** | **程序化硬校验脚本**（字数范围、高频重复词/句式、AI 套话黑名单、疑似未登记人名/词条提示） |
| **可视化与 Gemini 联动** | 自动生成 `DASHBOARD.md` 供 Sidecar Studio 预览；提供 `novel-pack` 打包当前章上下文，方便与 Gemini 网页聊天协作 |
| **书稿存放与版本** | 每本书独立目录；初始化自动 `git init` + `.gitignore`，定稿确认后提交 Git 快照；支持导出合并版 **Markdown / TXT** |

---

## 3. 整体架构与数据流

系统分为三层，职责清晰解耦：

1. **Antigravity 插件层（`skills/` + `rules/`）**：负责自然语言交互、渐进式披露、人类确认闸门、调用引擎 CLI、起草与改写正文。
2. **确定性 Python 引擎层（`engine/`）**：负责所有不应依赖 LLM “自觉”的确定性工作——建书脚手架、Codex 触发匹配、SQLite FTS5 + 向量混合检索、硬校验、上下文打包、看板生成、定稿闸门与 Git 提交、导出。
3. **纯文本书籍仓库层（每本书独立目录）**：仅存放 Markdown/YAML/JSON 与 Git 历史；可重算的索引与临时包全部放在 `.novel/` 中并被 Git 忽略。

```mermaid
flowchart LR
    U["作者 (总导演)"] <--> AGY["Antigravity 插件层 (Skills / Rules)"]
    AGY <--> CLI["Python 引擎 CLI (novel-forge)"]
    CLI --> BOOK["书籍仓库 (Markdown / YAML / Git)"]
    CLI --> IDX["本地索引 (.novel/index.sqlite: FTS5 + 向量)"]
    CLI -.-> EMB["外部 Embedding API (OpenAI 兼容 / Gemini)"]
    CLI --> DASH["DASHBOARD.md / packs / exports"]
    DASH --> SC["Sidecar Studio 预览"]
    DASH -.-> GEM["Gemini 网页聊天 (手动上传上下文包)"]
```

---

## 4. 插件仓库与全局安装方案

### 4.1 仓库目录结构
将可挂载的插件本体放在 `plugins/novel-forge/` 下，将 `.venv/`、`tests/` 和设计文档留在仓库根目录，原因有二：
- 避免 Antigravity 插件监听扫描 `.venv/` 内的大量第三方文件；
- 同时兼容 `~/.gemini/config/plugins/` 软链与 `plugins.json`（单层扫描）两种挂载方式。

```text
<repo-root>/
├── DESIGN.md                        # 本设计文档
├── README.md                        # 快速上手与配置说明
├── requirements.txt                 # 锁定依赖（python3 -m venv + pip freeze）
├── .gitignore                       # 忽略 .venv/、__pycache__/、.pytest_cache/ 等
├── .venv/                           # 插件统一 Python 虚拟环境（不污染任何书稿目录）
├── tests/                           # 引擎单元测试与端到端冒烟测试
└── plugins/
    └── novel-forge/                 # 自包含的 Antigravity 原生插件目录
        ├── plugin.json              # 插件清单（仅使用官方支持的顶层字段）
        ├── README.md                # 插件面向用户的简明说明
        ├── bin/
        │   └── novel-forge          # 入口封装脚本（解析 realpath，定位 .venv 与 engine）
        ├── rules/
        │   └── AGENTS.md            # 极简常驻护栏规则（无 frontmatter，仅对书稿目录生效）
        ├── profiles/
        │   ├── speculative-drama/   # 主力模板：中长篇剧情 / 幻想 / 科幻
        │   │   ├── profile.yaml
        │   │   ├── templates/       # premise/volume/beat/character/world/timeline 模板
        │   │   └── cliches.txt      # 可选体裁扩展 AI 套话黑名单
        │   └── custom/              # 最小空白模板 + 扩写说明
        ├── skills/                  # 10 个核心工作流 Skill（按需加载）
        │   ├── novel-init/SKILL.md
        │   ├── novel-codex/SKILL.md
        │   ├── novel-outline/SKILL.md
        │   ├── novel-beat/SKILL.md
        │   ├── novel-draft/SKILL.md
        │   ├── novel-check/SKILL.md
        │   ├── novel-finalize/SKILL.md
        │   ├── novel-query/SKILL.md
        │   ├── novel-pack/SKILL.md
        │   └── novel-export/SKILL.md
        └── engine/
            ├── novel_forge/
            │   ├── cli.py           # 子命令入口与 --json 输出
            │   ├── config.py        # 配置与环境变量加载（含凭据隔离）
            │   ├── book.py          # book.yaml / profile / 章节定位与排序
            │   ├── codex.py         # frontmatter 解析与别名/触发词匹配
            │   ├── tokenizer.py     # 中文 CJK 2-gram + 英文词切分
            │   ├── embedding.py     # OpenAI 兼容 & Gemini Embedding 客户端与降级
            │   ├── store.py         # SQLite schema、增量索引、FTS5 + 向量 RRF 检索
            │   ├── checker.py       # 程序化硬校验引擎
            │   ├── packer.py        # 上下文打包器（供 draft 与 Gemini 网页）
            │   ├── dashboard.py     # DASHBOARD.md 生成器
            │   ├── finalize.py      # 定稿安全闸门与 Git 提交
            │   └── exporter.py      # 合并版 Markdown / TXT 导出
            └── data/
                └── cliches_zh.txt   # 通用中文 AI 套话词表
```

### 4.2 `plugin.json` 规范
仅包含 Antigravity 官方允许的顶层字段（未知字段会被静默丢弃），插件名 `novel-forge` 已核查与 `~/.gemini/config/plugins/` 现有插件无冲突：

```json
{
  "name": "novel-forge",
  "displayName": "Novel Forge",
  "description": "Local-first AI novel writing workflow with Codex memory, hybrid FTS5 + vector RAG, beat-first drafting, deterministic quality checks, and Git-backed finalization.",
  "version": "0.1.0",
  "suggestedPrompts": [
    "在当前目录初始化一本新的中长篇幻想/科幻小说",
    "为下一章规划带 POV 和时间线标注的节拍清单",
    "检索全书设定与前文并起草当前章节初稿"
  ]
}
```

### 4.3 `rules/AGENTS.md` 设计约束
Antigravity 会将已启用插件的 `rules/AGENTS.md` 常驻注入上下文（纯 Markdown，无 frontmatter）。为避免干扰日常编程对话，内容控制在 **10 行以内**：
- 明确作用域：**仅当当前操作目录（或其父目录）包含 `book.yaml`，或用户显式调用 `novel-*` 技能时生效**。
- 仅写三条不可妥协的红线：
  1. 绝不未经用户明确确认直接创建或覆盖 `chapters/` 下的定稿文件；
  2. 起草正文前必须存在 `status: approved` 的节拍文件（除非用户明确要求跳过）；
  3. 绝不向书稿仓库、日志或对话输出中写入 Embedding API Key。

### 4.4 全局安装与发现
- **首选**：建立符号链接 `~/.gemini/config/plugins/novel-forge` → `<repo-root>/plugins/novel-forge`。
- **兜底**：若实测 Antigravity 不跟随插件目录软链，则通过 `~/.gemini/config/plugins.json` 的 `entries` 显式注册 `<repo-root>/plugins`（单层扫描即发现 `novel-forge`）。
- **绝不手动编辑** `~/.gemini/config/config.json`；启用/停用或管理统一通过 `[Novel Forge](customization://novel-forge)` 页面完成。
- **脚本调用路径**：各 `SKILL.md` 统一调用 `~/.gemini/config/plugins/novel-forge/bin/novel-forge`（或相对链接 `../../bin/novel-forge`），并对含空格路径严格加引号。

---

## 5. 单本书籍目录与文件 Schema

### 5.1 目录树
```text
my-book/
├── .git/                    # novel-init 自动初始化
├── .gitignore               # 忽略 .novel/、.env、*.local.yaml、.DS_Store 等
├── book.yaml                # 书籍元数据、模板、目标字数、POV 列表、Embedding 非敏感配置
├── DASHBOARD.md             # 自动生成：进度/字数/人物弧光/最近定稿（供 Sidecar Studio 预览）
├── outline/
│   ├── premise.md           # 核梗、主题、母题、故事总纲
│   └── volumes/             # 卷/部纲（如 vol-01.md；短篇模板可省略）
├── codex/
│   ├── characters/          # 人物卡与弧光（如 lin-yuan.md）
│   ├── world/               # 硬设定规则、科技/魔法体系
│   ├── factions/            # 势力/组织
│   ├── locations/           # 地点/场景空间
│   └── timeline.md          # 多线时间线总表
├── beats/                   # 章节节拍清单（如 ch001.md）
├── drafts/                  # 草稿区（可自由迭代与局部改写）
├── chapters/                # 定稿区（受规则保护，仅经确认写入）
├── summaries/               # 自动/确认生成的章与卷摘要（如 ch001.md、vol-01.md）
├── exports/                 # 导出的整书 .md / .txt
└── .novel/                  # Git 忽略：index.sqlite、packs/、checks/
```

### 5.2 `book.yaml` 示例
```yaml
schema_version: 1
title: "示例书名"
language: "zh-CN"
profile: "speculative-drama"
use_volumes: true

chapter_defaults:
  min_words: 2500
  max_words: 5000
  povs:
    - "林渊"
    - "苏晴"
  timelines:
    - "主线"
    - "十年前"

retrieval:
  codex_budget_chars: 6000
  rag_budget_chars: 4000
  rag_top_k: 6
  prev_chapter_tail_chars: 800
  chunk_size_chars: 500
  chunk_overlap_chars: 100

embedding:
  provider: "openai"          # openai（默认兼容接口）| gemini | disabled
  model: "BAAI/bge-m3"        # 仅记录模型名，切模型/维度时触发重建提示
  # base_url 与 api_key 优先放环境变量或 ~/.config/novel-forge/config.env，严禁把 Key 写在此处
  base_url_env: "NOVEL_EMBED_BASE_URL"
  api_key_env: "NOVEL_EMBED_API_KEY"
  timeout_seconds: 20
  batch_size: 16

checks:
  enable_default_cliches: true
  extra_cliches: []
  allow_cliches: []           # 本书允许使用的词（覆盖默认黑名单）
  ignore_terms: []            # 白名单（跳过“疑似未登记人名”提示）
  repeat_ngram_min_len: 2
  repeat_ngram_max_len: 6
  repeat_ngram_threshold: 8   # 单章出现次数阈值
  consecutive_opener_limit: 3 # 连续多少句同开头触发警告
```

### 5.3 Codex 词条规范（`codex/<category>/<slug>.md`）
```markdown
---
id: char-lin-yuan
type: character              # character | world | faction | location | item | rule
name: 林渊
aliases: ["阿渊", "林观测员"]
triggers: ["星门观测站", "旧历72年"]
status: active               # active | dormant | deceased | resolved
pov: true
arc_stage: "第一幕·动摇"
always_include: false        # 极少数核心铁律可设为 true
updated_chapter: 1
---

## 核心定位
一句话概括人物定位与戏剧功能。

## 内在信念与缺陷
- 初始信念：
- 核心缺陷/执念：
- 渴望 vs 需求：

## 外在特征与说话风格
（供 AI 保持口癖与描写一致）

## 关键关系
- 与 [[苏晴]]：

## 弧光演变记录
- 第 1 章：
```

### 5.4 节拍清单规范（`beats/ch001.md`）
同一章内用节拍块标注 POV 视角与时间线分支，兼顾多线叙事与清爽目录：

```markdown
---
chapter: 1
volume: 1
title: "余烬信号"
status: draft                # draft | approved（仅 approved 可直接进入 novel-draft）
target_words: 3500
timelines: ["主线", "十年前"]
povs: ["林渊", "苏晴"]
cast: ["char-lin-yuan", "char-su-qing"]
codex_refs: ["world-star-gate"]
---

## 本章核心目的
推动哪条剧情线、体现哪个人物弧光变化或主题母题。

## 节拍 1（POV：林渊｜时间线：主线｜地点：观测站 C 区）
- **目标**：
- **冲突/阻碍**：
- **结果/转折**：
- **关键细节与伏笔**：

## 节拍 2（POV：苏晴｜时间线：十年前｜地点：旧港档案室）
- **目标**：
- **冲突/阻碍**：
- **结果/转折**：
- **与节拍 1 的呼应**：
```

### 5.5 章节正文 Frontmatter（`drafts/ch001.md` 与 `chapters/ch001.md`）
```markdown
---
chapter: 1
volume: 1
title: "余烬信号"
povs: ["林渊", "苏晴"]
timelines: ["主线", "十年前"]
status: draft                # draft | final
finalized_at: null           # finalize 时自动写入 ISO-8601 时间戳
---

# 第一章 余烬信号

（正文内容……）
```

---

## 6. 核心工作流与 Skill 矩阵

### 6.1 10 个核心 Skill

| Skill | 作用 | 主要输入 | 产出 / 写入 | 人类确认闸门 | 调用的引擎命令 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `novel-init` | 初始化一本新书 | 书名、目录、体裁模板 | 完整目录、`book.yaml`、`DASHBOARD.md`、`git init` | 无（但目标目录非空且含 `book.yaml` 时中止） | `novel-forge init` |
| `novel-codex` | 新建/查询/更新设定卡、人物弧光与时间线 | 设定描述或改动请求 | `codex/**/*.md`、`codex/timeline.md` | 修改已有硬设定前先展示变更摘要 | `novel-forge index` |
| `novel-outline` | 共创核梗、主题、总纲与卷/部纲 | 灵感/方向 | `outline/premise.md`、`outline/volumes/*.md` | 大纲改动由作者审阅 | `novel-forge index` |
| `novel-beat` | 规划单章节拍（含 POV、时间线、出场词条） | 卷纲、上章摘要、作者想法 | `beats/chXXX.md` | **强闸门**：默认写 `status: draft`，经作者拍板后才改为 `approved` | `novel-forge query` |
| `novel-draft` | 按需召回上下文，起草或局部改写初稿 | 已 `approved` 的节拍 + 打包上下文 | `drafts/chXXX.md` | 若节拍未 `approved`，先提醒确认；仅写 `drafts/`，不碰 `chapters/` | `novel-forge pack` |
| `novel-check` | 运行程序化硬校验并解读结果 | `drafts/chXXX.md`（或指定定稿） | `.novel/checks/chXXX.md` | 无（只读正文） | `novel-forge check` |
| `novel-finalize` | 定稿、摘要沉淀、提案更新设定、建索引、提交 Git | 校验通过的草稿（含作者手改） | `chapters/chXXX.md`、`summaries/chXXX.md`、`DASHBOARD.md`、Git commit | **双闸门**：① 明确确认才写入/覆盖 `chapters/`；② Codex/时间线更新提案逐项确认后才落盘 | `novel-forge finalize` / `index` / `dashboard` |
| `novel-query` | 跨书混合检索（精确 Codex + FTS5 + 向量） | 自然语言问题或关键词 | 终端/对话回答（附来源文件与章节号） | 无（只读） | `novel-forge query` |
| `novel-pack` | 生成可独立投喂 Gemini 网页聊天的上下文包 | 章节号、可选任务说明 | `.novel/packs/chXXX-pack.md` | 无 | `novel-forge pack` |
| `novel-export` | 导出已定稿整书 | 范围（全书/指定卷）、格式（`md`/`txt`） | `exports/<title>.md` 或 `.txt` | 无（只读 `chapters/`，默认跳过草稿） | `novel-forge export` |

### 6.2 与 Gemini 网页聊天的协作闭环
1. 运行 `novel-pack` 生成 `.novel/packs/chXXX-pack.md`（自包含：总纲/卷纲摘要、命中 Codex、检索到的前文片段、上章摘要、本章节拍、硬约束提示；**绝不包含任何 API Key**）。
2. 你在 Sidecar Studio 中预览，或直接上传/粘贴到 Gemini 网页聊天，用于换视角头脑风暴、局部描写打磨或替代模型起草。
3. 将满意的版本粘贴回 `drafts/chXXX.md`（或发回 Antigravity 对话），后续照常执行 `novel-check` → `novel-finalize`。

---

## 7. 长期记忆与混合检索引擎（Hybrid RAG）

### 7.1 四层上下文组装（`pack`）
为在“不漏设定”和“不爆上下文”之间取得平衡，按固定预算分层组装：
1. **必选骨架层**：`outline/premise.md`（或精简版）、当前卷纲、`beats/chXXX.md`、上一章 `summaries/ch(XXX-1).md`、上一章定稿末尾约 800 字（保持叙事衔接与语感）。
2. **精确 Codex 层**（默认预算 6,000 字）：
   - `always_include: true` 的核心铁律词条；
   - `beats/chXXX.md` 中 `cast` 与 `codex_refs` 显式引用的词条；
   - 节拍正文中命中 `name` / `aliases` / `triggers` 的词条；
   - 超预算时按上述优先级截断，并在报告中列出被截断的词条 ID。
3. **FTS5 关键词召回层**：针对中文 2 字人名（如“林渊”“苏晴”），SQLite 默认 `unicode61` 会把整句中文当单个词。因此为每个 chunk 维护一列 **影子分词文本**：连续中文按 **CJK 2-gram（bigram）** 展开（单字保留 unigram），英文/数字保留原词，再用 `unicode61` 建 FTS5 索引——无需安装 `jieba` 即可精准命中中文 2 字人名与专有名词。
4. **向量语义 RAG 层**：将节拍摘要/查询语句编码为向量，与 `index.sqlite` 中存储的 `float32` BLOB 向量做余弦相似度计算（30 万–100 万字小说约 1,000–2,500 个 chunk，在 CPU 上配合 `numpy` 仅需数毫秒）。

FTS5 与向量召回结果使用 **RRF（Reciprocal Rank Fusion）** 融合排序：

$$
\text{score}(d) = \sum_{r \in \{\text{fts}, \text{vec}\}} \frac{1}{k + \text{rank}_r(d)}, \quad k = 60
$$

随后去重（排除已在第 1、2 层完整注入的文件）并按 `rag_budget_chars` 截断。

### 7.2 SQLite 索引结构与增量更新
单文件 `.novel/index.sqlite`（可随时删除重建）：
- `index_meta(key, value)`：记录 `schema_version`、`embedding_provider`、`embedding_model`、`embedding_dim`、`updated_at`。
- `files(path PRIMARY KEY, kind, chapter, sha256, mtime, updated_at)`：用于跳过未改动文件的增量索引。
- `chunks(id PRIMARY KEY, file_path, chunk_index, heading, text, text_tokens, vector BLOB, char_len)`。
- `chunks_fts USING fts5(text_tokens, content='chunks', content_rowid='id')`（外部内容表，节省体积）。

**模型/维度一致性保护**：若 `book.yaml` 或环境变量中的 Embedding 模型/返回维度与 `index_meta` 不一致，引擎拒绝静默混合不同空间的向量，返回明确错误并提示执行 `novel-forge reindex`。

### 7.3 凭据读取与自动降级
- **读取顺序**：环境变量（`NOVEL_EMBED_API_KEY`、`NOVEL_EMBED_BASE_URL`、`NOVEL_EMBED_MODEL`、`NOVEL_EMBED_PROVIDER`） > `~/.config/novel-forge/config.env`（`key=value` 格式，权限 `0600`） > `book.yaml` 中的非敏感字段（`provider`、`model`、`timeout_seconds`）。
- **OpenAI 兼容接口（默认）**：`POST {base_url}/embeddings`，支持硅基流动、智谱、OpenRouter、自建中转等标准返回格式。
- **Gemini Embedding 接口（可选）**：`POST https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents`。
- **优雅降级**：当 `provider: disabled`、未配置 API Key、请求超时或返回网络错误时：
  - `index` 仍正常更新 FTS5 索引（仅跳过/标记缺失向量，并在输出中提示）；
  - `query` / `pack` 自动降级为 **Codex + FTS5**，在 JSON 与 Markdown 输出头显式标注 `retrieval_mode: fts_only` 及降级原因，绝不中断写作流程。

---

## 8. 程序化硬校验引擎（`novel-check`）

所有检查完全确定性、毫秒级完成、结果写入 `.novel/checks/chXXX.md`（并支持 `--json`）：

| 检查项 | 级别 | 规则说明 |
| :--- | :--- | :--- |
| **字数范围** | `error`（空稿） / `warn`（越界） | 剥离 YAML frontmatter 与 Markdown 标题/符号后，统计中文字符 + 英文词数，对比 `book.yaml` 的 `min_words` / `max_words` |
| **高频重复词/短语** | `warn` | 统计章节内长度为 `repeat_ngram_min_len..max_len` 的高频中文 n-gram，过滤常见虚词/停用词与已登记人名/专有名词，超过阈值则列出 Top 项与次数 |
| **连续句首重复** | `warn` | 检测连续 `>= consecutive_opener_limit` 个句子/段落以相同 2–3 字开头（如连续“他看着……/他转身……/他缓缓……”） |
| **AI 套话黑名单** | `warn` | 匹配 `cliches_zh.txt` + `profile/cliches.txt` + `extra_cliches` − `allow_cliches`（如“不禁”“宛如”“仿佛一记重锤”“眼底闪过一丝”等），给出行号与上下文片段 |
| **疑似未登记词条/人名** | `info` | 结合高频 2–3 字候选词与中文常见称谓/动词前主语启发式（排除停用词、`codex/` 已有词条及 `ignore_terms`），提示“可能是新出场人物或专有名词，建议补录 Codex 或加入白名单” |

---

## 9. 体裁模板体系（Genre Profiles）

### 9.1 `speculative-drama`（MVP 主力）
面向 **中长篇剧情 / 幻想 / 科幻**：
- 启用分卷（`use_volumes: true`），不强制网文式章末钩子。
- 默认 `codex/` 子目录：`characters/`（强调信念/缺陷/弧光阶段）、`world/`（强调硬设定规则与代价）、`factions/`、`locations/`，并附 `timeline.md`（多线时间轴表：历法时间 / 分支线 / 章节 / 关键事件 / 涉及人物）。
- `premise.md` 强调：核心前提（What-if）、主题与反题、核心母题、三幕/多卷结构、主要 POV 弧光交汇点。
- `beats` 模板强调：目标-冲突-转折、POV 视角、时间线分支、与他线/主题的呼应。
- 默认单章字数：`2500–5000`。

### 9.2 `custom`（最小空白模板）
仅含最小 `book.yaml`、`premise.md`、空 `codex/` 与通用 `beats` 模板；`use_volumes: false`，方便你按任意体裁自行复制扩展（新增模板只需在 `profiles/` 下复制文件夹并修改 `profile.yaml` 与 `templates/`）。

---

## 10. Python 引擎 CLI 契约与依赖

### 10.1 环境与依赖
遵循隔离原则，使用本机已验证的 **Python 3.12**（`sqlite3 3.45.1` 已内置 FTS5）与 `python3 -m venv .venv` + `pip` + `requirements.txt`：
- 运行依赖：`PyYAML`、`numpy`（`numpy` 不可用时可回退纯标准库 `array`/`math`）。
- 网络与存储：均使用标准库 `urllib.request` 与 `sqlite3`（零 C++ 编译依赖）。
- 测试依赖：`pytest`。

### 10.2 子命令清单
所有命令统一支持 `--book <path>`（默认从当前目录向上查找 `book.yaml`）与 `--json`：

```text
novel-forge init <dir> --title <标题> [--profile speculative-drama|custom]
novel-forge status                      # 书籍状态、未提交 Git 变更、索引新鲜度
novel-forge index                       # 增量更新 FTS5 与向量索引
novel-forge reindex                     # 清空并全量重建索引（切换 Embedding 模型后使用）
novel-forge query "<查询>" [--top-k 6] [--no-vector]
novel-forge check <chapter> [--source draft|final]
novel-forge pack <chapter> [--task draft|polish|brainstorm] [--out <path>]
novel-forge dashboard                   # 重新生成 DASHBOARD.md
novel-forge finalize <chapter> --confirm [--confirm-overwrite] [--message "<msg>"] [--no-commit]
novel-forge export --format md|txt [--volume <n>] [--out <path>]
novel-forge doctor                      # 环境体检：Python/Git/FTS5/Embedding 配置与连通性
```

---

## 11. 边界条件与安全设计

- **定稿双保险**：`finalize` 命令强制要求 `--confirm`；若 `chapters/chXXX.md` 已存在，还必须传入 `--confirm-overwrite`。执行前若检测到 `chapters/chXXX.md` 有未提交的本地手改，拒绝直接覆盖并提示用户先确认/保存。
- **Git 提交范围最小化**：`finalize` 仅 `git add` 本次涉及的定稿章节、对应摘要、已确认的 Codex/时间线更新与 `DASHBOARD.md`（跳过无关脏文件），提交信息规范如 `finalize(ch001): 余烬信号`。
- **首章与空书**：第 1 章无上章摘要、无前文 chunk 时正常打包与校验，不报错。
- **路径含空格**：本仓库路径包含空格（`novel skill`），`bin/novel-forge` 与所有 Skill 示例命令均对路径加双引号。
- **凭据安全**：`doctor` 仅显示 Key 是否已配置（例如 `set (env)` / `unset`），绝不打印明文或前缀；`pack`、`check`、`dashboard` 与日志严禁读取或回显任何 Key。
- **Git 用户信息缺失兜底**：若本机尚未配置全局 `user.name` / `user.email`，`init` 或 `finalize` 给出明确提示命令而不产生残缺提交。

---

## 12. 测试与验证计划

1. **单元测试（`tests/`）**：
   - `init` 目录脚手架、`.gitignore`、`git init` 及重复初始化防误覆盖；
   - Codex frontmatter 解析、别名/触发词精确命中与预算截断；
   - 中文 CJK 2-gram FTS5（重点覆盖 2 字人名、中英混排、特殊标点防 FTS 语法报错）；
   - Mock OpenAI 兼容与 Gemini Embedding 接口：增量 `sha256` 跳过、RRF 混合排序、模型/维度变更拒绝静默混检；
   - 无 Key / 网络异常自动降级为 `fts_only`；
   - 硬校验：字数统计、高频 n-gram、连续句首、套话黑名单与白名单覆盖、疑似未登记词条；
   - `finalize` 闸门（缺 `--confirm` / `--confirm-overwrite` / 目标脏文件）与正常 Git 提交；
   - `export` 按卷/章排序导出 Markdown 与 TXT（跳过 `drafts/`）。
2. **端到端冒烟**：在临时目录建一本 `speculative-drama` 测试书，完整跑通 `init → index → query → pack → check → finalize → export → dashboard → doctor`。
3. **插件核验**：校验 `plugin.json` JSON 语法与字段白名单、挂载 `~/.gemini/config/plugins/novel-forge`、运行 Antigravity 插件清单检查确认无冲突加载。
4. **（可选）真实 Embedding 联调**：你配好 `NOVEL_EMBED_*` 环境变量后，运行 `novel-forge doctor` 与一次 `index` / `query` 验证真实向量召回。

---

## 13. Phase 2 扩展路线图（已预留兼容接口）

以下能力不在 MVP 内实现，但数据结构与 CLI 架构已为其留好扩展口：

1. **多角色并行审稿子代理**：新增 `agents/`（设定校对 / 编辑节奏 / 读者体验），由 `novel-review` Skill 并行调度。
2. **作者手改后自动对账**：基于 `git diff` 提取作者对定稿/草稿的改动，自动提议更新 `codex/` 与 `summaries/`。
3. **伏笔与时间线预警**：引入 `codex/threads.yaml`，在 `dashboard` 与 `check` 中提醒搁置过久或时间线冲突的线索。
4. **文风样本与拆书学习**：新增 `novel-style` Skill，提炼样章为 `outline/style-guide.md` 并在 `pack` 第 1 层注入。
5. **衔接 `humanizer-zh` 去 AI 味精修**：在 `novel-check` 与 `novel-finalize` 之间增加可选润色步骤。
6. **更多体裁模板与交互看板**：新增网文、悬疑推理、轻小说、短篇模板；按需包装 `engine/` 为轻量 MCP Server / MCP Apps 看板。

---

## 14. MVP 实施步骤（待确认后执行）

1. **环境与骨架**：在仓库根目录创建 `.venv`、`.gitignore`、`requirements.txt`，搭建 `plugins/novel-forge/` 目录、`plugin.json`、`rules/AGENTS.md` 与 `bin/novel-forge`。
2. **体裁模板与词表**：编写 `speculative-drama`、`custom` 模板及通用中文套话词表 `cliches_zh.txt`。
3. **Python 引擎实现**：按模块实现 `config`、`book`、`codex`、`tokenizer`、`embedding`、`store`、`checker`、`packer`、`dashboard`、`finalize`、`exporter` 与 `cli`（含 `doctor`）。
4. **10 个 Skill 与文档**：编写 `skills/novel-*/SKILL.md` 与插件 `README.md`。
5. **测试、挂载与验证**：运行全部 `pytest` 单测与端到端冒烟，挂载到 `~/.gemini/config/plugins/novel-forge` 并核验插件发现。

---

## 15. 变更记录：v0.2.0 全自动 / 半自动双模式升级

- **双模式工作流（`workflow.mode: auto | semi`，默认 `auto`）**：两种模式都不在大纲、节拍、设定等细碎步骤反复征求确认。
  - `book.yaml` 新增 `workflow` 配置段（`mode`、`max_self_revisions: 2`、`auto_update_codex: true`、`auto_export_on_complete: true`）。`init` 新增 `--mode auto|semi`。
  - **`auto`（全自动模式）**：用户提供需求或梗概后，AI 通过 `/novel-auto` 自主完成**整本书**（建书 → 总纲与跨卷续纲 → 初始 Codex → 逐章节拍与节奏 → 起草 → 硬校验自改 → 摘要/设定/时间线沉淀 → `finalize --auto` 定稿与 Git 提交 → 完成后自动导出）。
  - **`semi`（半自动模式）**：同样跳过所有细碎确认，但**每完成一章（写入 `drafts/chXXX.md` 并完成自检修订）就停下来供用户审阅**；按修改意见修订后再次审阅，用户同意后以 `finalize --confirm` 定稿入 `chapters/` 并自动继续下一章。
- **自主节奏控制**：
  - 节拍与摘要 frontmatter 新增 `pacing`（`calm` / `rising` / `peak` / `fallout`）；`speculative-drama` 新增 `pacing_guidance`。
  - `packer.py` 自动注入近 3 章节奏与 POV 参考，辅助 AI 形成波浪式张力曲线。
- **引擎级安全边界**：
  - `finalize --auto` 在 `workflow.mode: semi` 书籍上被拒绝（确保不会跳过逐章审阅）；
  - 覆盖既有已定稿章节仍需显式 `--confirm-overwrite`（防误覆盖）；
  - `chapters/` 中存在**未提交的本地手改**时，无论 `auto` 还是 `semi` 均拒绝覆盖。

---

## 16. 变更记录：v0.3.0 单执笔 + 独立只读审稿子代理

- **明确人机/代理分工（单执笔，独立审稿）**：
  - 所有正文起草与修订始终由同一个主 AI 完成，避免多代理并行写连续章节导致的文风割裂与设定冲突。
  - 新增自定义只读子代理 `agents/novel-reviewer.md`（`subagent: true`、`mainAgent: false`、`model: inherit`，工具白名单仅含 `read_file` 与 `send_message`，绝不修改任何文件）。
  - 新增 `/novel-review` Skill，并在 `/novel-auto`、`/novel-draft` 与 `rules/AGENTS.md` 中串联到 `novel-check` 之后、`finalize`/人工审阅之前。
- **`book.yaml` 新增 `review` 配置段**：
  - `enabled: true`（默认开启，可设为 `false` 关闭）；
  - `mode: "single"`（默认，1 个独立子代理覆盖 `lore`/`editor`/`reader` 三维度）或 `"panel"`（3 个并行子代理各司其职）；
  - `max_rounds: 1`（每章最多审稿轮次，防止死循环）；
  - `save_report: true`（审稿报告保存到 `.novel/reviews/chXXX.md`，已被 `.novel/` 忽略）。

---

## 17. 变更记录：v0.4.0 可选外部去 AI 味润色子代理

- **新增只读润色子代理 `agents/novel-polisher.md`**（`subagent: true`、`mainAgent: false`、`model: inherit`，工具白名单仅含 `read_file` 与 `send_message`）与 **`/novel-polish` Skill**，串联在 `novel-review` 修订完成之后、`finalize`/人工审阅之前。
- **外部 Skill 解耦与版权合规**：
  - 不在插件仓库中内嵌任何第三方去 AI 味 Skill 文本。
  - `config.py` 新增 `resolve_polish_skill`，按 `book.yaml` 中 `polish.skill`（默认 `master-humanizer-skill`，可切换为 `humanizer-zh` 或自定义路径）与 `polish.genre_doc`（默认 `genres/novel.md`）自动探测 `<book>/.agents/skills/` 或 `~/.gemini/config/skills/`。
  - 未安装目标 Skill 时自动跳过并给出温和提示；`status` 与 `doctor` 均展示探测状态。
- **3 条小说护栏（覆盖议论文向 Skill 的冲突规则）**：禁止联网搜索、禁止改动事实/剧情/POV 边界、禁止机械替换为议论文成语。
- **保持单执笔**：润色清单保存至 `.novel/polishes/chXXX.md`（已被 `.novel/` 忽略），由主 AI 择优落笔并复跑一次 `novel-check`。
