"""Codex loading and exact priority matching."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .frontmatter import read_markdown


@dataclass(frozen=True)
class CodexEntry:
    id: str
    type: str
    category: str
    name: str
    aliases: tuple[str, ...]
    triggers: tuple[str, ...]
    status: str
    pov: bool
    arc_stage: str
    always_include: bool
    updated_chapter: int
    path: Path
    rel_path: str
    body: str
    meta: dict[str, Any]
    char_len: int


def _to_str_tuple(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        s = value.strip()
        return (s,) if s else ()
    if isinstance(value, list):
        return tuple(str(v).strip() for v in value if str(v).strip())
    return ()


def load_codex(root: Path) -> list[CodexEntry]:
    codex_dir = root / "codex"
    if not codex_dir.is_dir():
        return []
    entries: list[CodexEntry] = []
    for path in sorted(codex_dir.rglob("*.md")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        parts = path.relative_to(codex_dir).parts
        category = parts[0] if len(parts) > 1 else "core"
        meta, body = read_markdown(path)
        entry_id = str(meta.get("id") or f"{category}-{path.stem}").strip()
        name = str(meta.get("name") or path.stem).strip()
        entry_type = str(meta.get("type") or category.rstrip("s") or "note").strip()
        updated = meta.get("updated_chapter", 0)
        try:
            updated_int = int(updated or 0)
        except (TypeError, ValueError):
            updated_int = 0
        entries.append(
            CodexEntry(
                id=entry_id,
                type=entry_type,
                category=category,
                name=name,
                aliases=_to_str_tuple(meta.get("aliases")),
                triggers=_to_str_tuple(meta.get("triggers")),
                status=str(meta.get("status") or "active").strip(),
                pov=bool(meta.get("pov", False)),
                arc_stage=str(meta.get("arc_stage") or "").strip(),
                always_include=bool(meta.get("always_include", False)),
                updated_chapter=updated_int,
                path=path,
                rel_path=rel,
                body=body.strip(),
                meta=meta,
                char_len=len(body.strip()) + len(name) + 32,
            )
        )
    return entries


def collect_known_terms(entries: list[CodexEntry]) -> set[str]:
    terms: set[str] = set()
    for entry in entries:
        for term in (entry.name, *entry.aliases, *entry.triggers):
            cleaned = term.strip()
            if cleaned:
                terms.add(cleaned)
    return terms


def match_codex(
    entries: list[CodexEntry],
    *,
    explicit_refs: list[str] | tuple[str, ...] = (),
    query_text: str = "",
    budget_chars: int = 6000,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Return prioritized matching Codex entries within budget plus truncated IDs."""
    ref_set = {str(r).strip().lower() for r in explicit_refs if str(r).strip()}
    lowered_query = query_text.lower()

    tier_always: list[tuple[CodexEntry, list[str]]] = []
    tier_explicit: list[tuple[CodexEntry, list[str]]] = []
    tier_matched: list[tuple[CodexEntry, list[str]]] = []

    for entry in entries:
        if entry.always_include:
            tier_always.append((entry, ["always_include"]))
            continue

        keys = {
            entry.id.lower(),
            entry.name.lower(),
            entry.path.stem.lower(),
            *(a.lower() for a in entry.aliases),
        }
        if keys & ref_set:
            tier_explicit.append((entry, ["explicit_ref"]))
            continue

        hits: list[str] = []
        for term in (entry.name, *entry.aliases, *entry.triggers):
            cleaned = term.strip()
            if len(cleaned) < 2:
                continue
            if cleaned.lower() in lowered_query:
                hits.append(cleaned)
        if hits:
            tier_matched.append((entry, hits))

    included: list[dict[str, Any]] = []
    truncated: list[str] = []
    seen: set[str] = set()
    used_chars = 0

    for tier in (tier_always, tier_explicit, tier_matched):
        for entry, reasons in tier:
            if entry.id in seen:
                continue
            seen.add(entry.id)
            if budget_chars > 0 and used_chars + entry.char_len > budget_chars and included:
                truncated.append(entry.id)
                continue
            used_chars += entry.char_len
            included.append(
                {
                    "id": entry.id,
                    "type": entry.type,
                    "name": entry.name,
                    "status": entry.status,
                    "arc_stage": entry.arc_stage,
                    "rel_path": entry.rel_path,
                    "reasons": reasons,
                    "char_len": entry.char_len,
                    "body": entry.body,
                }
            )

    return included, truncated
