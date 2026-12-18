"""YAML frontmatter parsing and serialization for Markdown files."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

_FRONTMATTER_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL)


def parse_markdown(text: str) -> tuple[dict[str, Any], str]:
    cleaned = text.lstrip("\ufeff")
    match = _FRONTMATTER_RE.match(cleaned)
    if not match:
        return {}, cleaned
    raw_yaml = match.group(1)
    body = cleaned[match.end() :]
    try:
        loaded = yaml.safe_load(raw_yaml)
    except yaml.YAMLError:
        return {}, cleaned
    if not isinstance(loaded, dict):
        loaded = {}
    return loaded, body


def dump_markdown(meta: dict[str, Any], body: str) -> str:
    if not meta:
        return body
    rendered = yaml.safe_dump(
        meta,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    ).strip()
    body_clean = body.lstrip("\n")
    if body_clean and not body_clean.endswith("\n"):
        body_clean += "\n"
    return f"---\n{rendered}\n---\n\n{body_clean}" if body_clean else f"---\n{rendered}\n---\n"


def read_markdown(path: Path) -> tuple[dict[str, Any], str]:
    return parse_markdown(path.read_text(encoding="utf-8"))


def write_markdown(path: Path, meta: dict[str, Any], body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_markdown(meta, body), encoding="utf-8")
