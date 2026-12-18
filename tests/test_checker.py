"""Tests for the deterministic hard-check quality engine."""

from __future__ import annotations

from pathlib import Path

import yaml

from novel_forge.checker import check_chapter


def test_check_empty_draft_fails(sample_book: Path) -> None:
    (sample_book / "drafts" / "ch001.md").write_text("---\nchapter: 1\n---\n# 第一章\n", encoding="utf-8")
    res = check_chapter(sample_book, 1)
    assert res["summary"]["passed"] is False
    assert res["summary"]["errors"] == 1
    assert Path(res["report_path"]).is_file()


def test_check_rules_cliches_repeats_openers_and_names(sample_book: Path) -> None:
    cfg = yaml.safe_load((sample_book / "book.yaml").read_text(encoding="utf-8"))
    cfg["chapter_defaults"]["min_words"] = 50
    cfg["chapter_defaults"]["max_words"] = 5000
    cfg["checks"]["extra_cliches"] = ["量子宿命"]
    cfg["checks"]["allow_cliches"] = ["不禁"]
    cfg["checks"]["ignore_terms"] = ["老周"]
    cfg["checks"]["repeat_ngram_threshold"] = 4
    cfg["checks"]["consecutive_opener_limit"] = 3
    (sample_book / "book.yaml").write_text(
        yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )

    prose = """---
chapter: 1
title: 测试章
---

# 第一章 测试章

林渊走进走廊，他眼底闪过一丝疑虑，不禁停下脚步，想起量子宿命。
他看着仪表盘上的红灯。他看着窗外灰暗的尘埃。他看着手里的旧铅笔。
铁门发出吱呀声。铁门发出吱呀声。铁门发出吱呀声。铁门发出吱呀声。铁门发出吱呀声。
林渊说道，门锁坏了。林渊问道，谁在外面。
陈默说道，是我。陈默摇头，递来钥匙。
老周说道，别吵。老周点头，关掉了灯。
"""
    (sample_book / "drafts" / "ch001.md").write_text(prose, encoding="utf-8")
    res = check_chapter(sample_book, "ch001")
    assert res["summary"]["passed"] is True

    by_rule: dict[str, list[dict]] = {}
    for issue in res["issues"]:
        by_rule.setdefault(issue["rule"], []).append(issue)

    # Clichés: built-in & extra caught; allowed "不禁" skipped
    cliche_terms = {i["term"] for i in by_rule.get("cliche", [])}
    assert "眼底闪过一丝" in cliche_terms
    assert "量子宿命" in cliche_terms
    assert "不禁" not in cliche_terms

    # Consecutive opener caught
    assert any(i["term"] == "他看" and i["count"] == 3 for i in by_rule.get("consecutive_opener", []))

    # Repeated n-gram caught, ignoring Codex name 林渊
    rep_terms = {i["term"] for i in by_rule.get("repeated_ngram", [])}
    assert any("铁门" in t or "吱呀" in t for t in rep_terms)
    assert "林渊" not in rep_terms

    # Unregistered term: 陈默 flagged, 林渊 (Codex) & 老周 (ignore_terms) skipped
    unreg = {i["term"] for i in by_rule.get("unregistered_term", [])}
    assert "陈默" in unreg
    assert "林渊" not in unreg
    assert "老周" not in unreg
