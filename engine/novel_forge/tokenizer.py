"""CJK bigram tokenizer for SQLite FTS5 and heading-aware text chunker."""

from __future__ import annotations

import re
from typing import Any

_TOKEN_SEG_RE = re.compile(
    r"([\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+|[A-Za-z0-9_]+)"
)
_HEADING_RE = re.compile(r"^\s*(#{1,6})\s+(.+?)\s*$")


def tokenize_for_fts(text: str) -> str:
    """Expand CJK runs into overlapping 2-grams (keeping 1-char runs) for FTS5."""
    tokens: list[str] = []
    for match in _TOKEN_SEG_RE.finditer(text):
        seg = match.group(1)
        if seg[0].isascii():
            tokens.append(seg.lower())
        elif len(seg) == 1:
            tokens.append(seg)
        else:
            for i in range(len(seg) - 1):
                tokens.append(seg[i : i + 2])
    return " ".join(tokens)


def build_fts_query(query: str, *, max_terms: int = 32) -> str:
    """Build an FTS5 MATCH expression safe against punctuation and syntax chars."""
    raw_tokens = tokenize_for_fts(query).split()
    if not raw_tokens:
        return ""
    deduped: list[str] = []
    seen: set[str] = set()
    for tok in raw_tokens:
        if tok not in seen:
            seen.add(tok)
            deduped.append(tok)
            if len(deduped) >= max_terms:
                break
    return " OR ".join(f'"{tok}"' for tok in deduped)


def _split_long_paragraph(paragraph: str, chunk_size: int, overlap: int) -> list[str]:
    if len(paragraph) <= chunk_size:
        return [paragraph]
    step = max(1, chunk_size - min(overlap, chunk_size // 2))
    pieces: list[str] = []
    start = 0
    while start < len(paragraph):
        end = min(len(paragraph), start + chunk_size)
        pieces.append(paragraph[start:end].strip())
        if end >= len(paragraph):
            break
        start += step
    return [p for p in pieces if p]


def chunk_text(
    text: str,
    *,
    chunk_size: int = 500,
    overlap: int = 100,
) -> list[dict[str, Any]]:
    """Split Markdown text into overlapping chunks preserving section headings."""
    chunk_size = max(100, int(chunk_size))
    overlap = max(0, min(int(overlap), chunk_size // 2))

    sections: list[tuple[str, list[str]]] = []
    current_heading = ""
    current_lines: list[str] = []

    def flush_section() -> None:
        raw = "\n".join(current_lines).strip()
        if raw:
            paragraphs = [p.strip() for p in re.split(r"\r?\n\s*\r?\n", raw) if p.strip()]
            sections.append((current_heading, paragraphs))

    for line in text.splitlines():
        hm = _HEADING_RE.match(line)
        if hm:
            flush_section()
            current_heading = hm.group(2).strip()
            current_lines = []
        else:
            current_lines.append(line)
    flush_section()

    chunks: list[dict[str, Any]] = []
    for heading, paragraphs in sections:
        buffer = ""
        for para in paragraphs:
            for piece in _split_long_paragraph(para, chunk_size, overlap):
                if not buffer:
                    buffer = piece
                elif len(buffer) + 2 + len(piece) <= chunk_size:
                    buffer = f"{buffer}\n\n{piece}"
                else:
                    chunks.append(
                        {
                            "heading": heading,
                            "text": buffer,
                            "char_len": len(buffer),
                        }
                    )
                    tail = buffer[-overlap:] if overlap > 0 else ""
                    if tail and len(tail) + 1 + len(piece) <= chunk_size:
                        buffer = f"{tail}\n{piece}"
                    else:
                        buffer = piece
        if buffer:
            chunks.append(
                {
                    "heading": heading,
                    "text": buffer,
                    "char_len": len(buffer),
                }
            )

    if not chunks and text.strip():
        stripped = text.strip()
        chunks.append({"heading": current_heading, "text": stripped, "char_len": len(stripped)})
    return chunks
