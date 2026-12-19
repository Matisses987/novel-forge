"""Configuration and secret-isolated embedding credential loading."""

from __future__ import annotations

import copy
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

USER_CONFIG_ENV = Path.home() / ".config" / "novel-forge" / "config.env"
DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"

DEFAULT_BOOK_CONFIG: dict[str, Any] = {
    "schema_version": 1,
    "title": "未命名作品",
    "language": "zh-CN",
    "profile": "speculative-drama",
    "use_volumes": True,
    "workflow": {
        "mode": "auto",  # auto（全自动完成全书）| semi（半自动：每完成一章停下审阅）
        "max_self_revisions": 2,
        "auto_update_codex": True,
        "auto_export_on_complete": True,
    },
    "review": {
        "enabled": True,
        "mode": "single",  # single（1 个独立审稿子代理）| panel（3 个并行：设定/编辑/读者）
        "max_rounds": 1,
        "save_report": True,
    },
    "polish": {
        "enabled": True,
        "skill": "master-humanizer-skill",  # 可改为 humanizer-zh 或自定义 skill 目录名/路径
        "genre_doc": "genres/novel.md",     # 若该 skill 目录下存在则一并加载
        "save_report": True,
    },
    "chapter_defaults": {
        "min_words": 2500,
        "max_words": 5000,
        "povs": [],
        "timelines": ["主线"],
    },
    "retrieval": {
        "codex_budget_chars": 6000,
        "rag_budget_chars": 4000,
        "rag_top_k": 6,
        "prev_chapter_tail_chars": 800,
        "chunk_size_chars": 500,
        "chunk_overlap_chars": 100,
    },
    "embedding": {
        "provider": "openai",
        "model": "",
        "base_url_env": "NOVEL_EMBED_BASE_URL",
        "api_key_env": "NOVEL_EMBED_API_KEY",
        "timeout_seconds": 20,
        "batch_size": 16,
    },
    "checks": {
        "enable_default_cliches": True,
        "extra_cliches": [],
        "allow_cliches": [],
        "ignore_terms": [],
        "repeat_ngram_min_len": 2,
        "repeat_ngram_max_len": 6,
        "repeat_ngram_threshold": 8,
        "consecutive_opener_limit": 3,
    },
}


@dataclass(frozen=True)
class EmbeddingConfig:
    provider: str
    model: str
    base_url: str
    api_key: str
    api_key_source: str
    timeout_seconds: int
    batch_size: int

    def is_enabled(self) -> bool:
        return self.provider.lower() != "disabled"

    def is_configured(self) -> bool:
        return self.is_enabled() and bool(self.api_key) and bool(self.model)

    def to_safe_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model or None,
            "base_url_set": bool(self.base_url),
            "base_url": self.base_url or None,
            "api_key_status": self.api_key_source,
            "configured": self.is_configured(),
            "timeout_seconds": self.timeout_seconds,
            "batch_size": self.batch_size,
        }


def get_plugin_dir() -> Path:
    env_dir = os.environ.get("NOVEL_FORGE_PLUGIN_DIR")
    if env_dir:
        return Path(env_dir).resolve()
    return Path(__file__).resolve().parents[2]


def get_profiles_dir() -> Path:
    return get_plugin_dir() / "profiles"


def get_data_dir() -> Path:
    return get_plugin_dir() / "engine" / "data"


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_env_file(path: Path | None = None) -> dict[str, str]:
    target = path or USER_CONFIG_ENV
    if not target.is_file():
        return {}
    values: dict[str, str] = {}
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def _lookup(
    env_name: str,
    file_env: dict[str, str],
    default: str = "",
) -> tuple[str, str]:
    env_val = os.environ.get(env_name, "").strip()
    if env_val:
        return env_val, f"set (env:{env_name})"
    file_val = file_env.get(env_name, "").strip()
    if file_val:
        return file_val, "set (config.env)"
    return default.strip(), "unset"


def resolve_embedding_config(
    book_cfg: dict[str, Any],
    *,
    env_file: Path | None = None,
) -> EmbeddingConfig:
    emb = book_cfg.get("embedding") or {}
    file_env = load_env_file(env_file)

    provider_default = str(emb.get("provider") or "openai").strip().lower()
    provider, _ = _lookup("NOVEL_EMBED_PROVIDER", file_env, provider_default)
    provider = provider.lower() or "openai"

    model_default = str(emb.get("model") or "").strip()
    model, _ = _lookup("NOVEL_EMBED_MODEL", file_env, model_default)

    base_url_env = str(emb.get("base_url_env") or "NOVEL_EMBED_BASE_URL").strip()
    fallback_base = str(emb.get("base_url") or "").strip()
    if not fallback_base:
        fallback_base = (
            DEFAULT_GEMINI_BASE_URL if provider == "gemini" else DEFAULT_OPENAI_BASE_URL
        )
    base_url, _ = _lookup(base_url_env, file_env, fallback_base)

    api_key_env = str(emb.get("api_key_env") or "NOVEL_EMBED_API_KEY").strip()
    api_key, key_source = _lookup(api_key_env, file_env, "")
    if not api_key and provider == "gemini":
        api_key, key_source = _lookup("GEMINI_API_KEY", file_env, "")

    timeout = int(emb.get("timeout_seconds") or 20)
    batch_size = max(1, int(emb.get("batch_size") or 16))

    return EmbeddingConfig(
        provider=provider,
        model=model,
        base_url=base_url,
        api_key=api_key,
        api_key_source=key_source,
        timeout_seconds=timeout,
        batch_size=batch_size,
    )


def has_inline_api_key(raw_book_cfg: dict[str, Any]) -> bool:
    emb = raw_book_cfg.get("embedding")
    return isinstance(emb, dict) and bool(str(emb.get("api_key") or "").strip())


def resolve_polish_skill(
    book_cfg: dict[str, Any],
    *,
    skills_root: Path | None = None,
    book_root: Path | None = None,
) -> dict[str, Any]:
    """Locate the optional external de-AI-ification skill without bundling third-party text."""
    pol = book_cfg.get("polish") or {}
    skill_ref = str(pol.get("skill") or "").strip()
    genre_doc = str(pol.get("genre_doc") or "").strip()
    if not skill_ref:
        return {
            "configured": False,
            "skill": "",
            "found": False,
            "skill_dir": None,
            "skill_md": None,
            "genre_md": None,
        }

    candidates: list[Path] = []
    if skill_ref.startswith(("~", "/", "\\")) or (len(skill_ref) >= 2 and skill_ref[1] == ":"):
        p = Path(skill_ref).expanduser()
        candidates.append(p.parent if p.name == "SKILL.md" else p)
    else:
        if book_root is not None:
            candidates.append(book_root / ".agents" / "skills" / skill_ref)
        root = skills_root or (Path.home() / ".gemini" / "config" / "skills")
        candidates.append(root / skill_ref)

    for cand in candidates:
        skill_md = cand / "SKILL.md"
        if skill_md.is_file():
            resolved_dir = cand.resolve()
            resolved_genre: str | None = None
            if genre_doc:
                g_path = resolved_dir / genre_doc
                if g_path.is_file():
                    resolved_genre = str(g_path.resolve())
            return {
                "configured": True,
                "skill": skill_ref,
                "found": True,
                "skill_dir": str(resolved_dir),
                "skill_md": str(skill_md.resolve()),
                "genre_md": resolved_genre,
            }

    return {
        "configured": True,
        "skill": skill_ref,
        "found": False,
        "skill_dir": None,
        "skill_md": None,
        "genre_md": None,
    }
