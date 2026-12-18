"""SQLite FTS5 + float32 vector hybrid RAG store with incremental indexing."""

from __future__ import annotations

import hashlib
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .book import load_book_config
from .codex import load_codex, match_codex
from .config import resolve_embedding_config
from .embedding import EmbeddingClient, cosine_scores, pack_vector
from .errors import EmbeddingError, IndexMismatchError
from .frontmatter import read_markdown
from .tokenizer import build_fts_query, chunk_text, tokenize_for_fts

INDEX_SCHEMA_VERSION = "1"
INDEX_DIRS = ("outline", "codex", "summaries", "chapters")
_CH_NUM_RE = re.compile(r"ch0*(\d+)\.md$", re.IGNORECASE)

_DDL = """
CREATE TABLE IF NOT EXISTS index_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS files (
    path TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    chapter INTEGER,
    sha256 TEXT NOT NULL,
    mtime REAL NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_path TEXT NOT NULL REFERENCES files(path) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    heading TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL,
    text_tokens TEXT NOT NULL,
    vector BLOB,
    char_len INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chunks_file_path ON chunks(file_path);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    text_tokens,
    content='chunks',
    content_rowid='id',
    tokenize='unicode61'
);

CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts(rowid, text_tokens) VALUES (new.id, new.text_tokens);
END;

CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, text_tokens)
    VALUES ('delete', old.id, old.text_tokens);
END;

CREATE TRIGGER IF NOT EXISTS chunks_au AFTER UPDATE OF text_tokens ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, text_tokens)
    VALUES ('delete', old.id, old.text_tokens);
    INSERT INTO chunks_fts(rowid, text_tokens) VALUES (new.id, new.text_tokens);
END;
"""


def get_db_path(root: Path) -> Path:
    return root / ".novel" / "index.sqlite"


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _open_db(root: Path, *, rebuild: bool = False) -> sqlite3.Connection:
    db_path = get_db_path(root)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if rebuild and db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.executescript(_DDL)
    conn.execute(
        "INSERT OR REPLACE INTO index_meta(key, value) VALUES ('schema_version', ?)",
        (INDEX_SCHEMA_VERSION,),
    )
    return conn


def _get_meta(conn: sqlite3.Connection) -> dict[str, str]:
    rows = conn.execute("SELECT key, value FROM index_meta").fetchall()
    return {str(r["key"]): str(r["value"]) for r in rows}


def _set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO index_meta(key, value) VALUES (?, ?)",
        (key, value),
    )


def _scan_canonical_files(root: Path) -> dict[str, tuple[Path, str, int | None]]:
    found: dict[str, tuple[Path, str, int | None]] = {}
    for kind in INDEX_DIRS:
        folder = root / kind
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob("*.md")):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            ch_match = _CH_NUM_RE.search(path.name)
            chapter = int(ch_match.group(1)) if ch_match else None
            found[rel] = (path, kind, chapter)
    return found


def _check_embedding_compat(
    conn: sqlite3.Connection,
    provider: str,
    model: str,
    dim: int | None = None,
) -> None:
    vec_count = int(
        conn.execute("SELECT COUNT(*) FROM chunks WHERE vector IS NOT NULL").fetchone()[0]
    )
    if vec_count == 0:
        return
    meta = _get_meta(conn)
    stored_provider = meta.get("embedding_provider", "")
    stored_model = meta.get("embedding_model", "")
    stored_dim = meta.get("embedding_dim", "")
    if stored_provider and stored_provider != provider:
        raise IndexMismatchError(
            f"索引 Embedding provider 不一致：索引为 '{stored_provider}'，当前配置为 '{provider}'。"
            "请运行 novel-forge reindex 全量重建，或追加 --no-vector 仅使用 FTS5 检索。"
        )
    if stored_model and stored_model != model:
        raise IndexMismatchError(
            f"索引 Embedding 模型不一致：索引为 '{stored_model}'，当前配置为 '{model}'。"
            "请运行 novel-forge reindex 全量重建，或追加 --no-vector 仅使用 FTS5 检索。"
        )
    if dim is not None and stored_dim and int(stored_dim) != dim:
        raise IndexMismatchError(
            f"索引 Embedding 维度不一致：索引为 {stored_dim}，当前接口返回 {dim}。"
            "请运行 novel-forge reindex 全量重建。"
        )


