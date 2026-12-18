"""Finalization safety gate and minimal-scope Git snapshot commit."""

from __future__ import annotations

import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .book import (
    chapter_slug,
    check_git_identity,
    count_words,
    get_beat_path,
    get_draft_path,
    get_final_path,
    get_summary_path,
    get_workflow_mode,
    load_book_config,
    parse_chapter_num,
)
from .dashboard import write_dashboard
from .embedding import EmbeddingClient
from .errors import FinalizeError, IndexMismatchError
from .frontmatter import read_markdown, write_markdown
from .store import index_book


def _run_git(root: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
    )


def finalize_chapter(
    root: Path,
    chapter: int | str,
    *,
    confirm: bool = False,
    auto: bool = False,
    confirm_overwrite: bool = False,
    message: str | None = None,
    no_commit: bool = False,
    no_vector: bool = False,
    include_codex: bool = False,
    client: EmbeddingClient | None = None,
) -> dict[str, Any]:
    book_cfg = load_book_config(root)
    mode = get_workflow_mode(book_cfg)
    if auto and mode == "semi" and not confirm:
        raise FinalizeError(
            "当前书籍为 semi（半自动模式），每章须经作者审阅同意后传入 --confirm 定稿；"
            "如需全自动连续写作，请将 book.yaml 中 workflow.mode 改为 auto。"
        )
    if not confirm and not auto:
        raise FinalizeError(
            "安全闸门拦截：定稿必须传入 --auto（全自动模式）或 --confirm（半自动模式，经作者审阅同意后）。"
        )

    ch_num = parse_chapter_num(chapter)
    slug = chapter_slug(ch_num)
    draft_path = get_draft_path(root, ch_num)
    final_path = get_final_path(root, ch_num)
    rel_final = final_path.relative_to(root).as_posix()

    if not draft_path.is_file():
        raise FinalizeError(f"未找到草稿文件：{draft_path.relative_to(root).as_posix()}")

    draft_meta, draft_body = read_markdown(draft_path)
    if count_words(draft_body) == 0:
        raise FinalizeError(f"草稿 {draft_path.relative_to(root).as_posix()} 正文为空，拒绝定稿。")

    has_git = (root / ".git").exists()
    overwrote = False
    if final_path.exists():
        if not confirm_overwrite:
            raise FinalizeError(
                f"定稿文件 {rel_final} 已存在。如需覆盖，请传入 --confirm-overwrite（防止误覆盖既有章节；旧版本仍会保留在 Git 历史中）。"
            )
        if has_git:
            st = _run_git(root, ["status", "--porcelain", "--", rel_final])
            if st.returncode == 0 and st.stdout.strip():
                raise FinalizeError(
                    f"检测到 {rel_final} 存在未提交的本地修改（{st.stdout.strip()}）。"
                    "请先检查/提交你的手动改动后再执行定稿覆盖，避免丢失手改内容。"
                )
        overwrote = True

    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    final_meta = dict(draft_meta)
    final_meta.setdefault("chapter", ch_num)
    final_meta["status"] = "final"
    final_meta["finalized_at"] = now
    write_markdown(final_path, final_meta, draft_body)

    warnings: list[str] = []
    try:
        idx_res = index_book(root, rebuild=False, no_vector=no_vector, client=client)
    except IndexMismatchError as exc:
        warnings.append(str(exc))
        idx_res = index_book(root, rebuild=False, no_vector=True)
    warnings.extend(idx_res.get("warnings") or [])

    dashboard_path = write_dashboard(root)

    committed = False
    commit_sha: str | None = None
    ch_title = str(final_meta.get("title") or "").strip()
    commit_msg = message or (f"finalize({slug}): {ch_title}" if ch_title else f"finalize({slug})")
    staged: list[str] = []

    if not no_commit:
        if not has_git:
            warnings.append("当前书稿目录未初始化 Git，已跳过自动提交。")
        else:
            ok_id, missing = check_git_identity(root)
            if not ok_id:
                warnings.append(
                    "已定稿但跳过 Git 提交：缺少 "
                    + ", ".join(missing)
                    + '。请运行：git config user.name "你的名字" && git config user.email "you@example.com"'
                )
            else:
                to_stage = [rel_final, dashboard_path.relative_to(root).as_posix()]
                for extra in (get_summary_path(root, ch_num), get_beat_path(root, ch_num)):
                    if extra.is_file():
                        to_stage.append(extra.relative_to(root).as_posix())
                if include_codex and (root / "codex").is_dir():
                    to_stage.append("codex")
                if (root / "book.yaml").is_file() and _run_git(root, ["rev-parse", "--verify", "HEAD"]).returncode != 0:
                    # Include initial skeleton metadata on the very first commit
                    for init_item in (".gitignore", "book.yaml", "outline", "codex"):
                        if (root / init_item).exists() and init_item not in to_stage:
                            to_stage.append(init_item)

                add_proc = _run_git(root, ["add", "--", *to_stage])
                if add_proc.returncode != 0:
                    warnings.append(f"git add 失败：{add_proc.stderr.strip()}")
                else:
                    staged = to_stage
                    diff_proc = _run_git(root, ["diff", "--cached", "--quiet"])
                    if diff_proc.returncode == 0:
                        warnings.append("暂存区无实质改动，跳过重复 Git 提交。")
                    else:
                        c_proc = _run_git(root, ["commit", "-m", commit_msg])
                        if c_proc.returncode == 0:
                            committed = True
                            sha_proc = _run_git(root, ["rev-parse", "--short", "HEAD"])
                            commit_sha = sha_proc.stdout.strip() if sha_proc.returncode == 0 else None
                        else:
                            warnings.append(f"git commit 失败：{c_proc.stderr.strip() or c_proc.stdout.strip()}")

    return {
        "chapter": slug,
        "final_path": str(final_path),
        "overwrote": overwrote,
        "word_count": count_words(draft_body),
        "dashboard_path": str(dashboard_path),
        "index": idx_res,
        "committed": committed,
        "commit_sha": commit_sha,
        "commit_message": commit_msg if committed else None,
        "staged": staged,
        "warnings": warnings,
    }
