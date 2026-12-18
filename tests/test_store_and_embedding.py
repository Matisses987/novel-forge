"""Tests for tokenizer, SQLite FTS5, mock embeddings, RRF hybrid RAG, and fallback."""

from __future__ import annotations

import io
import json
import urllib.error
from pathlib import Path
from typing import Any

import pytest

from novel_forge.config import EmbeddingConfig, has_inline_api_key, load_env_file
from novel_forge.embedding import EmbeddingClient
from novel_forge.errors import EmbeddingError, IndexMismatchError
from novel_forge.store import get_index_status, index_book, query_book
from novel_forge.tokenizer import build_fts_query, chunk_text, tokenize_for_fts


class _FakeResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._data = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._data

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def _semantic_vec(text: str, dim: int = 4) -> list[float]:
    # Deterministic toy vectors so "signal/orbit" cluster separately from "archive/harbor"
    v = [0.1] * dim
    if any(k in text for k in ("信号", "轨道", "折跃", "异常", "观测", "余烬")):
        v[0] = 1.0
    if any(k in text for k in ("档案", "旧港", "卷宗", "封存", "历史")):
        v[1] = 1.0
    if any(k in text for k in ("林渊", "阿渊", "铅笔")):
        v[2] = 1.0
    if any(k in text for k in ("苏晴", "十年")):
        v[3 % dim] = 1.0
    return v


def test_cjk_bigram_tokenizer_and_chunking() -> None:
    toks = tokenize_for_fts("林渊在Station-7记录")
    assert "林渊" in toks
    assert "station" in toks
    assert "7" in toks

    # Punctuation / boolean keywords remain safe quoted tokens
    q = build_fts_query('林渊 OR (NOT "星门") * ?')
    assert '"林渊"' in q
    assert '"or"' in q
    assert "*" not in q

    long_md = "# 标题一\n\n" + ("甲" * 180) + "\n\n" + ("乙" * 180) + "\n\n## 标题二\n\n短段。"
    chunks = chunk_text(long_md, chunk_size=200, overlap=40)
    assert len(chunks) >= 3
    assert chunks[0]["heading"] == "标题一"
    assert chunks[-1]["heading"] == "标题二"


def test_fts_only_degradation_and_incremental_index(sample_book: Path) -> None:
    (sample_book / "summaries" / "ch001.md").write_text(
        "---\nchapter: 1\n---\n林渊在夜班时收到一段来自旧港的异常脉冲。",
        encoding="utf-8",
    )
    res1 = index_book(sample_book)
    assert res1["vector_status"] == "degraded"
    assert res1["total_vectors"] == 0
    assert res1["indexed_files"] >= 4
    assert any("API Key" in w for w in res1["warnings"])

    # Second run skips unchanged files
    res2 = index_book(sample_book)
    assert res2["indexed_files"] == 0
    assert res2["skipped_files"] == res1["total_files"]

    # Query finds 2-char Chinese name via FTS5
    q = query_book(sample_book, "林渊")
    assert q["retrieval_mode"] == "fts_only"
    assert any("lin-yuan" in r["file_path"] or "ch001" in r["file_path"] for r in q["results"])

    # Deleting a file removes it from index
    (sample_book / "summaries" / "ch001.md").unlink()
    res3 = index_book(sample_book)
    assert res3["deleted_files"] == 1
    assert get_index_status(sample_book)["stale_files"] == 0


