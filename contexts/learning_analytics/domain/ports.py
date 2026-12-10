"""学情分析领域端口定义（Ports & Adapters 依赖倒置）。

本模块只定义 Protocol，不包含数据库、缓存或 LLM 具体实现。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from contexts.learning_analytics.domain.models import (
    ChapterDiagnosisEvidence,
    StudentLearningData,
    WeakPointCandidate,
)


@runtime_checkable
class AnalyticsRepositoryPort(Protocol):
    """学情分析只读数据查询端口（由 infrastructure 层基于共享表模型实现）。"""

    def get_student_learning_data(self, student_id: str) -> StudentLearningData:
        """读取指定学生的视频进度、视频目录、作答记录与章节标题（只读，不写库）。"""
        ...


@runtime_checkable
class AdviceGeneratorPort(Protocol):
    """薄弱点归因建议生成端口（由 infrastructure 层基于 LLMPort 实现）。"""

    def generate_weak_point_advice(
        self,
        candidate: WeakPointCandidate,
        *,
        evidence: ChapterDiagnosisEvidence | None = None,
    ) -> str:
        """为单个薄弱章节生成一句话归因与改进建议（FR-024）。"""
        ...


__all__ = [
    "AdviceGeneratorPort",
    "AnalyticsRepositoryPort",
]
