"""学情分析 FastAPI 依赖注入组装（LA-10）。"""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.orm import Session

from contexts.learning_analytics.application.service import LearningAnalyticsService
from contexts.learning_analytics.infrastructure.cache import FingerprintCache
from contexts.learning_analytics.infrastructure.diagnosis_agent import WeakPointDiagnosisAgent
from contexts.learning_analytics.infrastructure.repository import SqlAlchemyAnalyticsRepository
from shared.infrastructure.db import get_session
from shared.infrastructure.llm import LLMPort, get_llm

_diagnosis_cache: FingerprintCache[str] = FingerprintCache(maxsize=256, ttl_seconds=600.0)


def clear_analytics_caches() -> None:
    """清空薄弱点归因诊断的内存指纹缓存（测试隔离用）。"""
    _diagnosis_cache.clear()


def get_analytics_service(
    session: Session = Depends(get_session),
    llm: LLMPort = Depends(get_llm),
) -> LearningAnalyticsService:
    """组装学情分析服务（只读仓储 + 薄弱点深度归因诊断 Agent）。"""
    repository = SqlAlchemyAnalyticsRepository(session)
    diagnosis_agent = WeakPointDiagnosisAgent(llm, cache=_diagnosis_cache)
    return LearningAnalyticsService(
        repository=repository,
        advice_generator=diagnosis_agent,
    )


__all__ = ["clear_analytics_caches", "get_analytics_service"]
