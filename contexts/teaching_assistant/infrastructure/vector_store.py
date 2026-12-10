"""本地嵌入式向量库（infrastructure 层）。

- 用 JSON 持久化"块 + 向量"，无新增依赖、无独立服务，随应用上云部署。
- 持久化目录可配置（环境变量 TA_VECTOR_DIR，默认仓库外的 data/vector_store，进 .gitignore）。
- 提供全量重建入口 rebuild_from_markdown(...)。
- 检索：余弦相似度 top-k，可配置 min_score / top_k。
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path
from typing import Sequence

from contexts.teaching_assistant.domain.chunking import Chunk, StrategyName, chunk_corpus
from contexts.teaching_assistant.infrastructure.qwen_embedding import QwenEmbedding, _load_dotenv


class LocalVectorStore:
    """零依赖的嵌入式向量库：一个 manifest.json 存全部向量与块元数据。"""

    def __init__(self, persist_dir: str | Path | None = None, embedder: QwenEmbedding | None = None):
        _load_dotenv()
        self.persist_dir = Path(
            persist_dir or os.getenv("TA_VECTOR_DIR", "data/vector_store")
        )
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.index_file = self.persist_dir / "index.json"
        self.embedder = embedder or QwenEmbedding()
        self._index: dict = {"strategy": None, "model": None, "items": []}

    def load(self) -> bool:
        if not self.index_file.exists():
            return False
        self._index = json.loads(self.index_file.read_text(encoding="utf-8"))
        return bool(self._index.get("items"))

    def rebuild_from_markdown(self, md_dir: str | Path, strategy: StrategyName,
                              chunk_size: int | None = None,
                              overlap: int | None = None) -> dict:
        """从 md 目录全量重建向量库（种子/课件更新后的重建入口）。"""
        _load_dotenv()
        chunk_size = chunk_size or int(os.getenv("TA_CHUNK_SIZE", "500"))
        overlap = overlap if overlap is not None else int(os.getenv("TA_CHUNK_OVERLAP", "80"))

        md_dir = Path(md_dir)
        docs = {p.stem: p.read_text(encoding="utf-8")
                for p in sorted(md_dir.glob("*.md"))}
        chunks = chunk_corpus(docs, strategy, chunk_size=chunk_size, overlap=overlap)
        if not chunks:
            raise RuntimeError(f"未在 {md_dir} 找到可切块的 md 文档")

        vectors = self.embedder.embed([c.content for c in chunks])
        items = []
        for c, v in zip(chunks, vectors):
            item = asdict(c)
            item["vector"] = v
            items.append(item)

        self._index = {
            "strategy": strategy,
            "model": self.embedder.model,
            "chunk_size": chunk_size,
            "overlap": overlap,
            "count": len(items),
            "items": items,
        }
        self.index_file.write_text(
            json.dumps(self._index, ensure_ascii=False), encoding="utf-8"
        )
        return {"count": len(items), "strategy": strategy, "path": str(self.index_file)}

    def search(self, query_vector: Sequence[float], *, top_k: int = 5,
               min_score: float = 0.0) -> list[dict]:
        """余弦相似度检索，返回 [{chunk, score}, ...]，按得分降序。"""
        scored = []
        for item in self._index.get("items", []):
            score = QwenEmbedding.cosine(query_vector, item["vector"])
            if score >= min_score:
                chunk = {k: item[k] for k in ("chunk_id", "doc_id", "title", "anchor", "content", "strategy")}
                scored.append({"chunk": chunk, "score": score})
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    @property
    def count(self) -> int:
        return len(self._index.get("items", []))