def index_book(
    root: Path,
    *,
    rebuild: bool = False,
    no_vector: bool = False,
    client: EmbeddingClient | None = None,
) -> dict[str, Any]:
    book_cfg = load_book_config(root)
    ret_cfg = book_cfg.get("retrieval") or {}
    chunk_size = int(ret_cfg.get("chunk_size_chars") or 500)
    overlap = int(ret_cfg.get("chunk_overlap_chars") or 100)

    emb_cfg = resolve_embedding_config(book_cfg) if client is None else client.config
    emb_client = client or EmbeddingClient(emb_cfg)

    conn = _open_db(root, rebuild=rebuild)
    warnings: list[str] = []
    try:
        disk_files = _scan_canonical_files(root)
        existing_rows = {
            str(r["path"]): str(r["sha256"])
            for r in conn.execute("SELECT path, sha256 FROM files").fetchall()
        }

        deleted = sorted(set(existing_rows) - set(disk_files))
        for rel in deleted:
            conn.execute("DELETE FROM files WHERE path = ?", (rel,))

        indexed_files = 0
        skipped_files = 0
        new_chunks = 0
        now = _utc_now()

        for rel, (path, kind, chapter) in disk_files.items():
            digest = _sha256(path)
            if existing_rows.get(rel) == digest:
                skipped_files += 1
                continue
            meta, body = read_markdown(path)
            header_bits: list[str] = []
            for k in ("name", "title", "arc_stage", "status"):
                if meta.get(k):
                    header_bits.append(f"{k}: {meta[k]}")
            for k in ("aliases", "triggers", "povs", "timelines"):
                val = meta.get(k)
                if isinstance(val, list) and val:
                    header_bits.append(f"{k}: " + " ".join(str(x) for x in val))
            prefix = ("\n".join(header_bits) + "\n\n") if header_bits else ""
            chunks = chunk_text(prefix + body.strip(), chunk_size=chunk_size, overlap=overlap)

            conn.execute("DELETE FROM chunks WHERE file_path = ?", (rel,))
            conn.execute(
                "INSERT OR REPLACE INTO files(path, kind, chapter, sha256, mtime, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (rel, kind, chapter, digest, path.stat().st_mtime, now),
            )
            for idx, ch in enumerate(chunks):
                tokens = tokenize_for_fts(f"{ch['heading']} {ch['text']}")
                conn.execute(
                    "INSERT INTO chunks(file_path, chunk_index, heading, text, text_tokens, vector, char_len) "
                    "VALUES (?, ?, ?, ?, ?, NULL, ?)",
                    (rel, idx, ch["heading"], ch["text"], tokens, ch["char_len"]),
                )
                new_chunks += 1
            indexed_files += 1

        _set_meta(conn, "updated_at", now)
        conn.commit()

        # Vector embedding phase (backfills any chunks with NULL vector)
        embedded_chunks = 0
        vector_status = "skipped"
        pending = conn.execute(
            "SELECT id, text FROM chunks WHERE vector IS NULL ORDER BY id"
        ).fetchall()

        if no_vector:
            vector_status = "disabled_by_flag"
        elif not emb_cfg.is_configured():
            vector_status = "degraded"
            if not emb_cfg.is_enabled():
                warnings.append("Embedding 已禁用，仅建立 FTS5 索引。")
            elif not emb_cfg.api_key:
                warnings.append("未配置 Embedding API Key，已降级为仅 FTS5 索引。")
            else:
                warnings.append("未配置 Embedding 模型名，已降级为仅 FTS5 索引。")
        elif pending:
            _check_embedding_compat(conn, emb_cfg.provider, emb_cfg.model)
            try:
                texts = [str(r["text"]) for r in pending]
                vectors = emb_client.embed_texts(texts)
                if vectors:
                    dim = len(vectors[0])
                    if any(len(v) != dim for v in vectors):
                        raise EmbeddingError("同批次返回的 Embedding 向量维度不一致")
                    _check_embedding_compat(conn, emb_cfg.provider, emb_cfg.model, dim=dim)
                    for row, vec in zip(pending, vectors):
                        conn.execute(
                            "UPDATE chunks SET vector = ? WHERE id = ?",
                            (pack_vector(vec), int(row["id"])),
                        )
                    _set_meta(conn, "embedding_provider", emb_cfg.provider)
                    _set_meta(conn, "embedding_model", emb_cfg.model)
                    _set_meta(conn, "embedding_dim", str(dim))
                    conn.commit()
                    embedded_chunks = len(vectors)
                    vector_status = "ok"
            except EmbeddingError as exc:
                vector_status = "degraded"
                warnings.append(f"向量生成失败，已保留 FTS5 索引：{exc}")
        else:
            vector_status = "up_to_date"

        total_files = int(conn.execute("SELECT COUNT(*) FROM files").fetchone()[0])
        total_chunks = int(conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])
        total_vectors = int(
            conn.execute("SELECT COUNT(*) FROM chunks WHERE vector IS NOT NULL").fetchone()[0]
        )
        return {
            "db_path": str(get_db_path(root)),
            "rebuild": rebuild,
            "indexed_files": indexed_files,
            "skipped_files": skipped_files,
            "deleted_files": len(deleted),
            "new_chunks": new_chunks,
            "embedded_chunks": embedded_chunks,
            "vector_status": vector_status,
            "total_files": total_files,
            "total_chunks": total_chunks,
            "total_vectors": total_vectors,
            "meta": _get_meta(conn),
            "warnings": warnings,
        }
    finally:
        conn.close()


