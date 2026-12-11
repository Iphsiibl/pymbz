"""学情分析 FastAPI 依赖注入组装（LA-10 + 对话诊断 Agent 装配）。"""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.orm import Session

from contexts.learning_analytics.application.service import LearningAnalyticsService
from contexts.learning_analytics.infrastructure.cache import FingerprintCache
from contexts.learning_analytics.infrastructure.chat_agent import LearningAnalyticsChatAgent
from contexts.learning_analytics.infrastructure.diagnosis_agent import WeakPointDiagnosisAgent
from contexts.learning_analytics.infrastructure.memory_adapter import SharedMemoryAdapter
from contexts.learning_analytics.infrastructure.repository import SqlAlchemyAnalyticsRepository
from shared.infrastructure.db import get_session
from shared.infrastructure.llm import LLMPort, get_llm
from shared.infrastructure.memory import InMemoryMemory

_diagnosis_cache: FingerprintCache[str] = FingerprintCache(maxsize=256, ttl_seconds=600.0)
_chat_cache: FingerprintCache[str] = FingerprintCache(maxsize=256, ttl_seconds=300.0)
_chat_memory: InMemoryMemory = InMemoryMemory()


def clear_analytics_caches() -> None:
    """清空学情分析缓存与运行期对话记忆（测试隔离用）。"""
    global _chat_memory
    _diagnosis_cache.clear()
    _chat_cache.clear()
    _chat_memory = InMemoryMemory()


def get_analytics_service(
    session: Session = Depends(get_session),
    llm: LLMPort = Depends(get_llm),
) -> LearningAnalyticsService:
    """组装学情分析服务（只读仓储 + 薄弱点归因 Agent + 对话诊断 Agent + 会话记忆）。"""
    repository = SqlAlchemyAnalyticsRepository(session)
    diagnosis_agent = WeakPointDiagnosisAgent(llm, cache=_diagnosis_cache)
    chat_agent = LearningAnalyticsChatAgent(llm, cache=_chat_cache)
    chat_memory = SharedMemoryAdapter(_chat_memory)
    return LearningAnalyticsService(
        repository=repository,
        advice_generator=diagnosis_agent,
        chat_agent=chat_agent,
        chat_memory=chat_memory,
    )


__all__ = ["clear_analytics_caches", "get_analytics_service"]
