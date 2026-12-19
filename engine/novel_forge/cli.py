"""Command-line interface for Novel Forge."""

from __future__ import annotations

import argparse
import importlib.util
import json
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Sequence

from . import __version__
from .book import (
    check_git_identity,
    find_book_root,
    get_next_chapter_num,
    get_workflow_mode,
    init_book,
    list_chapters,
    list_profiles,
    load_book_config,
    read_raw_book_config,
)
from .checker import check_chapter
from .codex import load_codex
from .config import (
    DEFAULT_BOOK_CONFIG,
    USER_CONFIG_ENV,
    get_plugin_dir,
    has_inline_api_key,
    resolve_embedding_config,
    resolve_polish_skill,
)
from .dashboard import write_dashboard
from .embedding import EmbeddingClient
from .errors import BookNotFoundError, EmbeddingError, NovelForgeError
from .exporter import export_book
from .finalize import finalize_chapter
from .packer import pack_chapter
from .store import get_index_status, index_book, query_book


def _emit(payload: dict[str, Any], as_json: bool, text_lines: list[str] | None = None) -> None:
    if as_json:
        print(json.dumps({"ok": True, **payload}, ensure_ascii=False, indent=2))
        return
    if text_lines is not None:
        print("\n".join(text_lines))
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))


def _cmd_init(args: argparse.Namespace) -> tuple[dict[str, Any], list[str]]:
    res = init_book(
        args.directory,
        title=args.title,
        profile=args.profile,
        mode=args.mode,
        init_git=not args.no_git,
    )
    lines = [
        f"已初始化书籍：{res['title']}",
        f"- 目录：{res['book_root']}",
        f"- 模板：{res['profile']}｜模式：{res['mode']}",
        f"- 看板：{res['dashboard_path']}",
        f"- Git：{'已初始化' if res['git_initialized'] else '未初始化'}",
    ]
    for w in res["warnings"]:
        lines.append(f"[WARN] {w}")
    return res, lines


def _cmd_status(args: argparse.Namespace, book_arg: str | None) -> tuple[dict[str, Any], list[str]]:
    root = find_book_root(book_arg)
    raw_cfg = read_raw_book_config(root)
    cfg = load_book_config(root)
    finals = list_chapters(root, "chapters")
    drafts = list_chapters(root, "drafts")
    beats = list_chapters(root, "beats")
    idx = get_index_status(root)
    emb = resolve_embedding_config(cfg).to_safe_dict()
    warnings: list[str] = []
    if has_inline_api_key(raw_cfg):
        warnings.append("警告：book.yaml 中检测到 embedding.api_key，请立即移除并改用环境变量！")

    git_dirty: list[str] = []
    if (root / ".git").exists():
        proc = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            git_dirty = [ln for ln in proc.stdout.splitlines() if ln.strip()]

    wf = dict(cfg.get("workflow") or {})
    wf["mode"] = get_workflow_mode(cfg)
    rev = dict(cfg.get("review") or {})
    pol = dict(cfg.get("polish") or {})
    pol_resolved = resolve_polish_skill(cfg, book_root=root)
    next_ch = get_next_chapter_num(root)
    res = {
        "book_root": str(root),
        "title": cfg.get("title"),
        "profile": cfg.get("profile"),
        "workflow": wf,
        "review": rev,
        "polish": {**pol, "skill_resolved": pol_resolved},
        "next_chapter": next_ch,
        "final_chapters": len(finals),
        "final_words": sum(c["word_count"] for c in finals),
        "draft_chapters": len(drafts),
        "beats": len(beats),
        "codex_entries": len(load_codex(root)),
        "index": idx,
        "embedding": emb,
        "git_dirty_count": len(git_dirty),
        "git_dirty": git_dirty[:20],
        "warnings": warnings,
    }
    pol_label = (
        f"on:{pol_resolved['skill']}({'ok' if pol_resolved['found'] else 'missing'})"
        if pol.get("enabled", True)
        else "off"
    )
    lines = [
        f"书籍：{res['title']} ({res['profile']}｜mode={wf['mode']}｜review={'on:' + str(rev.get('mode', 'single')) if rev.get('enabled', True) else 'off'}｜polish={pol_label})",
        f"- 目录：{root}",
        f"- 定稿：{res['final_chapters']} 章（{res['final_words']:,} 字，下一章 ch{next_ch:03d}）｜草稿：{res['draft_chapters']} 章｜节拍：{res['beats']} 份｜Codex：{res['codex_entries']} 条",
        f"- 索引：{idx['total_chunks']} chunks / {idx['total_vectors']} 向量 / 待更新 {idx['stale_files']} 个文件",
        f"- Embedding：{emb['provider']} / {emb['model'] or '(未设)'} / key={emb['api_key_status']}",
        f"- Git 未提交改动：{res['git_dirty_count']} 项",
    ]
    for w in warnings:
        lines.append(f"[WARN] {w}")
    return res, lines


