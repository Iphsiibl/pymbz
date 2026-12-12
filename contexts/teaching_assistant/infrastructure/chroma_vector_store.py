"""Chroma 嵌入式向量库适配器（infrastructure 层）。

TA-05 指定「本地嵌入式向量库（Chroma，已定稿）」。本模块用 chromadb 的
PersistentClient 把课件切片与向量落在 TA_VECTOR_DIR（默认仓库外），
提供与 LocalVectorStore 相同的 rebuild/load/search/count 接口。

依赖说明：chromadb 是可选运行时依赖。未安装时 build_vector_store(auto) 会
回退到零依赖 JSON 向量库；显式 TA_VECTOR_BACKEND=chroma 则直接报缺少依赖，
避免生产环境「以为用了 Chroma、实际用了兜底」。
"""
from __future__ import annotations

import logging
import os
from collections.abc import Sequence
from pathlib import Path

from contexts.teaching_assistant.domain.chunking import Chunk, StrategyName
from contexts.teaching_assistant.infrastructure.vector_store import LocalVectorStore

logger = logging.getLogger(__name__)


class ChromaVectorStore(LocalVectorStore):
    """Chroma PersistentClient 实现；继承 LocalVectorStore 复用切片/重建入口。"""

    backend = "chroma"

    def __init__(self, persist_dir: str | Path | None = None,
                 embedder=None, *, client=None, collection_name: str | None = None):
        super().__init__(persist_dir=persist_dir, embedder=embedder)
        self.collection_name = collection_name or os.getenv(
            "TA_CHROMA_COLLECTION", "teaching_chunks",
        )
        self._client = client or self._build_client()
        self.collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def _build_client(self):
        """懒加载 chromadb；构造失败时给出可执行的修复提示。"""
        try:
            import chromadb
        except ImportError as exc:
            raise ImportError(
                "TA_VECTOR_BACKEND=chroma 需要 chromadb 依赖，"
                "请联系组长在 requirements.txt 加入 chromadb 后重试；"
                "临时联调可设 TA_VECTOR_BACKEND=json 使用零依赖兜底向量库。"
            ) from exc
        return chromadb.PersistentClient(path=str(self.persist_dir))

    def load(self) -> bool:
        """Chroma 集合随目录持久化；有数据即可直接服务检索。"""
        return self.count > 0

    @property
    def count(self) -> int:
        return int(self.collection.count())

    def _write_index(self, chunks: list[Chunk], strategy: StrategyName,
                     chunk_size: int, overlap: int, source: str) -> dict:
        """全量覆盖写入：先清空 collection，再批量 add（课件更新后重建）。"""
        if not chunks:
            raise RuntimeError("切片结果为空，无法建库")
        vectors = self.embedder.embed([c.content for c in chunks])
        old_ids = list((self.collection.get() or {}).get("ids") or [])
        if old_ids:
            self.collection.delete(ids=old_ids)

        ids: list[str] = []
        metadatas: list[dict] = []
        documents: list[str] = []
        for chunk in chunks:
            ids.append(chunk.chunk_id)
            metadatas.append({
                "chunk_id": chunk.chunk_id,
                "doc_id": chunk.doc_id,
                "title": chunk.title,
                "anchor": chunk.anchor,
                "content": chunk.content,
                "strategy": chunk.strategy,
            })
            documents.append(chunk.content)
        self.collection.add(
            ids=ids,
            embeddings=[list(vector) for vector in vectors],
            metadatas=metadatas,
            documents=documents,
        )

        # 保留一份内存索引摘要，便于 debug；真正数据只存 Chroma。
        self._index = {
            "strategy": strategy,
            "model": getattr(self.embedder, "model", "unknown"),
            "source": source,
            "chunk_size": chunk_size,
            "overlap": overlap,
            "count": len(ids),
            "items": [],
        }
        return {
            "count": len(ids),
            "strategy": strategy,
            "source": source,
            "backend": self.backend,
            "path": str(self.persist_dir),
        }

    def search(self, query_vector: Sequence[float], *, top_k: int = 5,
               min_score: float = 0.0) -> list[dict]:
        """Chroma 余弦距离 → 相似度；按 min_score 过滤、top_k 截断。"""
        total = self.count
        if total == 0 or top_k <= 0:
            return []
        result = self.collection.query(
            query_embeddings=[list(query_vector)],
            n_results=min(top_k, total),
            include=["metadatas", "distances"],
        )
        ids = (result.get("ids") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]

        rows: list[dict] = []
        for chunk_id, meta, distance in zip(ids, metadatas, distances, strict=False):
            score = 1.0 - float(distance)
            if score < min_score:
                continue
            meta = dict(meta or {})
            rows.append({
                "chunk": {
                    "chunk_id": meta.get("chunk_id", chunk_id),
                    "doc_id": meta.get("doc_id", ""),
                    "title": meta.get("title", ""),
                    "anchor": meta.get("anchor", ""),
                    "content": meta.get("content", ""),
                    "strategy": meta.get("strategy", ""),
                },
                "score": score,
            })
        rows.sort(key=lambda x: x["score"], reverse=True)
        return rows[:top_k]
