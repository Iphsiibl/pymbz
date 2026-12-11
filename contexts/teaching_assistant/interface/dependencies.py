"""interface 层依赖装配：把端口接到具体实现，组装 AskService。"""
from __future__ import annotations

import os
from functools import lru_cache

from fastapi import Depends
from sqlalchemy.orm import Session

from contexts.teaching_assistant.application.ask_service import AskService
from contexts.teaching_assistant.infrastructure.explanation import LLMExplanation
from contexts.teaching_assistant.infrastructure.qwen_embedding import QwenEmbedding, _load_dotenv
from contexts.teaching_assistant.infrastructure.repositories import SqlConversationRepository
from contexts.teaching_assistant.infrastructure.retrieval import VectorRetrieval
from contexts.teaching_assistant.infrastructure.vector_store import LocalVectorStore
from shared.infrastructure.db.session import get_session
from shared.infrastructure.llm.factory import get_llm


@lru_cache(maxsize=1)
def _shared_embedder():
    """Embedding 实例全局复用（模型/连接初始化一次）。

    TA_EMBEDDING_BACKEND=qwen（默认，云端，项目上云口径）
                        =local（本地 CPU 模型，TA-02 原标准）
    注意：切换后端后向量空间不同，必须用同一后端重建向量库。
    """
    _load_dotenv()
    backend = (os.getenv("TA_EMBEDDING_BACKEND") or "qwen").strip().lower()
    if backend == "local":
        from contexts.teaching_assistant.infrastructure.local_embedding import get_local_embedder
        return get_local_embedder()
    return QwenEmbedding()


@lru_cache(maxsize=1)
def _shared_retrieval() -> VectorRetrieval:
    _load_dotenv()
    store = LocalVectorStore(persist_dir=os.getenv("TA_VECTOR_DIR") or None,
                             embedder=_shared_embedder())
    if not store.load():
        raise RuntimeError("向量库尚未构建，请先执行 rebuild 入向量库")
    return VectorRetrieval(store)


@lru_cache(maxsize=1)
def _shared_explainer() -> LLMExplanation:
    return LLMExplanation(get_llm())


def get_ask_service(session: Session = Depends(get_session)) -> AskService:
    return AskService(
        embedder=_shared_embedder(),
        retrieval=_shared_retrieval(),
        explainer=_shared_explainer(),
        repository=SqlConversationRepository(session),
    )
