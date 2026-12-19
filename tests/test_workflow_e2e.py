"""End-to-end workflow, finalization safety gates, export, CLI, and plugin checks."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml

from conftest import PLUGIN_DIR
from novel_forge.errors import ExportError, FinalizeError, NovelForgeError
from novel_forge.exporter import export_book
from novel_forge.finalize import finalize_chapter
from novel_forge.frontmatter import read_markdown
from novel_forge.packer import pack_chapter
from novel_forge.store import index_book

ALLOWED_PLUGIN_FIELDS = {
    "name",
    "displayName",
    "description",
    "logo",
    "suggestedPrompts",
    "version",
    "author",
    "homepage",
    "repository",
    "disabled",
}

EXPECTED_SKILLS = {
    "novel-auto",
    "novel-init",
    "novel-codex",
    "novel-outline",
    "novel-beat",
    "novel-draft",
    "novel-check",
    "novel-review",
    "novel-polish",
    "novel-finalize",
    "novel-query",
    "novel-pack",
    "novel-export",
}


def test_pack_finalize_gates_and_export(sample_book: Path) -> None:
    index_book(sample_book)

    # Draft beat (not approved yet)
    beat_path = sample_book / "beats" / "ch001.md"
    beat_text = """---
chapter: 1
volume: 1
title: 余烬信号
status: draft
target_words: 3000
timelines: ["主线"]
povs: ["林渊"]
cast: ["char-lin-yuan"]
codex_refs: []
---

