"""Export finalized chapters to merged Markdown or plain TXT."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .book import list_chapters, list_volumes, load_book_config
from .errors import ExportError

_SAFE_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_BOLD_ITALIC_RE = re.compile(r"(\*\*|__|\*|_)(.+?)\1")
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")


def _safe_filename(name: str) -> str:
    cleaned = _SAFE_FILENAME_RE.sub("_", name).strip(" .")
    return cleaned or "novel"


def _strip_markdown(text: str) -> str:
    out_lines: list[str] = []
    for line in text.splitlines():
        s = line.rstrip()
        if re.match(r"^\s*#{1,6}\s+", s):
            s = re.sub(r"^\s*#{1,6}\s+", "", s).strip()
        elif re.match(r"^\s*>\s?", s):
            s = re.sub(r"^\s*>\s?", "", s)
        elif re.match(r"^\s*[-*_]{3,}\s*$", s):
            s = "—" * 12
        s = _LINK_RE.sub(r"\1", s)
        s = _INLINE_CODE_RE.sub(r"\1", s)
        s = _BOLD_ITALIC_RE.sub(r"\2", s)
        out_lines.append(s)
    return "\n".join(out_lines).strip()


def export_book(
    root: Path,
    *,
    fmt: str = "md",
    volume: int | None = None,
    out_path: str | Path | None = None,
) -> dict[str, Any]:
    fmt = fmt.lower().strip()
    if fmt not in ("md", "txt"):
        raise ExportError(f"不支持的导出格式：{fmt}（仅支持 md 或 txt）")

    cfg = load_book_config(root)
    title = str(cfg.get("title") or root.name)
    chapters = list_chapters(root, "chapters")
    if volume is not None:
        chapters = [c for c in chapters if c.get("volume") is not None and int(c["volume"]) == int(volume)]
    if not chapters:
        raise ExportError("未找到符合条件的已定稿章节（chapters/ 为空；导出默认跳过草稿）。")

    vol_titles = {v["volume"]: v["title"] for v in list_volumes(root)}
    use_volumes = bool(cfg.get("use_volumes", True))

    parts: list[str] = []
    if fmt == "md":
        parts.append(f"# {title}")
    else:
        parts.append(title)
        parts.append("=" * max(8, len(title) * 2))

    current_vol: int | None = None
    total_words = 0
    for ch in chapters:
        total_words += ch["word_count"]
        ch_vol = int(ch["volume"]) if ch.get("volume") is not None else None
        if use_volumes and ch_vol is not None and ch_vol != current_vol:
            current_vol = ch_vol
            v_title = vol_titles.get(ch_vol) or f"第 {ch_vol} 卷"
            if fmt == "md":
                parts.append(f"## 第 {ch_vol} 卷：{v_title}" if f"第 {ch_vol} 卷" not in v_title else f"## {v_title}")
            else:
                parts.append(f"\n【{v_title}】")

        body = str(ch["body"] or "").strip()
        first_line = body.splitlines()[0].strip() if body else ""
        has_heading = first_line.startswith("#")
        ch_label = f"第 {ch['chapter']} 章" + (f" {ch['title']}" if ch.get("title") and ch["title"] != first_line.lstrip("#").strip() else "")

        if fmt == "md":
            if has_heading:
                parts.append(body)
            else:
                parts.append(f"### {ch_label}\n\n{body}")
        else:
            plain = _strip_markdown(body)
            if has_heading:
                parts.append(plain)
            else:
                parts.append(f"{ch_label}\n\n{plain}")

    content = "\n\n\n".join(parts) + "\n"
    suffix = f"-vol{int(volume):02d}" if volume is not None else ""
    default_name = f"{_safe_filename(title)}{suffix}.{fmt}"
    target = Path(out_path).expanduser().resolve() if out_path else (root / "exports" / default_name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")

    return {
        "export_path": str(target),
        "format": fmt,
        "volume": volume,
        "chapter_count": len(chapters),
        "total_words": total_words,
    }
