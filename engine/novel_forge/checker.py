"""Deterministic hard-check quality engine for chapter drafts and finals."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any

from .book import (
    chapter_slug,
    count_words,
    get_draft_path,
    get_final_path,
    load_book_config,
    load_profile,
)
from .codex import collect_known_terms, load_codex
from .config import get_data_dir
from .errors import NovelForgeError, ProfileNotFoundError
from .frontmatter import read_markdown

_CJK_RUN_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")
_SENTENCE_SPLIT_RE = re.compile(r"[。！？!?…\n]+")
_MD_HEADING_RE = re.compile(r"^\s*#{1,6}\s+")
_SUBJECT_VERB_RE = re.compile(
    r"(?:^|[，。！？、；：“”\"‘’'\s（(])([\u4e00-\u9fff]{2,3})(?=说道|说到|问道|笑道|答道|低声|沉声|轻声|冷声|皱眉|叹了|摇头|点头|转身|望向|看向|盯着|走了|站起|坐下|伸手|开口|沉默|抬眼|抬起)"
)

_STOPWORDS_ZH = {
    "我们", "你们", "他们", "她们", "它们", "自己", "什么", "怎么", "为什么",
    "没有", "不是", "可以", "已经", "还是", "但是", "因为", "所以", "如果",
    "虽然", "然而", "不过", "只是", "那个", "这个", "那些", "这些", "那里",
    "这里", "时候", "地方", "东西", "事情", "问题", "知道", "觉得", "看到",
    "看见", "听到", "听见", "以为", "可能", "应该", "需要", "必须", "一定",
    "一样", "一直", "一切", "一点", "一些", "一个", "一种", "一声", "一下",
    "似乎", "仿佛", "好像", "突然", "忽然", "慢慢", "渐渐", "轻轻", "缓缓",
    "其实", "甚至", "而且", "或者", "以及", "关于", "对于", "于是", "接着",
    "然后", "随后", "现在", "刚才", "以前", "之后", "之前", "里面", "外面",
    "面前", "身后", "身边", "头顶", "脚下", "眼前", "心中", "心里", "脸上",
    "眼神", "目光", "声音", "双手", "手中", "手里", "身体", "呼吸", "空气",
    "时间", "世界", "人类", "大家", "所有", "没人", "有人", "任何人", "对方",
    "此刻", "此时", "片刻", "瞬间", "终于", "仍然", "依旧", "再次", "重新",
    "开始", "继续", "停止", "出现", "消失", "离开", "回来", "过去", "未来",
    "不能", "不会", "不想", "不敢", "不知", "不知道", "看不清", "听不见",
    "没有说话", "点点头", "摇摇头", "回过头", "转过身", "闭上眼", "睁开眼",
    "说道", "问道", "笑道", "低声", "沉声", "轻轻地", "慢慢地", "渐渐地",
    "的话", "的人", "的事", "似的", "一样地", "的样子", "这么", "那么",
    "这样", "那样", "怎样", "如何", "多少", "几个", "一种", "有些", "有点",
    "只有", "只要", "就算", "哪怕", "除非", "既然", "无论", "不管", "尽管",
    "另外", "此外", "其实", "果然", "确实", "真正", "完全", "几乎", "大概",
    "或许", "也许", "恐怕", "难道", "简直", "竟然", "居然", "居然会", "原来",
}

_NON_NAME_PREFIXES = ("这", "那", "他", "她", "它", "我", "你", "一", "两", "三", "每", "某", "不", "没", "有", "在", "被", "把", "从", "向", "对", "跟", "和", "与", "并", "却", "只", "才", "就", "都", "也", "又", "再", "还", "很", "更", "最", "太", "真", "正", "刚", "忽", "突")
_NON_NAME_SUFFIXES = ("着", "了", "过", "的", "地", "得", "们", "吗", "呢", "吧", "啊", "来", "去", "上", "下", "里", "外", "中", "前", "后")


def _read_wordlist(path: Path) -> list[str]:
    if not path.is_file():
        return []
    words: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            words.append(line)
    return words


def load_cliches(root: Path, book_cfg: dict[str, Any]) -> list[str]:
    chk = book_cfg.get("checks") or {}
    terms: list[str] = []
    if chk.get("enable_default_cliches", True):
        terms.extend(_read_wordlist(get_data_dir() / "cliches_zh.txt"))
    profile_name = str(book_cfg.get("profile") or "").strip()
    if profile_name:
        try:
            _, profile_dir = load_profile(profile_name)
            terms.extend(_read_wordlist(profile_dir / "cliches.txt"))
        except ProfileNotFoundError:
            pass
    terms.extend(str(t).strip() for t in (chk.get("extra_cliches") or []) if str(t).strip())
    allow = {str(t).strip() for t in (chk.get("allow_cliches") or []) if str(t).strip()}

    seen: set[str] = set()
    result: list[str] = []
    for t in terms:
        if t in allow or t in seen:
            continue
        seen.add(t)
        result.append(t)
    return result


def _strip_headings(body: str) -> str:
    return "\n".join(line for line in body.splitlines() if not _MD_HEADING_RE.match(line))


def _check_word_count(body: str, book_cfg: dict[str, Any]) -> tuple[int, list[dict[str, Any]]]:
    wc = count_words(body)
    defaults = book_cfg.get("chapter_defaults") or {}
    min_w = int(defaults.get("min_words") or 0)
    max_w = int(defaults.get("max_words") or 0)
    issues: list[dict[str, Any]] = []
    if wc == 0:
        issues.append(
            {
                "rule": "word_count",
                "severity": "error",
                "message": "正文为空（0 字）。",
                "count": 0,
            }
        )
    elif min_w and wc < min_w:
        issues.append(
            {
                "rule": "word_count",
                "severity": "warn",
                "message": f"正文字数 {wc} 低于设定下限 {min_w}。",
                "count": wc,
                "min": min_w,
            }
        )
    elif max_w and wc > max_w:
        issues.append(
            {
                "rule": "word_count",
                "severity": "warn",
                "message": f"正文字数 {wc} 超过设定上限 {max_w}。",
                "count": wc,
                "max": max_w,
            }
        )
    return wc, issues


def _check_repeated_ngrams(
    body: str,
    book_cfg: dict[str, Any],
    known_terms: set[str],
    ignore_terms: set[str],
) -> list[dict[str, Any]]:
    chk = book_cfg.get("checks") or {}
    min_n = max(2, int(chk.get("repeat_ngram_min_len") or 2))
    max_n = max(min_n, int(chk.get("repeat_ngram_max_len") or 6))
    threshold = max(2, int(chk.get("repeat_ngram_threshold") or 8))

    prose = _strip_headings(body)
    counts: Counter[str] = Counter()
    for run in _CJK_RUN_RE.findall(prose):
        rlen = len(run)
        for n in range(min_n, min(max_n, rlen) + 1):
            for i in range(rlen - n + 1):
                gram = run[i : i + n]
                counts[gram] += 1

    excluded = _STOPWORDS_ZH | known_terms | ignore_terms
    candidates = [
        (gram, cnt)
        for gram, cnt in counts.items()
        if cnt >= threshold
        and gram not in excluded
        and not (len(set(gram)) == 1 and len(gram) >= 3)
        and not gram.startswith(("的", "了", "地", "得"))
        and not gram.endswith(("的", "了", "地", "得"))
        and not any(gram in k and len(k) <= len(gram) + 2 for k in known_terms)
    ]
    # Prefer longer n-grams when a shorter substring has identical frequency
    candidates.sort(key=lambda x: (-len(x[0]), -x[1], x[0]))
    kept: list[tuple[str, int]] = []
    for gram, cnt in candidates:
        if any(gram in longer and lcnt == cnt for longer, lcnt in kept):
            continue
        kept.append((gram, cnt))

    kept.sort(key=lambda x: (-x[1], -len(x[0]), x[0]))
    return [
        {
            "rule": "repeated_ngram",
            "severity": "warn",
            "term": gram,
            "count": cnt,
            "message": f"短语「{gram}」在本章出现 {cnt} 次（阈值 {threshold}）。",
        }
        for gram, cnt in kept[:15]
    ]


def _check_consecutive_openers(body: str, book_cfg: dict[str, Any]) -> list[dict[str, Any]]:
    chk = book_cfg.get("checks") or {}
    limit = max(2, int(chk.get("consecutive_opener_limit") or 3))
    prose = _strip_headings(body)
    sentences = []
    for raw in _SENTENCE_SPLIT_RE.split(prose):
        cleaned = re.sub(r'^[\s“”"‘’\'（(【\[—\-]+', "", raw).strip()
        if len(cleaned) >= 2:
            sentences.append(cleaned)

    issues: list[dict[str, Any]] = []
    streak = 1
    prev_prefix = ""
    start_idx = 0
    for idx, sent in enumerate(sentences):
        prefix = sent[:2]
        if idx > 0 and prefix == prev_prefix:
            streak += 1
        else:
            if streak >= limit and prev_prefix:
                issues.append(
                    {
                        "rule": "consecutive_opener",
                        "severity": "warn",
                        "term": prev_prefix,
                        "count": streak,
                        "message": f"连续 {streak} 句以「{prev_prefix}」开头（例：{sentences[start_idx][:20]}…）。",
                    }
                )
            streak = 1
            prev_prefix = prefix
            start_idx = idx
    if streak >= limit and prev_prefix:
        issues.append(
            {
                "rule": "consecutive_opener",
                "severity": "warn",
                "term": prev_prefix,
                "count": streak,
                "message": f"连续 {streak} 句以「{prev_prefix}」开头（例：{sentences[start_idx][:20]}…）。",
            }
        )
    return issues


def _check_cliches(body: str, cliches: list[str]) -> list[dict[str, Any]]:
    if not cliches:
        return []
    hits: dict[str, list[dict[str, Any]]] = {}
    lines = body.splitlines()
    for line_no, line in enumerate(lines, start=1):
        if _MD_HEADING_RE.match(line):
            continue
        for term in cliches:
            start = 0
            while True:
                pos = line.find(term, start)
                if pos == -1:
                    break
                snippet = line[max(0, pos - 10) : min(len(line), pos + len(term) + 12)].strip()
                hits.setdefault(term, []).append({"line": line_no, "snippet": snippet})
                start = pos + len(term)

    issues: list[dict[str, Any]] = []
    for term, locs in sorted(hits.items(), key=lambda x: (-len(x[1]), x[0])):
        first = locs[0]
        issues.append(
            {
                "rule": "cliche",
                "severity": "warn",
                "term": term,
                "count": len(locs),
                "lines": [loc["line"] for loc in locs[:10]],
                "snippet": first["snippet"],
                "message": f"套话「{term}」出现 {len(locs)} 次（首次 L{first['line']}：…{first['snippet']}…）。",
            }
        )
    return issues


def _check_unregistered_terms(
    body: str,
    known_terms: set[str],
    ignore_terms: set[str],
) -> list[dict[str, Any]]:
    prose = _strip_headings(body)
    counts: Counter[str] = Counter()
    for match in _SUBJECT_VERB_RE.finditer(prose):
        cand = match.group(1)
        if cand in _STOPWORDS_ZH or cand in known_terms or cand in ignore_terms:
            continue
        if cand.startswith(_NON_NAME_PREFIXES) or cand.endswith(_NON_NAME_SUFFIXES):
            continue
        if any(cand in k or k in cand for k in known_terms if len(k) >= 2):
            continue
        counts[cand] += 1

    issues: list[dict[str, Any]] = []
    for term, cnt in counts.most_common(12):
        if cnt < 2:
            continue
        issues.append(
            {
                "rule": "unregistered_term",
                "severity": "info",
                "confidence": "low",
                "term": term,
                "count": cnt,
                "message": f"疑似未登记人名/称谓「{term}」（作为动作主语出现 {cnt} 次，建议补录 Codex 或加入 ignore_terms）。",
            }
        )
    return issues


def _render_report(slug: str, source_rel: str, summary: dict[str, Any], issues: list[dict[str, Any]]) -> str:
    lines = [
        f"# 硬校验报告：{slug}",
        "",
        f"- **文件**：`{source_rel}`",
        f"- **字数**：{summary['word_count']}",
        f"- **结论**：{'通过（无 error）' if summary['passed'] else '未通过（存在 error）'}",
        f"- **统计**：error {summary['errors']} / warn {summary['warnings']} / info {summary['infos']}",
        "",
    ]
    for sev, heading in (("error", "## Error（阻断项）"), ("warn", "## Warn（建议修订）"), ("info", "## Info（低置信度提示）")):
        group = [i for i in issues if i["severity"] == sev]
        lines.append(heading)
        if not group:
            lines.append("- 无")
        else:
            for item in group:
                lines.append(f"- `[{item['rule']}]` {item['message']}")
        lines.append("")
    return "\n".join(lines)


def check_chapter(root: Path, chapter: int | str, *, source: str = "draft") -> dict[str, Any]:
    if source not in ("draft", "final"):
        raise NovelForgeError(f"无效的 source 参数：{source}（仅支持 draft 或 final）")
    slug = chapter_slug(chapter)
    target = get_draft_path(root, slug) if source == "draft" else get_final_path(root, slug)
    if not target.is_file():
        raise NovelForgeError(f"未找到待校验文件：{target.relative_to(root).as_posix()}")

    book_cfg = load_book_config(root)
    _, body = read_markdown(target)
    known_terms = collect_known_terms(load_codex(root))
    ignore_terms = {
        str(t).strip()
        for t in ((book_cfg.get("checks") or {}).get("ignore_terms") or [])
        if str(t).strip()
    }
    cliches = load_cliches(root, book_cfg)

    wc, wc_issues = _check_word_count(body, book_cfg)
    issues: list[dict[str, Any]] = []
    issues.extend(wc_issues)
    issues.extend(_check_repeated_ngrams(body, book_cfg, known_terms, ignore_terms))
    issues.extend(_check_consecutive_openers(body, book_cfg))
    issues.extend(_check_cliches(body, cliches))
    issues.extend(_check_unregistered_terms(body, known_terms, ignore_terms))

    summary = {
        "word_count": wc,
        "errors": sum(1 for i in issues if i["severity"] == "error"),
        "warnings": sum(1 for i in issues if i["severity"] == "warn"),
        "infos": sum(1 for i in issues if i["severity"] == "info"),
    }
    summary["passed"] = summary["errors"] == 0

    report_name = f"{slug}.md" if source == "draft" else f"{slug}-final.md"
    report_path = root / ".novel" / "checks" / report_name
    report_path.parent.mkdir(parents=True, exist_ok=True)
    rel_source = target.relative_to(root).as_posix()
    report_path.write_text(_render_report(slug, rel_source, summary, issues), encoding="utf-8")

    return {
        "chapter": slug,
        "source": rel_source,
        "summary": summary,
        "issues": issues,
        "report_path": str(report_path),
    }
