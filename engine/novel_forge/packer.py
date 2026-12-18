"""Four-layer context packer for drafting and Gemini web chat collaboration."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .book import (
    chapter_slug,
    get_beat_path,
    get_draft_path,
    get_final_path,
    get_summary_path,
    get_volume_path,
    load_book_config,
    load_profile,
    parse_chapter_num,
)
from .checker import load_cliches
from .codex import load_codex, match_codex
from .embedding import EmbeddingClient
from .errors import NovelForgeError, ProfileNotFoundError
from .frontmatter import read_markdown
from .store import query_book

_TASK_INSTRUCTIONS = {
    "draft": "请严格按照上方已确认的「本章节拍清单」起草完整章节初稿。保持 POV 信息边界、多线时间线锚点与 Codex 硬设定一致，避免直接总结情绪或堆砌套话。",
    "polish": "请在不改变核心剧情、因果顺序和硬设定的前提下，润色当前草稿的语言节奏、感官细节与对话自然度，并减少 AI 套话与重复句式。",
    "brainstorm": "请基于上方骨架与设定，为本章提供 2–3 种不同角度的冲突推进或节拍微调方案，重点兼顾人物弧光与主题呼应，暂不直接输出完整正文。",
}


def pack_chapter(
    root: Path,
    chapter: int | str,
    *,
    task: str = "draft",
    out_path: str | Path | None = None,
    no_vector: bool = False,
    require_approved: bool = False,
    client: EmbeddingClient | None = None,
) -> dict[str, Any]:
    if task not in _TASK_INSTRUCTIONS:
        raise NovelForgeError(f"无效的 task：{task}（仅支持 draft / polish / brainstorm）")

    ch_num = parse_chapter_num(chapter)
    slug = chapter_slug(ch_num)
    book_cfg = load_book_config(root)
    ret_cfg = book_cfg.get("retrieval") or {}
    defaults = book_cfg.get("chapter_defaults") or {}
    warnings: list[str] = []

    profile_cfg: dict[str, Any] = {}
    try:
        profile_cfg, _ = load_profile(str(book_cfg.get("profile") or "speculative-drama"))
    except ProfileNotFoundError:
        warnings.append(f"未找到模板 '{book_cfg.get('profile')}'，已跳过模板写作指引。")

    beat_path = get_beat_path(root, ch_num)
    beat_exists = beat_path.is_file()
    beat_meta: dict[str, Any] = {}
    beat_body = ""
    if beat_exists:
        beat_meta, beat_body = read_markdown(beat_path)
    beat_status = str(beat_meta.get("status") or ("draft" if beat_exists else "missing")).strip()
    beat_approved = beat_exists and beat_status.lower() in ("approved", "auto")

    if require_approved and not beat_approved:
        raise NovelForgeError(
            f"章节 {slug} 的节拍尚未就绪（当前状态：{beat_status}）。请先运行 novel-beat 并将 status 改为 auto 或 approved。"
        )
    if not beat_exists:
        warnings.append(f"未找到 {beat_path.relative_to(root).as_posix()}。")

    injected_paths: set[str] = set()
    sections: list[str] = []

    # Layer 1: Skeleton
    premise_path = root / "outline" / "premise.md"
    if premise_path.is_file():
        _, premise_body = read_markdown(premise_path)
        sections.append("## 一、故事总纲（outline/premise.md）\n\n" + premise_body.strip())
        injected_paths.add("outline/premise.md")

    vol_num = beat_meta.get("volume")
    if book_cfg.get("use_volumes", True) and vol_num:
        vol_path = get_volume_path(root, int(vol_num))
        if vol_path.is_file():
            _, vol_body = read_markdown(vol_path)
            rel_vol = vol_path.relative_to(root).as_posix()
            sections.append(f"## 二、当前卷纲（{rel_vol}）\n\n" + vol_body.strip())
            injected_paths.add(rel_vol)

    if ch_num > 1:
        # Recent pacing curve (up to last 3 finalized/beated chapters) for autonomous rhythm control
        pacing_lines: list[str] = []
        for prev_i in range(max(1, ch_num - 3), ch_num):
            p_slug = chapter_slug(prev_i)
            p_meta: dict[str, Any] = {}
            for cand in (get_summary_path(root, prev_i), get_beat_path(root, prev_i), get_final_path(root, prev_i)):
                if cand.is_file():
                    cm, _ = read_markdown(cand)
                    for k in ("title", "pacing", "povs", "timelines"):
                        if cm.get(k) and not p_meta.get(k):
                            p_meta[k] = cm[k]
            if p_meta:
                p_title = p_meta.get("title") or "未命名"
                p_pace = p_meta.get("pacing") or "未标注"
                p_pov = ", ".join(str(x) for x in (p_meta.get("povs") or [])) or "-"
                pacing_lines.append(f"- `{p_slug}`《{p_title}》：节奏=`{p_pace}`｜POV=`{p_pov}`")
        if pacing_lines:
            sections.append("## 近期章节节奏参考\n\n" + "\n".join(pacing_lines))

        prev_slug = chapter_slug(ch_num - 1)
        prev_sum = get_summary_path(root, ch_num - 1)
        if prev_sum.is_file():
            _, sum_body = read_markdown(prev_sum)
            rel_sum = prev_sum.relative_to(root).as_posix()
            sections.append(f"## 三、上一章摘要（{rel_sum}）\n\n" + sum_body.strip())
            injected_paths.add(rel_sum)
        tail_chars = int(ret_cfg.get("prev_chapter_tail_chars") or 800)
        prev_final = get_final_path(root, ch_num - 1)
        if tail_chars > 0 and prev_final.is_file():
            _, prev_body = read_markdown(prev_final)
            tail = prev_body.strip()[-tail_chars:]
            if tail:
                sections.append(
                    f"## 上一章定稿末尾片段（{prev_slug}，最后 {len(tail)} 字）\n\n" + tail
                )

    # Layer 2: Exact Codex matches
    explicit_refs: list[str] = []
    for key in ("cast", "codex_refs", "povs"):
        val = beat_meta.get(key)
        if isinstance(val, list):
            explicit_refs.extend(str(v) for v in val)
    query_text = f"{beat_meta.get('title', '')}\n{beat_body}".strip()
    if not query_text:
        query_text = f"{book_cfg.get('title', '')} {slug}"

    entries = load_codex(root)
    codex_budget = int(ret_cfg.get("codex_budget_chars") or 6000)
    codex_included, codex_truncated = match_codex(
        entries,
        explicit_refs=explicit_refs,
        query_text=query_text,
        budget_chars=codex_budget,
    )
    if codex_truncated:
        warnings.append("部分命中 Codex 因超出预算被截断：" + ", ".join(codex_truncated))

    if codex_included:
        codex_blocks = []
        for item in codex_included:
            injected_paths.add(item["rel_path"])
            reason_str = ", ".join(item["reasons"])
            arc = f"｜弧光：{item['arc_stage']}" if item.get("arc_stage") else ""
            codex_blocks.append(
                f"### {item['name']} (`{item['id']}`｜{item['type']}｜状态：{item['status']}{arc})\n"
                f"_命中原因：{reason_str}｜来源：`{item['rel_path']}`_\n\n"
                f"{item['body']}"
            )
        sections.append("## 四、命中 Codex 设定\n\n" + "\n\n---\n\n".join(codex_blocks))

    # Layer 3: Hybrid RAG retrieval (excluding already-injected files and current chapter)
    injected_paths.add(f"chapters/{slug}.md")
    injected_paths.add(f"summaries/{slug}.md")
    rag_top_k = int(ret_cfg.get("rag_top_k") or 6)
    rag_budget = int(ret_cfg.get("rag_budget_chars") or 4000)
    rag_resp = query_book(
        root,
        query_text,
        top_k=rag_top_k,
        no_vector=no_vector,
        exclude_paths=injected_paths,
        include_codex_matches=False,
        client=client,
    )
    warnings.extend(rag_resp.get("warnings") or [])

    rag_blocks: list[str] = []
    rag_used = 0
    for item in rag_resp.get("results") or []:
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        if rag_budget > 0 and rag_used + len(text) > rag_budget and rag_blocks:
            break
        rag_used += len(text)
        heading = f" > {item['heading']}" if item.get("heading") else ""
        rag_blocks.append(
            f"### `{item['file_path']}`{heading} (score={item['score']})\n\n{text}"
        )
    if rag_blocks:
        sections.append(
            f"## 五、相关前文与设定检索（mode: {rag_resp['retrieval_mode']}）\n\n"
            + "\n\n---\n\n".join(rag_blocks)
        )

    # Layer 4: Beat + optional draft (for polish) + guidance
    if beat_exists:
        meta_line = (
            f"标题：{beat_meta.get('title', '待定')}｜"
            f"状态：{beat_status}｜"
            f"目标字数：{beat_meta.get('target_words', defaults.get('min_words', 2500))}｜"
            f"POV：{', '.join(str(x) for x in (beat_meta.get('povs') or [])) or '待定'}｜"
            f"时间线：{', '.join(str(x) for x in (beat_meta.get('timelines') or [])) or '主线'}"
        )
        sections.append(
            f"## 六、本章节拍清单（beats/{slug}.md）\n\n> {meta_line}\n\n" + beat_body.strip()
        )

    if task == "polish":
        draft_path = get_draft_path(root, ch_num)
        if draft_path.is_file():
            _, draft_body = read_markdown(draft_path)
            sections.append(f"## 待润色草稿（drafts/{slug}.md）\n\n" + draft_body.strip())
        else:
            warnings.append(f"task=polish 但未找到 drafts/{slug}.md。")

    guidance = list(profile_cfg.get("draft_guidance") or [])
    pacing_guidance = list(profile_cfg.get("pacing_guidance") or [])
    cliche_sample = load_cliches(root, book_cfg)[:20]
    constraint_lines = [
        f"- **任务**：{_TASK_INSTRUCTIONS[task]}",
        f"- **字数参考**：{defaults.get('min_words', 2500)}–{defaults.get('max_words', 5000)} 字",
    ]
    for g in guidance:
        constraint_lines.append(f"- **体裁指引**：{g}")
    for pg in pacing_guidance:
        constraint_lines.append(f"- **节奏控制**：{pg}")
    if cliche_sample:
        constraint_lines.append(
            "- **避免高频套话（节选）**：" + "、".join(cliche_sample)
        )
    sections.append("## 七、写作任务与硬约束\n\n" + "\n".join(constraint_lines))

    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    header = "\n".join(
        [
            f"# 上下文协作包：{book_cfg.get('title', '未命名')} · {slug} ({task})",
            "",
            f"- **生成时间**：{now}",
            f"- **体裁模板**：`{book_cfg.get('profile')}`",
            f"- **检索模式**：`{rag_resp['retrieval_mode']}`",
            f"- **节拍状态**：`{beat_status}`",
            f"- **安全说明**：本文件不含任何 API Key，可直接粘贴或上传至 Gemini 网页聊天。",
            "",
        ]
    )
    content = header + "\n\n---\n\n".join(sections) + "\n"

    target = Path(out_path).expanduser().resolve() if out_path else (root / ".novel" / "packs" / f"{slug}-pack.md")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")

    return {
        "pack_path": str(target),
        "chapter": slug,
        "task": task,
        "beat_exists": beat_exists,
        "beat_status": beat_status,
        "beat_approved": beat_approved,
        "retrieval_mode": rag_resp["retrieval_mode"],
        "codex_included": [c["id"] for c in codex_included],
        "codex_truncated": codex_truncated,
        "rag_count": len(rag_blocks),
        "total_chars": len(content),
        "warnings": warnings,
    }
