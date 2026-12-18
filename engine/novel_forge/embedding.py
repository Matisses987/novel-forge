"""Embedding API clients (OpenAI-compatible & Gemini) and vector math."""

from __future__ import annotations

import json
import math
import urllib.error
import urllib.request
from array import array
from typing import Any, Callable

from . import __version__
from .config import EmbeddingConfig
from .errors import EmbeddingError

try:
    import numpy as _np
except ImportError:  # pragma: no cover - fallback when numpy is absent
    _np = None

_LITTLE_ENDIAN = array("f").itemsize == 4


def pack_vector(vec: list[float]) -> bytes:
    if _np is not None:
        return _np.asarray(vec, dtype="<f4").tobytes()
    arr = array("f", (float(x) for x in vec))
    if not _LITTLE_ENDIAN:  # pragma: no cover
        raise EmbeddingError("Unsupported float32 width")
    return arr.tobytes()


def vector_dim(blob: bytes) -> int:
    return len(blob) // 4


def cosine_scores(query_vec: list[float], blobs: list[bytes]) -> list[float]:
    if not blobs or not query_vec:
        return []
    dim = len(query_vec)
    if _np is not None:
        q = _np.asarray(query_vec, dtype="<f4")
        q_norm = float(_np.linalg.norm(q))
        if q_norm == 0.0:
            return [0.0] * len(blobs)
        scores: list[float] = []
        valid_indices: list[int] = []
        valid_rows: list[Any] = []
        for idx, blob in enumerate(blobs):
            if blob and len(blob) == dim * 4:
                valid_indices.append(idx)
                valid_rows.append(_np.frombuffer(blob, dtype="<f4"))
            scores.append(0.0)
        if not valid_rows:
            return scores
        mat = _np.vstack(valid_rows)
        norms = _np.linalg.norm(mat, axis=1)
        dots = mat @ q
        for pos, idx in enumerate(valid_indices):
            denom = float(norms[pos]) * q_norm
            scores[idx] = float(dots[pos] / denom) if denom > 0.0 else 0.0
        return scores

    # Pure standard-library fallback
    q_norm = math.sqrt(sum(float(x) * float(x) for x in query_vec))
    if q_norm == 0.0:
        return [0.0] * len(blobs)
    out: list[float] = []
    for blob in blobs:
        if not blob or len(blob) != dim * 4:
            out.append(0.0)
            continue
        arr = array("f")
        arr.frombytes(blob)
        dot = sum(a * b for a, b in zip(query_vec, arr))
        b_norm = math.sqrt(sum(b * b for b in arr))
        out.append(dot / (q_norm * b_norm) if b_norm > 0.0 else 0.0)
    return out


class EmbeddingClient:
    """Minimal HTTP embedding client supporting OpenAI-compatible and Gemini APIs."""

    def __init__(
        self,
        config: EmbeddingConfig,
        *,
        urlopen_fn: Callable[..., Any] | None = None,
    ) -> None:
        self.config = config
        self._urlopen = urlopen_fn or urllib.request.urlopen

    def _sanitize(self, msg: str) -> str:
        if self.config.api_key:
            return msg.replace(self.config.api_key, "***")
        return msg

    def _post_json(self, url: str, headers: dict[str, str], payload: dict[str, Any]) -> Any:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with self._urlopen(req, timeout=self.config.timeout_seconds) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                detail = str(exc.reason)
            raise EmbeddingError(
                self._sanitize(f"Embedding API HTTP {exc.code}: {detail}")
            ) from None
        except urllib.error.URLError as exc:
            raise EmbeddingError(
                self._sanitize(f"Embedding API 网络错误：{exc.reason}")
            ) from None
        except TimeoutError:
            raise EmbeddingError(
                f"Embedding API 请求超时（>{self.config.timeout_seconds}s）"
            ) from None
        except Exception as exc:
            raise EmbeddingError(self._sanitize(f"Embedding API 调用失败：{exc}")) from None

        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise EmbeddingError(f"Embedding API 返回非 JSON 响应：{exc}") from None

    def _embed_openai_batch(self, batch: list[str]) -> list[list[float]]:
        base = self.config.base_url.rstrip("/")
        url = base if base.endswith("/embeddings") else f"{base}/embeddings"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
            "User-Agent": f"novel-forge/{__version__}",
        }
        payload = {"model": self.config.model, "input": batch}
        body = self._post_json(url, headers, payload)
        items = body.get("data") if isinstance(body, dict) else None
        if not isinstance(items, list) or len(items) != len(batch):
            raise EmbeddingError("OpenAI 兼容 Embedding 响应缺少有效的 data 列表或数量不匹配")
        items_sorted = sorted(items, key=lambda x: int(x.get("index", 0)))
        vectors: list[list[float]] = []
        for item in items_sorted:
            vec = item.get("embedding")
            if not isinstance(vec, list) or not vec:
                raise EmbeddingError("OpenAI 兼容 Embedding 响应中的向量为空")
            vectors.append([float(v) for v in vec])
        return vectors

    def _embed_gemini_batch(self, batch: list[str]) -> list[list[float]]:
        model_id = self.config.model.strip()
        if model_id.startswith("models/"):
            model_id = model_id[len("models/") :]
        base = self.config.base_url.rstrip("/")
        url = f"{base}/models/{model_id}:batchEmbedContents"
        headers = {
            "x-goog-api-key": self.config.api_key,
            "Content-Type": "application/json",
            "User-Agent": f"novel-forge/{__version__}",
        }
        payload = {
            "requests": [
                {
                    "model": f"models/{model_id}",
                    "content": {"parts": [{"text": text}]},
                }
                for text in batch
            ]
        }
        body = self._post_json(url, headers, payload)
        items = body.get("embeddings") if isinstance(body, dict) else None
        if not isinstance(items, list) or len(items) != len(batch):
            raise EmbeddingError("Gemini Embedding 响应缺少有效的 embeddings 列表或数量不匹配")
        vectors: list[list[float]] = []
        for item in items:
            vec = item.get("values") if isinstance(item, dict) else None
            if not isinstance(vec, list) or not vec:
                raise EmbeddingError("Gemini Embedding 响应中的向量为空")
            vectors.append([float(v) for v in vec])
        return vectors

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if not self.config.is_enabled():
            raise EmbeddingError("Embedding 已禁用（provider=disabled）")
        if not self.config.api_key:
            raise EmbeddingError("未配置 Embedding API Key")
        if not self.config.model:
            raise EmbeddingError("未配置 Embedding 模型名（NOVEL_EMBED_MODEL 或 book.yaml）")

        provider = self.config.provider.lower()
        results: list[list[float]] = []
        step = max(1, self.config.batch_size)
        for i in range(0, len(texts), step):
            batch = texts[i : i + step]
            if provider in ("openai", "openai-compatible"):
                results.extend(self._embed_openai_batch(batch))
            elif provider == "gemini":
                results.extend(self._embed_gemini_batch(batch))
            else:
                raise EmbeddingError(f"不支持的 Embedding provider：{self.config.provider}")
        return results