def _cmd_index(args: argparse.Namespace, book_arg: str | None, rebuild: bool) -> tuple[dict[str, Any], list[str]]:
    root = find_book_root(book_arg)
    res = index_book(root, rebuild=rebuild, no_vector=args.no_vector)
    lines = [
        f"索引{'重建' if rebuild else '更新'}完成：{res['db_path']}",
        f"- 文件：更新 {res['indexed_files']} / 跳过 {res['skipped_files']} / 删除 {res['deleted_files']}",
        f"- 总计：{res['total_chunks']} chunks / {res['total_vectors']} 向量（本次新增向量 {res['embedded_chunks']}，状态：{res['vector_status']}）",
    ]
    for w in res["warnings"]:
        lines.append(f"[WARN] {w}")
    return res, lines


def _cmd_query(args: argparse.Namespace, book_arg: str | None) -> tuple[dict[str, Any], list[str]]:
    root = find_book_root(book_arg)
    res = query_book(root, args.query, top_k=args.top_k, no_vector=args.no_vector)
    lines = [f"检索模式：{res['retrieval_mode']}｜命中片段：{len(res['results'])}｜命中 Codex：{len(res['codex_matches'])}"]
    for c in res["codex_matches"]:
        lines.append(f"  [Codex] {c['name']} ({c['id']}) — {', '.join(c['reasons'])} [{c['rel_path']}]")
    for idx, r in enumerate(res["results"], start=1):
        heading = f" > {r['heading']}" if r["heading"] else ""
        preview = r["text"].replace("\n", " ")[:120]
        lines.append(f"  {idx}. [{r['file_path']}{heading}] (score={r['score']}) {preview}")
    for w in res["warnings"]:
        lines.append(f"[WARN] {w}")
    return res, lines


def _cmd_check(args: argparse.Namespace, book_arg: str | None) -> tuple[dict[str, Any], list[str]]:
    root = find_book_root(book_arg)
    res = check_chapter(root, args.chapter, source=args.source)
    s = res["summary"]
    lines = [
        f"硬校验：{res['chapter']} ({res['source']})",
        f"- 字数：{s['word_count']}｜{'通过' if s['passed'] else '未通过'}（error {s['errors']} / warn {s['warnings']} / info {s['infos']}）",
        f"- 报告：{res['report_path']}",
    ]
    for item in res["issues"][:20]:
        lines.append(f"  [{item['severity'].upper()}][{item['rule']}] {item['message']}")
    return res, lines


def _cmd_pack(args: argparse.Namespace, book_arg: str | None) -> tuple[dict[str, Any], list[str]]:
    root = find_book_root(book_arg)
    res = pack_chapter(
        root,
        args.chapter,
        task=args.task,
        out_path=args.out,
        no_vector=args.no_vector,
        require_approved=args.require_approved,
    )
    lines = [
        f"上下文包已生成：{res['pack_path']}",
        f"- 章节：{res['chapter']}｜任务：{res['task']}｜节拍：{res['beat_status']}｜检索模式：{res['retrieval_mode']}",
        f"- Codex：{len(res['codex_included'])} 条｜RAG：{res['rag_count']} 段｜总计：{res['total_chars']:,} 字符",
    ]
    for w in res["warnings"]:
        lines.append(f"[WARN] {w}")
    return res, lines