def get_index_status(root: Path) -> dict[str, Any]:
    db_path = get_db_path(root)
    disk_files = _scan_canonical_files(root)
    if not db_path.is_file():
        return {
            "exists": False,
            "db_path": str(db_path),
            "disk_files": len(disk_files),
            "indexed_files": 0,
            "stale_files": len(disk_files),
            "total_chunks": 0,
            "total_vectors": 0,
            "meta": {},
        }
    conn = _open_db(root, rebuild=False)
    try:
        db_files = {
            str(r["path"]): str(r["sha256"])
            for r in conn.execute("SELECT path, sha256 FROM files").fetchall()
        }
        stale = 0
        for rel, (path, _, _) in disk_files.items():
            if db_files.get(rel) != _sha256(path):
                stale += 1
        stale += len(set(db_files) - set(disk_files))
        return {
            "exists": True,
            "db_path": str(db_path),
            "disk_files": len(disk_files),
            "indexed_files": len(db_files),
            "stale_files": stale,
            "total_chunks": int(conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]),
            "total_vectors": int(
                conn.execute("SELECT COUNT(*) FROM chunks WHERE vector IS NOT NULL").fetchone()[0]
            ),
            "meta": _get_meta(conn),
        }
    finally:
        conn.close()


def query_book(
    root: Path,
    query: str,
    *,
    top_k: int = 6,
    no_vector: bool = False,
    exclude_paths: set[str] | None = None,
    include_codex_matches: bool = True,
    client: EmbeddingClient | None = None,
) -> dict[str, Any]:
    book_cfg = load_book_config(root)
    ret_cfg = book_cfg.get("retrieval") or {}
    excluded = {p.replace("\\", "/") for p in (exclude_paths or set())}
    warnings: list[str] = []

    codex_hits: list[dict[str, Any]] = []
    if include_codex_matches:
        entries = load_codex(root)
        codex_hits, _ = match_codex(
            entries,
            query_text=query,
            budget_chars=int(ret_cfg.get("codex_budget_chars") or 6000),
        )

    db_path = get_db_path(root)
    if not db_path.is_file():
        return {
            "query": query,
            "retrieval_mode": "fts_only",
            "codex_matches": [
                {k: v for k, v in c.items() if k != "body"} for c in codex_hits
            ],
            "results": [],
            "warnings": ["尚未建立索引（.novel/index.sqlite 不存在），请先运行 novel-forge index。"],
        }

    conn = _open_db(root, rebuild=False)
    try:
        # 1. FTS5 search
        fts_expr = build_fts_query(query)
        fts_ranks: dict[int, int] = {}
        chunk_cache: dict[int, dict[str, Any]] = {}
        if fts_expr:
            limit = max(top_k * 5, 25)
            rows = conn.execute(
                """
                SELECT c.id, c.file_path, c.chunk_index, c.heading, c.text, c.char_len,
                       f.kind, f.chapter, bm25(chunks_fts) AS rank_score
                FROM chunks_fts
                JOIN chunks c ON c.id = chunks_fts.rowid
                JOIN files f ON f.path = c.file_path
                WHERE chunks_fts MATCH ?
                ORDER BY rank_score
                LIMIT ?
                """,
                (fts_expr, limit),
            ).fetchall()
            rank = 0
            for r in rows:
                if str(r["file_path"]) in excluded:
                    continue
                rank += 1
                cid = int(r["id"])
                fts_ranks[cid] = rank
                chunk_cache[cid] = {
                    "id": cid,
                    "file_path": str(r["file_path"]),
                    "chunk_index": int(r["chunk_index"]),
                    "heading": str(r["heading"]),
                    "text": str(r["text"]),
                    "char_len": int(r["char_len"]),
                    "kind": str(r["kind"]),
                    "chapter": r["chapter"],
                }

        # 2. Vector search (with compatibility check & graceful degradation)
        vec_ranks: dict[int, int] = {}
        vec_sims: dict[int, float] = {}
        used_vector = False

        emb_cfg = resolve_embedding_config(book_cfg) if client is None else client.config
        emb_client = client or EmbeddingClient(emb_cfg)
        vec_count = int(
            conn.execute("SELECT COUNT(*) FROM chunks WHERE vector IS NOT NULL").fetchone()[0]
        )

        if no_vector:
            pass
        elif vec_count == 0:
            if emb_cfg.is_configured():
                warnings.append("索引中尚无向量数据，已使用 FTS5 检索（可运行 novel-forge index 补全向量）。")
        elif not emb_cfg.is_configured():
            warnings.append("未配置 Embedding API，已自动降级为 Codex + FTS5 检索。")
        else:
            _check_embedding_compat(conn, emb_cfg.provider, emb_cfg.model)
            try:
                q_vecs = emb_client.embed_texts([query])
                if q_vecs:
                    q_vec = q_vecs[0]
                    _check_embedding_compat(
                        conn, emb_cfg.provider, emb_cfg.model, dim=len(q_vec)
                    )
                    v_rows = conn.execute(
                        """
                        SELECT c.id, c.file_path, c.chunk_index, c.heading, c.text, c.char_len,
                               c.vector, f.kind, f.chapter
                        FROM chunks c
                        JOIN files f ON f.path = c.file_path
                        WHERE c.vector IS NOT NULL
                        """
                    ).fetchall()
                    blobs = [bytes(r["vector"]) for r in v_rows]
                    scores = cosine_scores(q_vec, blobs)
                    scored = sorted(
                        zip(v_rows, scores),
                        key=lambda pair: pair[1],
                        reverse=True,
                    )
                    rank = 0
                    for r, sim in scored:
                        if str(r["file_path"]) in excluded:
                            continue
                        rank += 1
                        cid = int(r["id"])
                        vec_ranks[cid] = rank
                        vec_sims[cid] = round(float(sim), 4)
                        if cid not in chunk_cache:
                            chunk_cache[cid] = {
                                "id": cid,
                                "file_path": str(r["file_path"]),
                                "chunk_index": int(r["chunk_index"]),
                                "heading": str(r["heading"]),
                                "text": str(r["text"]),
                                "char_len": int(r["char_len"]),
                                "kind": str(r["kind"]),
                                "chapter": r["chapter"],
                            }
                        if rank >= max(top_k * 5, 25):
                            break
                    used_vector = True
            except EmbeddingError as exc:
                warnings.append(f"向量查询失败，已自动降级为 Codex + FTS5 检索：{exc}")

        # 3. RRF fusion
        rrf_k = 60.0
        candidate_ids = set(fts_ranks) | set(vec_ranks)
        fused: list[dict[str, Any]] = []
        for cid in candidate_ids:
            score = 0.0
            if cid in fts_ranks:
                score += 1.0 / (rrf_k + fts_ranks[cid])
            if cid in vec_ranks:
                score += 1.0 / (rrf_k + vec_ranks[cid])
            item = dict(chunk_cache[cid])
            item["score"] = round(score, 6)
            item["fts_rank"] = fts_ranks.get(cid)
            item["vec_rank"] = vec_ranks.get(cid)
            item["vec_similarity"] = vec_sims.get(cid)
            fused.append(item)

        fused.sort(key=lambda x: (-x["score"], x["file_path"], x["chunk_index"]))
        results = fused[: max(0, int(top_k))]

        mode = "hybrid" if used_vector else "fts_only"
        return {
            "query": query,
            "retrieval_mode": mode,
            "codex_matches": [
                {k: v for k, v in c.items() if k != "body"} for c in codex_hits
            ],
            "results": results,
            "warnings": warnings,
        }
    finally:
        conn.close()
