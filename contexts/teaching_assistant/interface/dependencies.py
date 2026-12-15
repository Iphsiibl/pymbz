"""interface 层依赖装配：把端口接到具体实现，组装 AskService。"""
from __future__ import annotations

import logging
import os
from functools import lru_cache

from fastapi import Depends
from sqlalchemy.orm import Session

from contexts.teaching_assistant.application.ask_service import AskService
from contexts.teaching_assistant.infrastructure.explanation import LLMExplanation
from contexts.teaching_assistant.infrastructure.qwen_embedding import QwenEmbedding, _load_dotenv
from contexts.teaching_assistant.infrastructure.repositories import SqlConversationRepository
from contexts.teaching_assistant.infrastructure.retrieval import VectorRetrieval
from contexts.teaching_assistant.infrastructure.vector_store import build_vector_store
from shared.infrastructure.db.session import get_session
from shared.infrastructure.llm.factory import get_llm

logger = logging.getLogger(__name__)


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
    store = build_vector_store(persist_dir=os.getenv("TA_VECTOR_DIR") or None,
                               embedder=_shared_embedder())
    if not store.load():
        raise RuntimeError("向量库尚未构建，请先执行 rebuild 入向量库")
    return VectorRetrieval(store)


@lru_cache(maxsize=1)
def _shared_explainer() -> LLMExplanation:
    """讲解侧默认用真实 Qwen chat 做总结改写；TA_LLM_PROVIDER=fake 可切回
    FakeLLMAdapter（单测/CI 确定性）。凭据只从环境读取，不进代码与仓库。
    """
    _load_dotenv()
    provider = (os.getenv("TA_LLM_PROVIDER") or "real").strip().lower()
    if provider in ("fake", "test", "off"):
        return LLMExplanation(get_llm())
    base_url = (os.getenv("QWEN_BASE_URL") or os.getenv("LLM_BASE_URL") or "").rstrip("/")
    api_key = os.getenv("QWEN_API_KEY") or os.getenv("LLM_API_KEY") or ""
    model = (os.getenv("QWEN_CHAT_MODEL") or os.getenv("LLM_MODEL") or "qwen-plus").strip()
    if not base_url or not api_key:
        logger.warning("真实 LLM 配置缺失，讲解侧回落 FakeLLMAdapter")
        return LLMExplanation(get_llm())
    from shared.infrastructure.llm.openai_compat_adapter import OpenAICompatAdapter
    return LLMExplanation(OpenAICompatAdapter(
        base_url=base_url, api_key=api_key, model=model,
        timeout=float(os.getenv("TA_LLM_TIMEOUT", "60")),
    ))


def get_ask_service(session: Session = Depends(get_session)) -> AskService:
    repo = SqlConversationRepository(session)
    return AskService(
        embedder=_shared_embedder(),
        retrieval=_shared_retrieval(),
        explainer=_shared_explainer(),
        repository=repo,
        query_repo=repo,
    )


def get_conversation_repository(
    session: Session = Depends(get_session),
) -> SqlConversationRepository:
    """会话列表/详情查询用的仓储（与答疑共用同一 Session 依赖）。"""
    return SqlConversationRepository(session)