def _cmd_dashboard(book_arg: str | None) -> tuple[dict[str, Any], list[str]]:
    root = find_book_root(book_arg)
    path = write_dashboard(root)
    return {"dashboard_path": str(path)}, [f"已刷新看板：{path}"]


def _cmd_finalize(args: argparse.Namespace, book_arg: str | None) -> tuple[dict[str, Any], list[str]]:
    root = find_book_root(book_arg)
    res = finalize_chapter(
        root,
        args.chapter,
        confirm=args.confirm,
        auto=args.auto,
        confirm_overwrite=args.confirm_overwrite,
        message=args.message,
        no_commit=args.no_commit,
        no_vector=args.no_vector,
        include_codex=args.include_codex,
    )
    lines = [
        f"定稿完成：{res['final_path']}（{res['word_count']:,} 字{'，覆盖旧版' if res['overwrote'] else ''}）",
        f"- 看板：{res['dashboard_path']}",
        f"- Git：{'已提交 ' + str(res['commit_sha'] or '') + ' — ' + str(res['commit_message'] or '') if res['committed'] else '未提交'}",
    ]
    for w in res["warnings"]:
        lines.append(f"[WARN] {w}")
    return res, lines


def _cmd_export(args: argparse.Namespace, book_arg: str | None) -> tuple[dict[str, Any], list[str]]:
    root = find_book_root(book_arg)
    res = export_book(root, fmt=args.format, volume=args.volume, out_path=args.out)
    lines = [
        f"导出完成：{res['export_path']}",
        f"- 格式：{res['format']}｜章节：{res['chapter_count']} 章｜总字数：{res['total_words']:,}",
    ]
    return res, lines