## 节拍 1（POV：林渊｜时间线：主线）
阿渊在观测站收到信号。
"""
    beat_path.write_text(beat_text, encoding="utf-8")

    with pytest.raises(NovelForgeError):
        pack_chapter(sample_book, 1, require_approved=True)

    # Standalone pack warns but succeeds
    p_draft = pack_chapter(sample_book, 1, task="brainstorm")
    assert p_draft["beat_approved"] is False
    assert Path(p_draft["pack_path"]).is_file()

    # Approve beat (auto status is also treated as ready)
    beat_path.write_text(
        beat_text.replace("status: draft", "status: auto\npacing: peak"),
        encoding="utf-8",
    )
    p_ok = pack_chapter(sample_book, 1, task="draft", require_approved=True)
    assert p_ok["beat_approved"] is True
    assert "char-lin-yuan" in p_ok["codex_included"]
    assert "world-star-gate" in p_ok["codex_included"]
    pack_content = Path(p_ok["pack_path"]).read_text(encoding="utf-8")
    assert "不含任何 API Key" in pack_content

    # Write draft + unrelated scratch file
    (sample_book / "drafts" / "ch001.md").write_text(
        "---\nchapter: 1\nvolume: 1\ntitle: 余烬信号\npovs: [林渊]\ntimelines: [主线]\nstatus: draft\n---\n\n# 第一章 余烬信号\n\n夜色沉入轨道，林渊在旧纸上记下第七秒的空白。末尾衔接句。",
        encoding="utf-8",
    )
    (sample_book / "drafts" / "ch002.md").write_text(
        "---\nchapter: 2\nvolume: 1\ntitle: 未定稿章\n---\n\n这是草稿不应被导出。",
        encoding="utf-8",
    )
    (sample_book / "scratch-unrelated.txt").write_text("do not commit", encoding="utf-8")

    # Export before any final chapter fails
    with pytest.raises(ExportError):
        export_book(sample_book, fmt="md")

    # Finalize without --confirm or --auto blocked
    with pytest.raises(FinalizeError):
        finalize_chapter(sample_book, 1, confirm=False)

    # Finalize with --auto succeeds on default workflow.mode=auto book
    fin = finalize_chapter(sample_book, 1, auto=True)
    assert fin["committed"] is True
    assert fin["overwrote"] is False
    assert (sample_book / "chapters" / "ch001.md").is_file()

    # Unrelated scratch file stays untracked
    st = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=sample_book,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "?? scratch-unrelated.txt" in st
    assert ".novel" not in st

    # Overwrite without --confirm-overwrite blocked
    with pytest.raises(FinalizeError):
        finalize_chapter(sample_book, 1, confirm=True)

    # Dirty manual edit in final chapter blocks even WITH --confirm-overwrite
    final_p = sample_book / "chapters" / "ch001.md"
    final_p.write_text(final_p.read_text(encoding="utf-8") + "\n作者手改未提交。", encoding="utf-8")
    with pytest.raises(FinalizeError):
        finalize_chapter(sample_book, 1, confirm=True, confirm_overwrite=True)

    # Commit manual edit, then overwrite succeeds
    subprocess.run(["git", "add", "chapters/ch001.md"], cwd=sample_book, check=True)
    subprocess.run(["git", "commit", "-m", "manual tweak"], cwd=sample_book, check=True)
    fin2 = finalize_chapter(sample_book, 1, confirm=True, confirm_overwrite=True)
    assert fin2["overwrote"] is True
    assert fin2["committed"] is True

    # Chapter 2 pack includes chapter 1 tail and recent pacing context
    (sample_book / "beats" / "ch002.md").write_text(
        "---\nchapter: 2\nvolume: 1\ntitle: 旧港\nstatus: auto\npacing: fallout\n---\n苏晴翻开卷宗。",
        encoding="utf-8",
    )
    p2 = pack_chapter(sample_book, 2, task="draft", require_approved=True)
    p2_text = Path(p2["pack_path"]).read_text(encoding="utf-8")
    assert "末尾衔接句" in p2_text
    assert "近期章节节奏参考" in p2_text
    assert "peak" in p2_text

    # Export md & txt skips unfinalized drafts/ch002.md
    exp_md = export_book(sample_book, fmt="md")
    assert exp_md["chapter_count"] == 1
    md_text = Path(exp_md["export_path"]).read_text(encoding="utf-8")
    assert "余烬纪元" in md_text and "不应被导出" not in md_text

    exp_txt = export_book(sample_book, fmt="txt")
    assert exp_txt["chapter_count"] == 1
    txt_text = Path(exp_txt["export_path"]).read_text(encoding="utf-8")
    assert "# " not in txt_text and "第七秒的空白" in txt_text


def test_cli_wrapper_handles_spaces_and_flag_order(tmp_path: Path) -> None:
    cli = PLUGIN_DIR / "bin" / "novel-forge"
    assert cli.is_file()
    book_dir = tmp_path / "space dir" / "my book"
    env = dict(os.environ)
    env["NOVEL_EMBED_API_KEY"] = "top-secret-never-print"

    # --json before subcommand
    proc_doc = subprocess.run(
        [str(cli), "--json", "doctor"],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    assert "top-secret-never-print" not in proc_doc.stdout
    doc = json.loads(proc_doc.stdout)
    assert doc["ok"] is True
    assert doc["fts5"] is True
    assert doc["packages"]["PyYAML"] is True
    assert doc["embedding"]["api_key_status"] == "set (env:NOVEL_EMBED_API_KEY)"

    # --json after subcommand
    proc_init = subprocess.run(
        [str(cli), "init", str(book_dir), "--title", "空格路径测试", "--json"],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    assert json.loads(proc_init.stdout)["ok"] is True

    proc_st = subprocess.run(
        [str(cli), "--book", str(book_dir), "status", "--json"],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    st = json.loads(proc_st.stdout)
    assert st["title"] == "空格路径测试"
    assert st["workflow"]["mode"] == "auto"
    assert st["review"]["enabled"] is True
    assert st["review"]["mode"] == "single"
    assert st["polish"]["enabled"] is True
    assert st["polish"]["skill"] == "master-humanizer-skill"
    assert "skill_resolved" in st["polish"]
    assert st["next_chapter"] == 1
    assert (book_dir / ".novel" / "reviews").is_dir()
    assert (book_dir / ".novel" / "polishes").is_dir()
    assert "top-secret-never-print" not in proc_st.stdout


def test_semi_mode_blocks_auto_finalize_and_cli_init(tmp_path: Path) -> None:
    from novel_forge.book import init_book

    semi_dir = tmp_path / "semi-book"
    init_res = init_book(semi_dir, title="半自动测试", mode="semi", init_git=True)
    assert init_res["mode"] == "semi"
    subprocess.run(["git", "config", "user.name", "Test Author"], cwd=semi_dir, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=semi_dir, check=True)

    (semi_dir / "drafts" / "ch001.md").write_text(
        "---\nchapter: 1\ntitle: 测试\n---\n\n正文内容。",
        encoding="utf-8",
    )
    with pytest.raises(FinalizeError):
        finalize_chapter(semi_dir, 1, auto=True)
    # Explicit confirm (after user chapter review) succeeds in semi mode
    res = finalize_chapter(semi_dir, 1, confirm=True)
    assert res["committed"] is True

    # CLI status reports semi mode and next_chapter == 2
    cli = PLUGIN_DIR / "bin" / "novel-forge"
    proc = subprocess.run(
        [str(cli), "status", "--book", str(semi_dir), "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    st = json.loads(proc.stdout)
    assert st["workflow"]["mode"] == "semi"
    assert st["next_chapter"] == 2


def test_plugin_manifest_and_skills_valid() -> None:
    manifest = json.loads((PLUGIN_DIR / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "novel-forge"
    assert set(manifest) <= ALLOWED_PLUGIN_FIELDS
    assert len(manifest.get("suggestedPrompts", [])) <= 3

    # AGENTS.md has no frontmatter
    rules_text = (PLUGIN_DIR / "rules" / "AGENTS.md").read_text(encoding="utf-8")
    assert not rules_text.lstrip().startswith("---")

    skills_dir = PLUGIN_DIR / "skills"
    found = {p.name for p in skills_dir.iterdir() if p.is_dir()}
    assert found == EXPECTED_SKILLS
    for name in EXPECTED_SKILLS:
        skill_md = skills_dir / name / "SKILL.md"
        assert skill_md.is_file()
        meta, body = read_markdown(skill_md)
        assert meta.get("name") == name
        assert isinstance(meta.get("description"), str) and len(meta["description"]) > 20
        assert body.strip()

    # Read-only reviewer and polisher subagent definitions
    forbidden_tools = {
        "write_file",
        "edit_file",
        "write_to_file",
        "replace_file_content",
        "run_command",
    }
    for agent_name in ("novel-reviewer", "novel-polisher"):
        agent_md = PLUGIN_DIR / "agents" / f"{agent_name}.md"
        assert agent_md.is_file()
        a_meta, a_body = read_markdown(agent_md)
        assert a_meta.get("name") == agent_name
        assert a_meta.get("subagent") is True
        assert a_meta.get("mainAgent") is False
        tools = set(a_meta.get("tools") or [])
        assert "read_file" in tools
        assert not (tools & forbidden_tools)
        assert a_body.strip()


def test_resolve_polish_skill_found_and_missing(tmp_path: Path) -> None:
    from novel_forge.config import resolve_polish_skill

    skills_root = tmp_path / "skills"
    # Missing skill resolves gracefully
    miss = resolve_polish_skill(
        {"polish": {"skill": "no-such-skill", "genre_doc": "genres/novel.md"}},
        skills_root=skills_root,
    )
    assert miss["configured"] is True
    assert miss["found"] is False
    assert miss["skill_md"] is None

    # Installed skill with genre_doc resolves both paths
    sk_dir = skills_root / "master-humanizer-skill"
    (sk_dir / "genres").mkdir(parents=True)
    (sk_dir / "SKILL.md").write_text("---\nname: test\n---\nbody\n", encoding="utf-8")
    (sk_dir / "genres" / "novel.md").write_text("# novel\n", encoding="utf-8")
    hit = resolve_polish_skill(
        {"polish": {"skill": "master-humanizer-skill", "genre_doc": "genres/novel.md"}},
        skills_root=skills_root,
    )
    assert hit["found"] is True
    assert hit["skill_md"].endswith("SKILL.md")
    assert hit["genre_md"].endswith("genres/novel.md")

    # Disabled / empty skill ref
    empty = resolve_polish_skill({"polish": {"skill": ""}}, skills_root=skills_root)
    assert empty["configured"] is False
    assert empty["found"] is False
