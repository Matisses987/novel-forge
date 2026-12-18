"""Pytest fixtures for Novel Forge engine tests."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PLUGIN_DIR = (
    REPO_ROOT
    if (REPO_ROOT / "plugin.json").is_file()
    else REPO_ROOT / "plugins" / "novel-forge"
)
ENGINE_DIR = PLUGIN_DIR / "engine"

if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep tests isolated from host embedding env vars and ~/.config."""
    import novel_forge.config as cfg_mod

    monkeypatch.setenv("NOVEL_FORGE_PLUGIN_DIR", str(PLUGIN_DIR))
    for var in (
        "NOVEL_EMBED_PROVIDER",
        "NOVEL_EMBED_BASE_URL",
        "NOVEL_EMBED_MODEL",
        "NOVEL_EMBED_API_KEY",
        "GEMINI_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(cfg_mod, "USER_CONFIG_ENV", tmp_path / "no-such-config.env")


@pytest.fixture()
def sample_book(tmp_path: Path) -> Path:
    from novel_forge.book import init_book

    book_dir = tmp_path / "ember-era"
    init_book(book_dir, title="余烬纪元", profile="speculative-drama", init_git=True)

    subprocess.run(["git", "config", "user.name", "Test Author"], cwd=book_dir, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=book_dir, check=True)

    (book_dir / "codex" / "characters" / "lin-yuan.md").write_text(
        """---
id: char-lin-yuan
type: character
name: 林渊
aliases: ["阿渊", "林观测员"]
triggers: ["星门观测站"]
status: active
pov: true
arc_stage: "动摇"
always_include: false
updated_chapter: 1
---

## 核心定位
守在轨道边缘的信号记录员，习惯用铅笔在旧纸上记时间。
""",
        encoding="utf-8",
    )
    (book_dir / "codex" / "characters" / "su-qing.md").write_text(
        """---
id: char-su-qing
type: character
name: 苏晴
aliases: ["苏档案官"]
triggers: ["旧港档案室"]
status: active
pov: true
arc_stage: "潜伏"
always_include: false
updated_chapter: 1
---

## 核心定位
十年前负责封存旧港事故卷宗的档案官。
""",
        encoding="utf-8",
    )
    (book_dir / "codex" / "world" / "star-gate.md").write_text(
        """---
id: world-star-gate
type: world
name: 折叠星门代价
aliases: []
triggers: ["折跃"]
status: active
always_include: true
updated_chapter: 0
---

## 规则概述
每次开启星门折跃都会抹去观测站内七秒的局部热辐射记录。
""",
        encoding="utf-8",
    )
    return book_dir
