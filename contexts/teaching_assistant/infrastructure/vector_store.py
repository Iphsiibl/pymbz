"""本地嵌入式向量库（infrastructure 层）。

- 默认优先 Chroma（TA-05 定稿）：chromadb.PersistentClient 落盘，无独立服务；
  chromadb 未安装时 build_vector_store(auto) 回退到零依赖 JSON 向量库。
- 持久化目录默认在**仓库外**的用户目录（~/.pymbz/vector_store），满足数据/仓库分离；
  TA_VECTOR_DIR 可覆盖；首次运行会从仓库内旧目录 data/vector_store 自动迁移。
- 检索来源可切换（TA_MATERIAL_SOURCE）：
    file（默认）—— data/clean/*.md（PDF 转出的课件 Markdown，用户明确要求的链路）
    db          —— chapter.content_md / video.content_md（分工文档 D-15 的原始口径）
- 提供全量重建入口 rebuild() 与命令行
  `python -m contexts.teaching_assistant.infrastructure.vector_store`。
- 检索：余弦相似度 top-k，可配置 min_score / top_k（TA_TOP_K / TA_MIN_SCORE）。
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
from collections.abc import Sequence
from dataclasses import asdict, replace
from pathlib import Path

from sqlalchemy.orm import Session

from contexts.teaching_assistant.domain.chunking import Chunk, StrategyName, chunk_corpus
from contexts.teaching_assistant.infrastructure.qwen_embedding import QwenEmbedding, _load_dotenv

DEFAULT_VECTOR_SUBDIR = ".pymbz/vector_store"
LEGACY_INDEX = Path("data/vector_store/index.json")
DEFAULT_CLEAN_DIR = "data/clean"

logger = logging.getLogger(__name__)


def default_vector_dir() -> Path:
    """默认向量库目录：仓库外的用户目录（数据与代码仓库分离）。"""
    _load_dotenv()
    configured = os.getenv("TA_VECTOR_DIR")
    return Path(configured) if configured else Path.home() / DEFAULT_VECTOR_SUBDIR


class LocalVectorStore:
    """零依赖的嵌入式向量库：一个 index.json 存全部向量与块元数据。"""

    def __init__(self, persist_dir: str | Path | None = None,
                 embedder: QwenEmbedding | None = None):
        _load_dotenv()
        self.persist_dir = Path(persist_dir) if persist_dir else default_vector_dir()
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.index_file = self.persist_dir / "index.json"
        self.embedder = embedder or QwenEmbedding()
        self._index: dict = {"strategy": None, "model": None, "source": None, "items": []}

    def load(self) -> bool:
        if not self.index_file.exists():
            self._migrate_legacy()
        if not self.index_file.exists():
            return False
        self._index = json.loads(self.index_file.read_text(encoding="utf-8"))
        return bool(self._index.get("items"))

    def _migrate_legacy(self) -> bool:
        """默认目录首次运行时，从仓库内旧目录迁移索引，避免历史向量库丢失。"""
        try:
            if (self.persist_dir.resolve() == default_vector_dir().resolve()
                    and LEGACY_INDEX.exists()):
                self.persist_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(LEGACY_INDEX, self.index_file)
                return True
        except OSError:
            pass
        return False

    # ---------- 重建入口 ----------
    def rebuild_from_markdown(self, md_dir: str | Path, strategy: StrategyName,
                              chunk_size: int | None = None,
                              overlap: int | None = None) -> dict:
        """从 md 目录全量重建（PDF→md 链路，用户明确要求）。"""
        _load_dotenv()
        chunk_size, overlap = self._params(chunk_size, overlap)
        md_dir = Path(md_dir)
        docs = {p.stem: p.read_text(encoding="utf-8")
                for p in sorted(md_dir.glob("*.md"))}
        if not docs:
            raise RuntimeError(f"未在 {md_dir} 找到可切块的 md 文档")
        chunks = chunk_corpus(docs, strategy, chunk_size=chunk_size, overlap=overlap)
        return self._write_index(chunks, strategy, chunk_size, overlap, source="file")

    def rebuild_from_db(self, session: Session, strategy: StrategyName,
                        chunk_size: int | None = None,
                        overlap: int | None = None) -> dict:
        """从 chapter.content_md / video.content_md 全量重建（分工文档原始口径）。

        doc_id 直接用 chapter_id / video_id，因此溯源的 chapterId/videoId 精确。
        """
        from shared.infrastructure.db.models import Chapter, Video

        _load_dotenv()
        chunk_size, overlap = self._params(chunk_size, overlap)
        docs: dict[str, str] = {}
        titles: dict[str, str] = {}
        for row in session.query(Chapter).all():
            if row.content_md and row.content_md.strip():
                docs[row.chapter_id] = row.content_md
                titles[row.chapter_id] = row.title
        for row in session.query(Video).all():
            if row.content_md and row.content_md.strip():
                docs[row.video_id] = row.content_md
                titles[row.video_id] = row.title
        if not docs:
            raise RuntimeError("chapter/video.content_md 为空，请先导入课件 Markdown")

        chunks = chunk_corpus(docs, strategy, chunk_size=chunk_size, overlap=overlap)
        # chapterTitle 用库内章节/视频标题（契约口径）；anchor 保留 md 内标题行用于定位
        chunks = [
            replace(c, title=titles[c.doc_id]) if c.doc_id in titles else c
            for c in chunks
        ]
        return self._write_index(chunks, strategy, chunk_size, overlap, source="db")

    def rebuild(self, *, session: Session | None = None, md_dir: str | Path | None = None,
                strategy: StrategyName | None = None, chunk_size: int | None = None,
                overlap: int | None = None) -> dict:
        """统一重建入口：按 TA_MATERIAL_SOURCE 选择 file / db 来源。"""
        _load_dotenv()
        strategy = strategy or os.getenv("TA_CHUNK_STRATEGY", "paragraph")  # type: ignore[assignment]
        source = os.getenv("TA_MATERIAL_SOURCE", "file").strip().lower()
        if source == "db":
            if session is None:
                raise RuntimeError("TA_MATERIAL_SOURCE=db 时必须传入数据库 Session")
            return self.rebuild_from_db(session, strategy, chunk_size, overlap)  # type: ignore[arg-type]
        return self.rebuild_from_markdown(
            md_dir or os.getenv("TA_CLEAN_DIR", DEFAULT_CLEAN_DIR),
            strategy, chunk_size, overlap,  # type: ignore[arg-type]
        )

    @staticmethod
    def _params(chunk_size: int | None, overlap: int | None) -> tuple[int, int]:
        chunk_size = chunk_size or int(os.getenv("TA_CHUNK_SIZE", "500"))
        overlap = overlap if overlap is not None else int(os.getenv("TA_CHUNK_OVERLAP", "80"))
        return chunk_size, overlap

    def _write_index(self, chunks: list[Chunk], strategy: StrategyName,
                     chunk_size: int, overlap: int, source: str) -> dict:
        if not chunks:
            raise RuntimeError("切片结果为空，无法建库")
        vectors = self.embedder.embed([c.content for c in chunks])
        items = []
        for c, v in zip(chunks, vectors, strict=False):
            item = asdict(c)
            item["vector"] = v
            items.append(item)
        self._index = {
            "strategy": strategy,
            "model": self.embedder.model,
            "source": source,
            "chunk_size": chunk_size,
            "overlap": overlap,
            "count": len(items),
            "items": items,
        }
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.index_file.write_text(
            json.dumps(self._index, ensure_ascii=False), encoding="utf-8"
        )
        return {"count": len(items), "strategy": strategy, "source": source,
                "path": str(self.index_file)}

    # ---------- 检索 ----------
    def search(self, query_vector: Sequence[float], *, top_k: int = 5,
               min_score: float = 0.0) -> list[dict]:
        """余弦相似度检索，返回 [{chunk, score}, ...]，按得分降序。"""
        if top_k <= 0:  # 边界：非正 top_k 不返回任何结果（与 Chroma 后端一致）
            return []
        scored = []
        for item in self._index.get("items", []):
            score = QwenEmbedding.cosine(query_vector, item["vector"])
            if score >= min_score:
                chunk = {
                    k: item[k]
                    for k in ("chunk_id", "doc_id", "title", "anchor", "content", "strategy")
                }
                scored.append({"chunk": chunk, "score": score})
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    @property
    def count(self) -> int:
        return len(self._index.get("items", []))


def _build_embedder():
    """CLI 专用：按 TA_EMBEDDING_BACKEND 选择云端/本地 Embedding。"""
    _load_dotenv()
    if (os.getenv("TA_EMBEDDING_BACKEND") or "qwen").strip().lower() == "local":
        from contexts.teaching_assistant.infrastructure.local_embedding import LocalEmbedding
        return LocalEmbedding()
    return QwenEmbedding()


def build_vector_store(persist_dir: str | Path | None = None,
                       embedder=None, *, backend: str | None = None) -> LocalVectorStore:
    """向量库工厂：auto/chroma 优先 Chroma，缺依赖时 auto 回退 JSON。

    backend=json 强制零依赖兜底；backend=chroma 强制 Chroma（缺依赖直接报错，
    防止线上误以为用了 Chroma）。后端切换必须重建向量库。
    """
    _load_dotenv()
    backend = (backend or os.getenv("TA_VECTOR_BACKEND") or "auto").strip().lower()
    if backend in ("auto", "chroma"):
        try:
            from contexts.teaching_assistant.infrastructure.chroma_vector_store import (
                ChromaVectorStore,
            )
            return ChromaVectorStore(persist_dir=persist_dir, embedder=embedder)
        except ImportError as exc:
            if backend == "chroma":
                raise RuntimeError(
                    "TA_VECTOR_BACKEND=chroma 需要 chromadb 依赖；"
                    "请联系组长在 requirements.txt 加入 chromadb 后重试。"
                ) from exc
            logger.warning("chromadb 未安装，向量库回退零依赖 JSON 实现")
    return LocalVectorStore(persist_dir=persist_dir, embedder=embedder)


def main(argv: list[str] | None = None) -> int:
    """全量重建命令行入口（种子数据/课件更新后执行）。"""
    parser = argparse.ArgumentParser(description="智能助教向量库全量重建")
    parser.add_argument("--source", choices=["file", "db"], help="覆盖 TA_MATERIAL_SOURCE")
    parser.add_argument("--md-dir", help="覆盖 TA_CLEAN_DIR（file 来源）")
    parser.add_argument("--strategy", help="覆盖 TA_CHUNK_STRATEGY")
    parser.add_argument("--backend", choices=["auto", "chroma", "json"], help="向量库后端")
    parser.add_argument("--persist-dir", help="覆盖 TA_VECTOR_DIR")
    args = parser.parse_args(argv)

    _load_dotenv()
    if args.source:
        os.environ["TA_MATERIAL_SOURCE"] = args.source
    store = build_vector_store(persist_dir=args.persist_dir,
                               embedder=_build_embedder(), backend=args.backend)
    session = None
    if (args.source or os.getenv("TA_MATERIAL_SOURCE", "file")).strip().lower() == "db":
        from shared.infrastructure.db.session import SessionLocal
        session = SessionLocal()
    try:
        info = store.rebuild(session=session, md_dir=args.md_dir, strategy=args.strategy)
    finally:
        if session is not None:
            session.close()
    print(json.dumps(info, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
