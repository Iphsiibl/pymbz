"""RetrievalPort 的向量库适配器（infrastructure 层）。"""
from __future__ import annotations

from collections.abc import Sequence

from contexts.teaching_assistant.domain.models import RetrievalHit
from contexts.teaching_assistant.domain.ports import RetrievalPort
from contexts.teaching_assistant.infrastructure.vector_store import LocalVectorStore


class VectorRetrieval(RetrievalPort):
    def __init__(self, store: LocalVectorStore):
        self.store = store

    def search(self, query_vector: Sequence[float], *, top_k: int,
               min_score: float) -> list[RetrievalHit]:
        rows = self.store.search(query_vector, top_k=top_k, min_score=min_score)
        return [
            RetrievalHit(
                chunk_id=r["chunk"]["chunk_id"],
                doc_id=r["chunk"]["doc_id"],
                title=r["chunk"]["title"],
                anchor=r["chunk"]["anchor"],
                content=r["chunk"]["content"],
                score=r["score"],
                strategy=r["chunk"].get("strategy", ""),
            )
            for r in rows
        ]
