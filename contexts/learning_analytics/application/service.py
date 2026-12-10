"""学情分析应用服务（用例编排，LA-06 ~ LA-08）。

只依赖 domain 层（值对象、纯规则与端口），不 import infrastructure（依赖倒置）。
严格遵循 §8.5.2 分工：统计确定性，归因解释用 LLM（并发执行 + 单章故障隔离兜底）。
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor

from contexts.learning_analytics.domain.models import (
    ChapterDiagnosisEvidence,
    StudentAnalytics,
    StudentLearningData,
    StudentProfile,
    TrendPoint,
    WeakPoint,
    WeakPointCandidate,
)
from contexts.learning_analytics.domain.ports import (
    AdviceGeneratorPort,
    AnalyticsRepositoryPort,
)
from contexts.learning_analytics.domain.rules import (
    aggregate_mastery_trend,
    build_chapter_diagnosis_evidence,
    build_fallback_advice,
    build_student_profile,
    select_weak_points,
)

logger = logging.getLogger(__name__)


class LearningAnalyticsService:
    """学情分析用例编排：画像查询、掌握度趋势、薄弱点归因与完整看板聚合。"""

    def __init__(
        self,
        repository: AnalyticsRepositoryPort,
        advice_generator: AdviceGeneratorPort,
        *,
        max_diagnosis_workers: int = 3,
    ) -> None:
        self._repository = repository
        self._advice_generator = advice_generator
        self._max_diagnosis_workers = max(1, max_diagnosis_workers)

    def get_profile(self, student_id: str) -> StudentProfile:
        """LA-06：查询学生学习画像（FR-022）。"""
        data = self._repository.get_student_learning_data(student_id)
        return build_student_profile(data)

    def get_trend(self, student_id: str) -> list[TrendPoint]:
        """LA-07：查询分章节掌握度趋势（FR-023）。"""
        data = self._repository.get_student_learning_data(student_id)
        return aggregate_mastery_trend(data.answer_records, data.chapter_titles)

    def get_weak_points(self, student_id: str) -> list[WeakPoint]:
        """LA-08：查询薄弱点并并发调用归因诊断 Agent（失败自动兜底，不抛异常，FR-024）。"""
        data = self._repository.get_student_learning_data(student_id)
        trend = aggregate_mastery_trend(data.answer_records, data.chapter_titles)
        return self._build_weak_points(data, trend)

    def get_student_analytics(self, student_id: str) -> StudentAnalytics:
        """一次性聚合学生完整学情看板（只读取一次仓储，对齐 API 契约 §2.5）。"""
        data = self._repository.get_student_learning_data(student_id)
        profile = build_student_profile(data)
        trend = tuple(aggregate_mastery_trend(data.answer_records, data.chapter_titles))
        weak_points = tuple(self._build_weak_points(data, trend))
        return StudentAnalytics(
            student_id=data.student_id,
            profile=profile,
            trend=trend,
            weak_points=weak_points,
        )

    def _build_weak_points(
        self,
        data: StudentLearningData,
        trend: Sequence[TrendPoint],
    ) -> list[WeakPoint]:
        candidates = select_weak_points(data.answer_records, data.chapter_titles)
        if not candidates:
            return []

        pairs = [
            (candidate, build_chapter_diagnosis_evidence(data, candidate, trend))
            for candidate in candidates
        ]

        if len(pairs) == 1 or self._max_diagnosis_workers == 1:
            return [self._diagnose_one(candidate, evidence) for candidate, evidence in pairs]

        workers = min(self._max_diagnosis_workers, len(pairs))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            return list(executor.map(lambda item: self._diagnose_one(item[0], item[1]), pairs))

    def _diagnose_one(
        self,
        candidate: WeakPointCandidate,
        evidence: ChapterDiagnosisEvidence,
    ) -> WeakPoint:
        return WeakPoint(
            chapter_id=candidate.chapter_id,
            chapter_title=candidate.chapter_title,
            accuracy=candidate.accuracy,
            advice=self._resolve_advice(candidate, evidence),
        )

    def _resolve_advice(
        self,
        candidate: WeakPointCandidate,
        evidence: ChapterDiagnosisEvidence,
    ) -> str:
        try:
            raw_advice = self._advice_generator.generate_weak_point_advice(
                candidate,
                evidence=evidence,
            )
        except Exception:
            logger.warning(
                "薄弱点归因诊断失败，回退确定性兜底话术: chapter_id=%s",
                candidate.chapter_id,
                exc_info=True,
            )
            return build_fallback_advice(candidate.chapter_title, candidate.accuracy)

        cleaned = raw_advice.strip()
        if not cleaned:
            return build_fallback_advice(candidate.chapter_title, candidate.accuracy)
        return cleaned


__all__ = ["LearningAnalyticsService"]