def test_openai_compatible_mock_hybrid_and_mismatch(sample_book: Path) -> None:
    (sample_book / "summaries" / "ch001.md").write_text(
        "---\nchapter: 1\n---\n夜班记录员捕获轨道余烬波段。",
        encoding="utf-8",
    )
    (sample_book / "summaries" / "ch002.md").write_text(
        "---\nchapter: 2\n---\n旧港卷宗被重新封存进地下档案库。",
        encoding="utf-8",
    )
    seen_calls: list[dict[str, Any]] = []

    def fake_openai(req: Any, timeout: int = 20) -> _FakeResponse:
        assert req.full_url == "https://mock.example/v1/embeddings"
        assert req.get_header("Authorization") == "Bearer secret-openai-key"
        body = json.loads(req.data.decode("utf-8"))
        seen_calls.append(body)
        inputs = body["input"]
        # Return reversed order to verify index sorting
        data = [
            {"index": i, "embedding": _semantic_vec(txt, dim=4)}
            for i, txt in reversed(list(enumerate(inputs)))
        ]
        return _FakeResponse({"data": data})

    cfg = EmbeddingConfig(
        provider="openai",
        model="bge-m3",
        base_url="https://mock.example/v1",
        api_key="secret-openai-key",
        api_key_source="set (test)",
        timeout_seconds=10,
        batch_size=3,
    )
    client = EmbeddingClient(cfg, urlopen_fn=fake_openai)
    idx = index_book(sample_book, client=client)
    assert idx["vector_status"] == "ok"
    assert idx["total_vectors"] == idx["total_chunks"]
    assert idx["meta"]["embedding_dim"] == "4"
    assert len(seen_calls) >= 2  # batching applied

    # Semantic query with zero exact keyword overlap still ranks ch001 high
    q = query_book(sample_book, "信号 异常", client=client, top_k=3)
    assert q["retrieval_mode"] == "hybrid"
    assert q["results"][0]["file_path"] in ("summaries/ch001.md", "codex/characters/lin-yuan.md")

    # Switching model triggers IndexMismatchError without --no-vector
    cfg_other = EmbeddingConfig(
        provider="openai",
        model="text-embedding-3-large",
        base_url="https://mock.example/v1",
        api_key="secret-openai-key",
        api_key_source="set (test)",
        timeout_seconds=10,
        batch_size=4,
    )
    client_other = EmbeddingClient(cfg_other, urlopen_fn=fake_openai)
    with pytest.raises(IndexMismatchError):
        query_book(sample_book, "信号", client=client_other)

    # --no-vector still works
    q_fts = query_book(sample_book, "林渊", no_vector=True, client=client_other)
    assert q_fts["retrieval_mode"] == "fts_only"

    # Dimension change during incremental index also raises IndexMismatchError
    (sample_book / "summaries" / "ch003.md").write_text("新章节内容。", encoding="utf-8")

    def fake_wrong_dim(req: Any, timeout: int = 20) -> _FakeResponse:
        body = json.loads(req.data.decode("utf-8"))
        return _FakeResponse(
            {"data": [{"index": i, "embedding": [1.0, 0.0]} for i in range(len(body["input"]))]}
        )

    client_bad_dim = EmbeddingClient(cfg, urlopen_fn=fake_wrong_dim)
    with pytest.raises(IndexMismatchError):
        index_book(sample_book, client=client_bad_dim)

    # Reindex clears old vectors and succeeds
    re = index_book(sample_book, rebuild=True, client=client_bad_dim)
    assert re["meta"]["embedding_dim"] == "2"


def test_gemini_client_and_error_key_sanitization() -> None:
    def fake_gemini(req: Any, timeout: int = 20) -> _FakeResponse:
        assert req.full_url.endswith("/models/gemini-embedding-001:batchEmbedContents")
        assert "key=" not in req.full_url
        assert req.get_header("X-goog-api-key") == "gem-secret-123"
        body = json.loads(req.data.decode("utf-8"))
        assert len(body["requests"]) == 2
        return _FakeResponse({"embeddings": [{"values": [0.5, 0.5]}, {"values": [1.0, 0.0]}]})

    cfg = EmbeddingConfig(
        provider="gemini",
        model="models/gemini-embedding-001",
        base_url="https://generativelanguage.googleapis.com/v1beta",
        api_key="gem-secret-123",
        api_key_source="set (test)",
        timeout_seconds=10,
        batch_size=8,
    )
    vecs = EmbeddingClient(cfg, urlopen_fn=fake_gemini).embed_texts(["a", "b"])
    assert vecs == [[0.5, 0.5], [1.0, 0.0]]

    # HTTP error echoing secret must be sanitized
    def fake_err(req: Any, timeout: int = 20) -> Any:
        raise urllib.error.HTTPError(
            req.full_url,
            401,
            "Unauthorized",
            {},
            io.BytesIO(b"bad key gem-secret-123"),
        )

    with pytest.raises(EmbeddingError) as ei:
        EmbeddingClient(cfg, urlopen_fn=fake_err).embed_texts(["a"])
    assert "gem-secret-123" not in str(ei.value)
    assert "***" in str(ei.value)


def test_env_file_and_inline_key_warning(tmp_path: Path) -> None:
    env_p = tmp_path / "config.env"
    env_p.write_text('# comment\nexport NOVEL_EMBED_MODEL="bge-m3"\nNOVEL_EMBED_API_KEY=\'k123\'\n', encoding="utf-8")
    parsed = load_env_file(env_p)
    assert parsed == {"NOVEL_EMBED_MODEL": "bge-m3", "NOVEL_EMBED_API_KEY": "k123"}
    assert has_inline_api_key({"embedding": {"api_key": "oops"}}) is True
    assert has_inline_api_key({"embedding": {"api_key_env": "NOVEL_EMBED_API_KEY"}}) is False
