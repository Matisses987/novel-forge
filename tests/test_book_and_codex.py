"""Tests for book initialization, discovery, counting, and Codex matching."""

from __future__ import annotations

from pathlib import Path

import pytest

from novel_forge.book import (
    chapter_slug,
    count_words,
    find_book_root,
    init_book,
    list_profiles,
)
from novel_forge.codex import load_codex, match_codex
from novel_forge.errors import BookExistsError, BookNotFoundError, ProfileNotFoundError


def test_init_speculative_drama_and_duplicate_guard(tmp_path: Path) -> None:
    target = tmp_path / "my-novel"
    res = init_book(target, title="星海回声", profile="speculative-drama")
    assert res["profile"] == "speculative-drama"
    assert res["git_initialized"] is True
    assert (target / "book.yaml").is_file()
    assert (target / "outline" / "volumes" / "vol-01.md").is_file()
    assert (target / "codex" / "timeline.md").is_file()
    assert (target / "DASHBOARD.md").is_file()
    assert ".novel/" in (target / ".gitignore").read_text(encoding="utf-8")

    # Upward root discovery
    assert find_book_root(target / "codex" / "characters") == target.resolve()

    # Duplicate init fails
    with pytest.raises(BookExistsError):
        init_book(target, title="重复", profile="speculative-drama")


def test_init_custom_profile_no_volumes(tmp_path: Path) -> None:
    target = tmp_path / "short-book"
    res = init_book(target, title="短篇集", profile="custom", init_git=False)
    assert res["use_volumes"] is False
    assert not (target / "outline" / "volumes").exists()
    assert not (target / ".git").exists()


def test_unknown_profile_and_missing_book(tmp_path: Path) -> None:
    names = {p["name"] for p in list_profiles()}
    assert {"speculative-drama", "custom"} <= names
    with pytest.raises(ProfileNotFoundError):
        init_book(tmp_path / "x", title="X", profile="nope")
    with pytest.raises(BookNotFoundError):
        find_book_root(tmp_path)


def test_chapter_slug_and_word_count() -> None:
    assert chapter_slug(1) == "ch001"
    assert chapter_slug("ch07") == "ch007"
    assert chapter_slug("12.md") == "ch012"

    body = "# 第一章 标题\n\n你好世界 hello world-2026！\n"
    # 4 CJK chars + 2 ASCII words ("hello", "world-2026")
    assert count_words(body) == 6
    assert count_words(body, include_headings=True) > 6


def test_codex_matching_priority_and_budget(sample_book: Path) -> None:
    entries = load_codex(sample_book)
    included, truncated = match_codex(
        entries,
        explicit_refs=["char-su-qing"],
        query_text="阿渊在控制台听见奇怪回声。",
        budget_chars=5000,
    )
    ids = [c["id"] for c in included]
    assert ids[0] == "world-star-gate"  # always_include
    assert ids[1] == "char-su-qing"     # explicit_ref
    assert ids[2] == "char-lin-yuan"    # alias hit
    assert truncated == []

    # Tight budget truncates lower-priority entries while reporting them
    inc_small, trunc_small = match_codex(
        entries,
        explicit_refs=["char-su-qing"],
        query_text="阿渊来到旧港档案室。",
        budget_chars=120,
    )
    assert len(inc_small) >= 1
    assert inc_small[0]["id"] == "world-star-gate"
    assert len(trunc_small) >= 1
