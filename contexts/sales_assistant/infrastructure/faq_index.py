"""FAQ 知识库检索（向量 + 关键词混合）。

- 数据：`contexts/sales_assistant/resources/faq.json`（33 条，原文不改写）；
- 向量：千问 Embedding（`.env` 的 `EMBEDDING_*`，缺省回退 `QWEN_*`），1024 维；
- 打分：余弦 + 关键词命中加分（`KEYWORD_BONUS`，截断到 1）。关键词是**加分**不是加权，
  见下方常量注释；阈值由 `tests/fixtures/faq_eval.json` 实测校准，不是拍脑袋；
- 降级：无 key / 网络失败 / 缓存缺失 → 纯关键词打分，离线与 CI 都可用。
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import threading
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

import httpx

from contexts.sales_assistant.domain.ports import FaqHit
from shared.infrastructure.observability import get_logger

logger = get_logger(__name__)

RESOURCE = Path(__file__).resolve().parent.parent / "resources" / "faq.json"
VECTOR_CACHE = Path("data/faq_vectors.json")

# 阈值 0.60：由 tests/fixtures/faq_eval.json（54 正样本含 14 条口语/超短 + 7 负样本）
# 经 scripts/eval_faq.py 实测校准，**不是手感值**：
#   0.58~0.60 零误报平台区（R@1 94.4%、MRR 0.944）；
#   0.56 及以下开始把负样本当答案（误报 1/7）；
#   0.62 以上开始漏掉口语短问（hard 子集 R@1 从 11/14 掉到 10/14）。
# 改这个数之前先跑评测脚本重测，否则等于把校准结果改回拍脑袋。
HIT_THRESHOLD = 0.60
# 关键词是**加分**而不是加权：早期写成 0.4*kw + 0.6*cos，导致纯语义命中最高只有 0.6，
# 「课程有效期 24 个月是什么意思？」余弦 0.95 也被判 MISS。改成 cos + 0.15*kw 后再截断到 1。
KEYWORD_BONUS = 0.15
BATCH_SIZE = 10  # 千问 Embedding 单次上限 10 条，超过直接 400
# 查询向量 LRU：同一条问法（用户复读、审计接口回扫历史）不重复走网络，
# 单次 embedding 是一次 HTTP 往返，直接叠在流式首字延迟上。
QUERY_CACHE_SIZE = 128


@dataclass(frozen=True, slots=True)
class FaqItem:
    faq_id: str
    question: str
    answer: str
    keywords: tuple[str, ...]
    category: str


def load_faq_items(path: Path | None = None) -> tuple[FaqItem, ...]:
    raw = json.loads((path or RESOURCE).read_text(encoding="utf-8"))
    return tuple(
        FaqItem(
            faq_id=row["id"],
            question=row["question"],
            answer=row["answer"],
            keywords=tuple(row.get("keywords") or ()),
            category=row.get("category", "other"),
        )
        for row in raw["items"]
    )


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class QwenEmbedder:
    """千问 Embedding（OpenAI 兼容 /embeddings）。配置缺失时 `available=False`。"""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._base = (
            base_url or os.getenv("EMBEDDING_BASE_URL") or os.getenv("QWEN_BASE_URL") or ""
        ).rstrip("/")
        self._key = api_key or os.getenv("EMBEDDING_API_KEY") or os.getenv("QWEN_API_KEY") or ""
        self._model = (
            model or os.getenv("EMBEDDING_MODEL") or os.getenv("QWEN_EMBEDDING_MODEL") or ""
        )
        self._timeout = timeout

    @property
    def available(self) -> bool:
        return bool(self._base and self._key and self._model)

    @property
    def signature(self) -> str:
        return f"{self._model}@{self._base}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not self.available:
            raise RuntimeError("Embedding 未配置")
        out: list[list[float]] = []
        with httpx.Client(timeout=self._timeout) as client:
            for i in range(0, len(texts), BATCH_SIZE):
                resp = client.post(
                    f"{self._base}/embeddings",
                    json={
                        "model": self._model,
                        "input": texts[i : i + BATCH_SIZE],
                        "encoding_format": "float",
                    },
                    headers={"Authorization": f"Bearer {self._key}"},
                )
                if resp.status_code != 200:
                    raise RuntimeError(f"Embedding HTTP {resp.status_code}")
                out.extend(row["embedding"] for row in resp.json()["data"])
        return out


class LocalFaqIndex:
    """`FaqIndexPort` 实现：进程内索引，向量缓存到 `data/faq_vectors.json`。"""

    def __init__(
        self,
        items: tuple[FaqItem, ...] | None = None,
        embedder: QwenEmbedder | None = None,
        *,
        threshold: float = HIT_THRESHOLD,
        cache_path: Path = VECTOR_CACHE,
    ) -> None:
        self._items = items or load_faq_items()
        self._embedder = embedder if embedder is not None else QwenEmbedder()
        self._threshold = threshold
        self._cache_path = cache_path
        self._vectors: list[list[float]] | None = None
        self._vector_warned = False
        self._query_cache: OrderedDict[str, list[float]] = OrderedDict()
        self._cache_lock = threading.Lock()

    # ---------- 索引 ----------
    def _texts(self) -> list[str]:
        return [item.question for item in self._items]

    def _load_vectors(self) -> list[list[float]] | None:
        if self._vectors is not None:
            return self._vectors
        if not self._embedder.available:
            return None

        texts = self._texts()
        digest = hashlib.sha1("\n".join(texts).encode("utf-8")).hexdigest()[:16]
        cache_key = f"{self._embedder.signature}:{digest}"
        try:
            cached = json.loads(self._cache_path.read_text(encoding="utf-8"))
            if cached.get("key") == cache_key and len(cached.get("vectors", [])) == len(texts):
                self._vectors = cached["vectors"]
                return self._vectors
        except (OSError, json.JSONDecodeError, KeyError):
            pass

        try:
            vectors = self._embedder.embed(texts)
        except Exception as exc:  # noqa: BLE001 - 任何失败都降级为关键词
            if not self._vector_warned:
                logger.warning("FAQ 向量化失败，降级为关键词匹配：%s", exc)
                self._vector_warned = True
            return None

        self._vectors = vectors
        try:
            self._cache_path.parent.mkdir(parents=True, exist_ok=True)
            self._cache_path.write_text(
                json.dumps({"key": cache_key, "vectors": vectors}, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:  # 缓存写不进去不影响检索
            pass
        return self._vectors

    # ---------- 检索 ----------
    def search(self, query: str) -> FaqHit | None:
        hits = self.search_topk(query, k=1)
        return hits[0] if hits else None

    def search_topk(
        self,
        query: str,
        *,
        raw: str | None = None,
        k: int = 3,
    ) -> list[FaqHit]:
        """取打分过阈值的候选，按分数降序返回前 k 条。

        `query` 可以是改写后的检索句（拼了上文），`raw` 是最新这句话——
        关键词命中只在 `raw` 上算，避免拼接进来的前文主题把关键词兜底带偏。
        """
        text = (query or "").strip()
        if len(text) < 2:
            return []
        keyword_source = (raw or query or "").strip()
        keyword_hits = [
            1 if any(kw in keyword_source for kw in item.keywords) else 0
            for item in self._items
        ]
        vectors = self._load_vectors()

        if vectors is None:
            # 纯关键词：命中即返回（离线兜底）
            return self._keyword_fallback(keyword_hits)

        try:
            query_vec = self._embed_query(text)
        except Exception as exc:  # noqa: BLE001
            logger.warning("查询向量化失败，降级为关键词匹配：%s", exc)
            return self._keyword_fallback(keyword_hits)

        scored = [
            (
                min(1.0, _cosine(query_vec, vec) + KEYWORD_BONUS * keyword_hits[i]),
                i,
            )
            for i, vec in enumerate(vectors)
        ]
        scored.sort(reverse=True)
        hits: list[FaqHit] = []
        for score, idx in scored[: max(k, 1)]:
            if score < self._threshold:
                break
            item = self._items[idx]
            hits.append(
                FaqHit(item.faq_id, item.question, item.answer, item.category, round(score, 4))
            )
        return hits

    def _embed_query(self, text: str) -> list[float]:
        """查询向量带 LRU：命中直接返回，不再走一次 HTTP。"""
        with self._cache_lock:
            cached = self._query_cache.get(text)
            if cached is not None:
                self._query_cache.move_to_end(text)
                return cached
        vector = self._embedder.embed([text])[0]
        with self._cache_lock:
            self._query_cache[text] = vector
            if len(self._query_cache) > QUERY_CACHE_SIZE:
                self._query_cache.popitem(last=False)
        return vector

    def _keyword_fallback(self, keyword_hits: list[int]) -> list[FaqHit]:
        """关键词兜底：只返回第一条命中，语义上不猜。"""
        best_idx = next((i for i, hit in enumerate(keyword_hits) if hit), None)
        if best_idx is None:
            return []
        item = self._items[best_idx]
        return [FaqHit(item.faq_id, item.question, item.answer, item.category, 1.0)]


__all__ = ["FaqItem", "LocalFaqIndex", "QwenEmbedder", "load_faq_items"]
