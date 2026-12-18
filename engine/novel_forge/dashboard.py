"""Generate DASHBOARD.md for quick Sidecar Studio overview."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .book import get_workflow_mode, list_chapters, load_book_config
from .codex import load_codex
from .store import get_index_status


def render_dashboard(root: Path) -> str:
    cfg = load_book_config(root)
    title = str(cfg.get("title") or root.name)
    profile = str(cfg.get("profile") or "speculative-drama")
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    finals = {r["chapter"]: r for r in list_chapters(root, "chapters")}
    drafts = {r["chapter"]: r for r in list_chapters(root, "drafts")}
    beats = {r["chapter"]: r for r in list_chapters(root, "beats")}
    summaries = {r["chapter"]: r for r in list_chapters(root, "summaries")}
    all_nums = sorted(set(finals) | set(drafts) | set(beats) | set(summaries))

    total_final_words = sum(r["word_count"] for r in finals.values())
    total_draft_words = sum(r["word_count"] for r in drafts.values())
    mode = get_workflow_mode(cfg)
    approved_beats = sum(
        1 for r in beats.values() if str(r.get("status") or "").lower() in ("approved", "auto")
    )
    idx_status = get_index_status(root)
    idx_meta = idx_status.get("meta") or {}
    emb_label = (
        f"{idx_meta.get('embedding_provider')}/{idx_meta.get('embedding_model')} "
        f"(dim={idx_meta.get('embedding_dim')})"
        if idx_meta.get("embedding_model")
        else "仅 FTS5（尚无向量）"
    )

    lines = [
        f"# {title} — 创作看板",
        "",
        f"> 自动生成于 `{now}`（运行 `novel-forge dashboard` 刷新）。",
        "",
        "## 总览",
        "",
        "| 指标 | 数值 |",
        "| :--- | :--- |",
        f"| 体裁模板 | `{profile}` |",
        f"| 协作模式 | `{mode}` |",
        f"| 已定稿章节 | {len(finals)} 章（共 {total_final_words:,} 字） |",
        f"| 草稿区章节 | {len(drafts)} 章（共 {total_draft_words:,} 字） |",
        f"| 节拍清单 | {len(beats)} 份（已就绪 {approved_beats} 份） |",
        f"| 章节摘要 | {len(summaries)} 份 |",
        f"| 索引状态 | {idx_status['total_chunks']} chunks / {idx_status['total_vectors']} 向量 / 待更新文件 {idx_status['stale_files']} |",
        f"| 向量模型 | {emb_label} |",
        "",
        "## 章节进度",
        "",
    ]

    if not all_nums:
        lines.append("_尚无章节记录。可先使用 `/novel-beat` 规划第一章。_")
    else:
        lines.extend(
            [
                "| 章节 | 卷 | 标题 | 节拍 | 草稿字数 | 定稿字数 | 摘要 | POV / 时间线 |",
                "| :--- | :--- | :--- | :--- | ---: | ---: | :--- | :--- |",
            ]
        )
        for num in all_nums:
            f_row = finals.get(num)
            d_row = drafts.get(num)
            b_row = beats.get(num)
            s_row = summaries.get(num)
            ref = f_row or d_row or b_row or s_row
            assert ref is not None
            vol = ref.get("volume") or "-"
            ch_title = (
                (f_row or {}).get("title")
                or (d_row or {}).get("title")
                or (b_row or {}).get("title")
                or "待定"
            )
            beat_state = (b_row or {}).get("status") or ("-" if not b_row else "draft")
            d_words = str(d_row["word_count"]) if d_row else "-"
            f_words = str(f_row["word_count"]) if f_row else "-"
            has_sum = "有" if s_row else "-"
            meta = ref.get("meta") or {}
            povs = ", ".join(str(x) for x in (meta.get("povs") or [])) or "-"
            tls = ", ".join(str(x) for x in (meta.get("timelines") or [])) or "-"
            lines.append(
                f"| `ch{num:03d}` | {vol} | {ch_title} | `{beat_state}` | {d_words} | {f_words} | {has_sum} | {povs} / {tls} |"
            )

    entries = load_codex(root)
    cat_counts = Counter(e.category for e in entries)
    lines.extend(["", "## Codex 概览", ""])
    if not entries:
        lines.append("_尚无 Codex 词条。_")
    else:
        summary_str = " · ".join(f"`{cat}`: {cnt}" for cat, cnt in sorted(cat_counts.items()))
        lines.append(summary_str)
        chars = [e for e in entries if e.type == "character" or e.category == "characters"]
        if chars:
            lines.extend(
                [
                    "",
                    "### 人物弧光追踪",
                    "",
                    "| 人物 | ID | 状态 | POV | 当前弧光阶段 | 最近更新 |",
                    "| :--- | :--- | :--- | :--- | :--- | :--- |",
                ]
            )
            for c in chars:
                lines.append(
                    f"| {c.name} | `{c.id}` | `{c.status}` | {'是' if c.pov else '否'} | {c.arc_stage or '-'} | ch{c.updated_chapter:03d} |"
                )

    lines.append("")
    return "\n".join(lines)


def write_dashboard(root: Path) -> Path:
    path = root / "DASHBOARD.md"
    path.write_text(render_dashboard(root), encoding="utf-8")
    return path