def _cmd_doctor(args: argparse.Namespace, book_arg: str | None) -> tuple[dict[str, Any], list[str]]:
    fts5_ok = False
    try:
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE VIRTUAL TABLE _t USING fts5(x)")
        conn.close()
        fts5_ok = True
    except sqlite3.Error:
        fts5_ok = False

    git_proc = subprocess.run(["git", "--version"], capture_output=True, text=True, check=False)
    git_version = git_proc.stdout.strip() if git_proc.returncode == 0 else None
    git_id_ok, git_id_missing = check_git_identity(Path.cwd())

    book_info: dict[str, Any] | None = None
    book_root: Path | None = None
    book_cfg: dict[str, Any] = {}
    warnings: list[str] = []
    try:
        root = find_book_root(book_arg)
        book_root = root
        raw_cfg = read_raw_book_config(root)
        book_cfg = load_book_config(root)
        if has_inline_api_key(raw_cfg):
            warnings.append("book.yaml 中检测到 embedding.api_key，请立即移除并改用环境变量！")
        book_info = {
            "root": str(root),
            "title": book_cfg.get("title"),
            "profile": book_cfg.get("profile"),
            "index": get_index_status(root),
        }
    except BookNotFoundError:
        if book_arg:
            warnings.append(f"指定路径未找到 book.yaml：{book_arg}")

    pol_resolved = resolve_polish_skill(book_cfg or DEFAULT_BOOK_CONFIG, book_root=book_root)
    emb_cfg = resolve_embedding_config(book_cfg)
    ping_res: dict[str, Any] | None = None
    if args.ping:
        t0 = time.monotonic()
        try:
            vecs = EmbeddingClient(emb_cfg).embed_texts(["novel-forge ping"])
            dt_ms = round((time.monotonic() - t0) * 1000, 1)
            ping_res = {"ok": True, "dim": len(vecs[0]) if vecs else 0, "latency_ms": dt_ms}
        except EmbeddingError as exc:
            ping_res = {"ok": False, "error": str(exc)}

    res = {
        "version": __version__,
        "python": sys.version.split()[0],
        "python_executable": sys.executable,
        "packages": {
            "PyYAML": importlib.util.find_spec("yaml") is not None,
            "numpy": importlib.util.find_spec("numpy") is not None,
        },
        "sqlite3": sqlite3.sqlite_version,
        "fts5": fts5_ok,
        "git": git_version,
        "git_identity_ok": git_id_ok,
        "git_identity_missing": git_id_missing,
        "plugin_dir": str(get_plugin_dir()),
        "profiles": [p["name"] for p in list_profiles()],
        "user_config_env_exists": USER_CONFIG_ENV.is_file(),
        "polish_skill": pol_resolved,
        "embedding": emb_cfg.to_safe_dict(),
        "embedding_ping": ping_res,
        "book": book_info,
        "warnings": warnings,
    }
    emb_safe = res["embedding"]
    lines = [
        f"Novel Forge Doctor v{__version__}",
        f"- Python：{res['python']} ({res['python_executable']})",
        f"- 依赖：PyYAML={res['packages']['PyYAML']} / numpy={res['packages']['numpy']}",
        f"- SQLite：{res['sqlite3']} / FTS5={res['fts5']}",
        f"- Git：{res['git'] or '未安装'} / 身份配置={'OK' if git_id_ok else '缺少 ' + ', '.join(git_id_missing)}",
        f"- 插件目录：{res['plugin_dir']}",
        f"- 可用模板：{', '.join(res['profiles']) or '(无)'}",
        f"- 润色 Skill：{pol_resolved['skill'] or '(未设)'} / {'OK' + (' + genre_doc' if pol_resolved['genre_md'] else '') if pol_resolved['found'] else '未安装（将自动跳过）'}",
        f"- Embedding：{emb_safe['provider']} / model={emb_safe['model'] or '(未设)'} / base_url={emb_safe['base_url']} / key={emb_safe['api_key_status']}",
    ]
    if ping_res is not None:
        if ping_res["ok"]:
            lines.append(f"- Embedding 连通性：OK (dim={ping_res['dim']}, {ping_res['latency_ms']}ms)")
        else:
            lines.append(f"- Embedding 连通性：FAILED ({ping_res['error']})")
    if book_info:
        lines.append(f"- 当前书籍：{book_info['title']} ({book_info['root']})")
    for w in warnings:
        lines.append(f"[WARN] {w}")
    return res, lines


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--book", default=argparse.SUPPRESS, help="书籍根目录路径（默认向上查找 book.yaml）")
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="以 JSON 格式输出")

    parser = argparse.ArgumentParser(
        prog="novel-forge",
        description="Novel Forge — Antigravity 本地优先 AI 小说写作引擎",
        parents=[common],
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", parents=[common], help="初始化一本新书")
    p_init.add_argument("directory", help="新书目录路径")
    p_init.add_argument("--title", required=True, help="书名")
    p_init.add_argument("--profile", default="speculative-drama", help="体裁模板名")
    p_init.add_argument("--mode", choices=("auto", "semi"), default="auto", help="工作模式：auto（全自动完成全书）或 semi（每章审阅后继续）")
    p_init.add_argument("--no-git", action="store_true", help="跳过 git init")

    sub.add_parser("status", parents=[common], help="查看书籍与索引状态")

    p_idx = sub.add_parser("index", parents=[common], help="增量更新 FTS5 与向量索引")
    p_idx.add_argument("--no-vector", action="store_true", help="仅更新 FTS5，跳过 Embedding")

    p_reidx = sub.add_parser("reindex", parents=[common], help="清空并全量重建索引")
    p_reidx.add_argument("--no-vector", action="store_true", help="仅重建 FTS5")

    p_q = sub.add_parser("query", parents=[common], help="跨书混合检索")
    p_q.add_argument("query", help="查询关键词或自然语言问题")
    p_q.add_argument("--top-k", type=int, default=6, help="返回片段数")
    p_q.add_argument("--no-vector", action="store_true", help="仅使用 Codex + FTS5")

    p_chk = sub.add_parser("check", parents=[common], help="对章节执行程序化硬校验")
    p_chk.add_argument("chapter", help="章节号（如 1 或 ch001）")
    p_chk.add_argument("--source", choices=("draft", "final"), default="draft", help="校验草稿或定稿")

    p_pack = sub.add_parser("pack", parents=[common], help="生成四层上下文协作包")
    p_pack.add_argument("chapter", help="章节号")
    p_pack.add_argument("--task", choices=("draft", "polish", "brainstorm"), default="draft")
    p_pack.add_argument("--out", default=None, help="自定义输出文件路径")
    p_pack.add_argument("--no-vector", action="store_true", help="仅使用 Codex + FTS5")
    p_pack.add_argument("--require-approved", action="store_true", help="要求节拍已 approved")

    sub.add_parser("dashboard", parents=[common], help="刷新 DASHBOARD.md")

    p_fin = sub.add_parser("finalize", parents=[common], help="定稿写入 chapters/ 并提交 Git")
    p_fin.add_argument("chapter", help="章节号")
    p_fin.add_argument("--confirm", action="store_true", help="作者已审阅同意本章定稿（semi 模式必填）")
    p_fin.add_argument("--auto", action="store_true", help="全自动模式定稿（仅 workflow.mode=auto 允许）")
    p_fin.add_argument("--confirm-overwrite", action="store_true", help="确认覆盖已存在的定稿")
    p_fin.add_argument("--message", default=None, help="自定义 Git 提交信息")
    p_fin.add_argument("--no-commit", action="store_true", help="跳过 Git 提交")
    p_fin.add_argument("--no-vector", action="store_true", help="索引更新跳过 Embedding")
    p_fin.add_argument("--include-codex", action="store_true", help="将 codex/ 变更一并纳入本次提交")

    p_exp = sub.add_parser("export", parents=[common], help="导出已定稿整书")
    p_exp.add_argument("--format", choices=("md", "txt"), default="md")
    p_exp.add_argument("--volume", type=int, default=None, help="仅导出指定卷")
    p_exp.add_argument("--out", default=None, help="自定义输出文件路径")

    p_doc = sub.add_parser("doctor", parents=[common], help="环境与配置体检")
    p_doc.add_argument("--ping", action="store_true", help="发起一次真实 Embedding 连通性测试")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    as_json = bool(getattr(args, "json", False))
    book_arg = getattr(args, "book", None)

    try:
        cmd = args.command
        if cmd == "init":
            payload, lines = _cmd_init(args)
        elif cmd == "status":
            payload, lines = _cmd_status(args, book_arg)
        elif cmd == "index":
            payload, lines = _cmd_index(args, book_arg, rebuild=False)
        elif cmd == "reindex":
            payload, lines = _cmd_index(args, book_arg, rebuild=True)
        elif cmd == "query":
            payload, lines = _cmd_query(args, book_arg)
        elif cmd == "check":
            payload, lines = _cmd_check(args, book_arg)
        elif cmd == "pack":
            payload, lines = _cmd_pack(args, book_arg)
        elif cmd == "dashboard":
            payload, lines = _cmd_dashboard(book_arg)
        elif cmd == "finalize":
            payload, lines = _cmd_finalize(args, book_arg)
        elif cmd == "export":
            payload, lines = _cmd_export(args, book_arg)
        elif cmd == "doctor":
            payload, lines = _cmd_doctor(args, book_arg)
        else:
            raise NovelForgeError(f"未知命令：{cmd}")
        _emit(payload, as_json, lines)
        return 0
    except NovelForgeError as exc:
        if as_json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
