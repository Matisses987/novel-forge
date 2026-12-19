"""Book workspace discovery, initialization, and chapter helpers."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

import yaml

from .config import DEFAULT_BOOK_CONFIG, deep_merge, get_profiles_dir
from .errors import BookExistsError, BookNotFoundError, NovelForgeError, ProfileNotFoundError
from .frontmatter import read_markdown

BOOK_FILENAME = "book.yaml"
_CHAPTER_NUM_RE = re.compile(r"^(?:ch)?0*(\d+)(?:\.md)?$", re.IGNORECASE)
_CHAPTER_FILE_RE = re.compile(r"^ch(\d+)\.md$", re.IGNORECASE)
_VOLUME_FILE_RE = re.compile(r"^vol-?(\d+)\.md$", re.IGNORECASE)
_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*")
_MD_HEADING_RE = re.compile(r"^\s*#{1,6}\s+.*$", re.MULTILINE)
_MD_SYNTAX_RE = re.compile(r"[`*_~>\[\]()]+")

BOOK_GITIGNORE = """# Novel Forge generated indexes, packs, and check reports
.novel/

# Local secrets / overrides (never commit)
.env
.env.*
*.local.yaml

# OS / editor noise
.DS_Store
Thumbs.db
*.swp
*~
"""


def find_book_root(start: str | Path | None = None) -> Path:
    current = Path(start).expanduser().resolve() if start else Path.cwd().resolve()
    if current.is_file():
        current = current.parent
    for candidate in (current, *current.parents):
        if (candidate / BOOK_FILENAME).is_file():
            return candidate
    raise BookNotFoundError(
        f"未在 {current} 及其父目录中找到 {BOOK_FILENAME}。请传入 --book <路径> 或先运行 novel-forge init。"
    )


def parse_chapter_num(value: int | str) -> int:
    if isinstance(value, int):
        if value < 1:
            raise NovelForgeError(f"无效的章节号：{value}（必须 >= 1）")
        return value
    raw = str(value).strip()
    match = _CHAPTER_NUM_RE.match(raw)
    if not match:
        raise NovelForgeError(f"无法解析章节号：{value}（示例：1、001 或 ch001）")
    num = int(match.group(1))
    if num < 1:
        raise NovelForgeError(f"无效的章节号：{value}（必须 >= 1）")
    return num


def chapter_slug(value: int | str) -> str:
    return f"ch{parse_chapter_num(value):03d}"


def get_beat_path(root: Path, chapter: int | str) -> Path:
    return root / "beats" / f"{chapter_slug(chapter)}.md"


def get_draft_path(root: Path, chapter: int | str) -> Path:
    return root / "drafts" / f"{chapter_slug(chapter)}.md"


def get_final_path(root: Path, chapter: int | str) -> Path:
    return root / "chapters" / f"{chapter_slug(chapter)}.md"


def get_summary_path(root: Path, chapter: int | str) -> Path:
    return root / "summaries" / f"{chapter_slug(chapter)}.md"


def get_volume_path(root: Path, volume: int) -> Path:
    return root / "outline" / "volumes" / f"vol-{int(volume):02d}.md"


def read_raw_book_config(root: Path) -> dict[str, Any]:
    path = root / BOOK_FILENAME
    if not path.is_file():
        raise BookNotFoundError(f"未找到 {path}")
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        return {}
    return loaded


def load_book_config(root: Path) -> dict[str, Any]:
    return deep_merge(DEFAULT_BOOK_CONFIG, read_raw_book_config(root))


def get_workflow_mode(book_cfg: dict[str, Any]) -> str:
    wf = book_cfg.get("workflow") or {}
    mode = str(wf.get("mode") or "auto").strip().lower()
    if mode in ("semi", "semi-auto", "semiauto"):
        return "semi"
    return "auto"


def get_next_chapter_num(root: Path) -> int:
    finals = list_chapters(root, "chapters")
    return (finals[-1]["chapter"] + 1) if finals else 1


def list_profiles() -> list[dict[str, Any]]:
    profiles_dir = get_profiles_dir()
    if not profiles_dir.is_dir():
        return []
    items: list[dict[str, Any]] = []
    for entry in sorted(profiles_dir.iterdir()):
        manifest = entry / "profile.yaml"
        if entry.is_dir() and manifest.is_file():
            data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
            items.append(
                {
                    "name": str(data.get("name") or entry.name),
                    "display_name": str(data.get("display_name") or entry.name),
                    "description": str(data.get("description") or ""),
                    "path": str(entry),
                }
            )
    return items


def load_profile(profile_name: str) -> tuple[dict[str, Any], Path]:
    profile_dir = get_profiles_dir() / profile_name
    manifest = profile_dir / "profile.yaml"
    if not manifest.is_file():
        available = ", ".join(p["name"] for p in list_profiles()) or "(none)"
        raise ProfileNotFoundError(f"未找到体裁模板 '{profile_name}'。可用模板：{available}")
    data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
    return data, profile_dir


def count_words(body: str, *, include_headings: bool = False) -> int:
    text = body if include_headings else _MD_HEADING_RE.sub("", body)
    text = _MD_SYNTAX_RE.sub(" ", text)
    cjk_count = len(_CJK_RE.findall(text))
    without_cjk = _CJK_RE.sub(" ", text)
    ascii_words = len(_WORD_RE.findall(without_cjk))
    return cjk_count + ascii_words


def list_chapters(root: Path, subdir: str = "chapters") -> list[dict[str, Any]]:
    folder = root / subdir
    if not folder.is_dir():
        return []
    rows: list[dict[str, Any]] = []
    for path in folder.iterdir():
        if not path.is_file():
            continue
        match = _CHAPTER_FILE_RE.match(path.name)
        if not match:
            continue
        num = int(match.group(1))
        meta, body = read_markdown(path)
        title = str(meta.get("title") or "").strip()
        if not title:
            for line in body.splitlines():
                stripped = line.strip()
                if stripped.startswith("#"):
                    title = stripped.lstrip("#").strip()
                    break
        rows.append(
            {
                "chapter": num,
                "slug": f"ch{num:03d}",
                "path": path,
                "rel_path": path.relative_to(root).as_posix(),
                "meta": meta,
                "body": body,
                "title": title,
                "volume": meta.get("volume"),
                "status": str(meta.get("status") or ""),
                "word_count": count_words(body),
            }
        )
    rows.sort(key=lambda r: r["chapter"])
    return rows


def list_volumes(root: Path) -> list[dict[str, Any]]:
    folder = root / "outline" / "volumes"
    if not folder.is_dir():
        return []
    rows: list[dict[str, Any]] = []
    for path in folder.iterdir():
        if not path.is_file():
            continue
        match = _VOLUME_FILE_RE.match(path.name)
        if not match:
            continue
        num = int(match.group(1))
        meta, _ = read_markdown(path)
        rows.append(
            {
                "volume": num,
                "path": path,
                "title": str(meta.get("title") or f"第 {num} 卷"),
            }
        )
    rows.sort(key=lambda r: r["volume"])
    return rows


def check_git_identity(root: Path) -> tuple[bool, list[str]]:
    missing: list[str] = []
    for key in ("user.name", "user.email"):
        proc = subprocess.run(
            ["git", "config", "--get", key],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            missing.append(key)
    return len(missing) == 0, missing


def _render_template(template_path: Path, **kwargs: Any) -> str:
    content = template_path.read_text(encoding="utf-8")
    return content.format(**kwargs)


def init_book(
    target_dir: str | Path,
    *,
    title: str,
    profile: str = "speculative-drama",
    mode: str = "auto",
    init_git: bool = True,
) -> dict[str, Any]:
    norm_mode = str(mode or "auto").strip().lower()
    if norm_mode not in ("auto", "semi"):
        raise NovelForgeError(f"无效的工作模式：{mode}（仅支持 auto 或 semi）")
    root = Path(target_dir).expanduser().resolve()
    if (root / BOOK_FILENAME).exists():
        raise BookExistsError(f"目标目录已存在 {BOOK_FILENAME}：{root}")

    profile_cfg, profile_dir = load_profile(profile)
    templates_dir = profile_dir / "templates"
    use_volumes = bool(profile_cfg.get("use_volumes", True))
    categories = list(profile_cfg.get("codex_categories") or ["characters", "notes"])

    root.mkdir(parents=True, exist_ok=True)
    for rel in [
        "outline",
        "codex",
        "beats",
        "drafts",
        "chapters",
        "summaries",
        "exports",
        ".novel/packs",
        ".novel/checks",
        ".novel/reviews",
        ".novel/polishes",
    ]:
        (root / rel).mkdir(parents=True, exist_ok=True)
    if use_volumes:
        (root / "outline" / "volumes").mkdir(parents=True, exist_ok=True)
    for cat in categories:
        (root / "codex" / str(cat)).mkdir(parents=True, exist_ok=True)

    book_cfg = deep_merge(
        DEFAULT_BOOK_CONFIG,
        {
            "title": title,
            "profile": profile,
            "use_volumes": use_volumes,
            "workflow": {"mode": norm_mode},
            "chapter_defaults": profile_cfg.get("chapter_defaults") or {},
        },
    )
    book_yaml_header = (
        "# Novel Forge 书籍配置（仅存放非敏感信息，严禁写入 API Key）\n"
        "# Embedding 凭据请通过环境变量 NOVEL_EMBED_API_KEY / NOVEL_EMBED_BASE_URL\n"
        "# 或 ~/.config/novel-forge/config.env 提供。\n\n"
    )
    (root / BOOK_FILENAME).write_text(
        book_yaml_header
        + yaml.safe_dump(book_cfg, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    (root / ".gitignore").write_text(BOOK_GITIGNORE, encoding="utf-8")

    premise_tpl = templates_dir / "premise.md"
    if premise_tpl.is_file():
        (root / "outline" / "premise.md").write_text(
            _render_template(premise_tpl, title=title),
            encoding="utf-8",
        )
    if use_volumes:
        vol_tpl = templates_dir / "volume.md"
        if vol_tpl.is_file():
            (root / "outline" / "volumes" / "vol-01.md").write_text(
                _render_template(vol_tpl, volume=1, title="第一卷（待定）"),
                encoding="utf-8",
            )
    timeline_tpl = templates_dir / "timeline.md"
    if timeline_tpl.is_file():
        (root / "codex" / "timeline.md").write_text(
            _render_template(timeline_tpl, title=title),
            encoding="utf-8",
        )

    from .dashboard import write_dashboard

    dashboard_path = write_dashboard(root)

    warnings: list[str] = []
    git_initialized = False
    if init_git:
        if (root / ".git").exists():
            git_initialized = True
        else:
            proc = subprocess.run(
                ["git", "init"],
                cwd=str(root),
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode == 0:
                git_initialized = True
            else:
                warnings.append(f"git init 失败：{proc.stderr.strip() or proc.stdout.strip()}")

        if git_initialized:
            ok_id, missing = check_git_identity(root)
            if not ok_id:
                warnings.append(
                    "尚未配置 Git 提交身份（"
                    + ", ".join(missing)
                    + '）。定稿提交前请运行：git config --global user.name "你的名字" && git config --global user.email "you@example.com"'
                )

    return {
        "book_root": str(root),
        "title": title,
        "profile": profile,
        "mode": norm_mode,
        "use_volumes": use_volumes,
        "codex_categories": categories,
        "dashboard_path": str(dashboard_path),
        "git_initialized": git_initialized,
        "warnings": warnings,
    }
