"""学情分析应用服务（用例编排，LA-06 ~ LA-08 + 对话式诊断追问）。

只依赖 domain 层（值对象、纯规则与端口），不 import infrastructure（依赖倒置）。
严格遵循「统计确定性，归因与诊断解释用 LLM，异常自动降级兜底」原则。
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor

from contexts.learning_analytics.domain.models import (
    AnalyticsBreakdown,
    AnalyticsChatContext,
    AnalyticsChatReply,
    ChapterDiagnosisEvidence,
    DimensionStats,
    StudentAnalytics,
    StudentLearningData,
    StudentProfile,
    TrendPoint,
    WeakPoint,
    WeakPointCandidate,
)
from contexts.learning_analytics.domain.ports import (
    AdviceGeneratorPort,
    AnalyticsChatPort,
    AnalyticsRepositoryPort,
    ConversationMemoryPort,
)
from contexts.learning_analytics.domain.rules import (
    DEFAULT_QUICK_QUESTIONS,
    aggregate_mastery_trend,
    build_chapter_diagnosis_evidence,
    build_dimension_stats,
    build_fallback_advice,
    build_fallback_chat_reply,
    build_student_profile,
    collect_unwatched_videos,
    filter_answers_by_session_type,
    select_weak_points,
)
from shared.common.enums import SessionType

logger = logging.getLogger(__name__)


class LearningAnalyticsService:
    """学情分析用例编排：画像查询、掌握度趋势、薄弱点归因与对话式诊断追问。"""

    def __init__(
        self,
        repository: AnalyticsRepositoryPort,
        advice_generator: AdviceGeneratorPort,
        chat_agent: AnalyticsChatPort | None = None,
        chat_memory: ConversationMemoryPort | None = None,
        *,
        max_diagnosis_workers: int = 3,
    ) -> None:
        self._repository = repository
        self._advice_generator = advice_generator
        self._chat_agent = chat_agent
        self._chat_memory = chat_memory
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
        return self._assemble_analytics(data)

    def chat_with_agent(
        self,
        student_id: str,
        *,
        message: str | None = None,
        conversation_id: str | None = None,
        include_analytics: bool = False,
    ) -> AnalyticsChatReply:
        """学情对话与综合诊断入口（POST /api/v1/analytics/agent）。

        - message 为空时自动生成首屏整体学习诊断与复习建议；
        - message 非空时结合实时学情数据与多轮会话记忆回答追问；
        - LLM 异常或返回空串时无缝回退确定性兜底回复，绝不抛异常。
        """
        data = self._repository.get_student_learning_data(student_id)
        analytics = self._assemble_analytics(data)
        unwatched = tuple(collect_unwatched_videos(data))
        cleaned_message = (message or "").strip() or None
        cleaned_conv_id = (conversation_id or "").strip() or None

        history = (
            tuple(self._chat_memory.get_history(cleaned_conv_id))
            if (cleaned_conv_id and self._chat_memory is not None)
            else ()
        )
        context = AnalyticsChatContext(
            student_id=data.student_id,
            analytics=analytics,
            unwatched_videos=unwatched,
            message=cleaned_message,
            history=history,
        )

        reply_text, generated_by = self._resolve_chat_reply(context)

        if cleaned_conv_id and self._chat_memory is not None:
            self._chat_memory.append_turn(
                cleaned_conv_id,
                user_message=cleaned_message or "生成整体学习诊断建议",
                assistant_reply=reply_text,
            )

        return AnalyticsChatReply(
            student_id=data.student_id,
            reply=reply_text,
            generated_by=generated_by,
            conversation_id=cleaned_conv_id,
            quick_questions=DEFAULT_QUICK_QUESTIONS,
            analytics=analytics if include_analytics else None,
        )

    def _assemble_analytics(self, data: StudentLearningData) -> StudentAnalytics:
        profile = build_student_profile(data)
        trend = tuple(aggregate_mastery_trend(data.answer_records, data.chapter_titles))
        weak_points = tuple(self._build_weak_points(data, trend))
        advice_map = {wp.chapter_id: wp.advice for wp in weak_points}

        practice_answers = filter_answers_by_session_type(
            data.answer_records, SessionType.PRACTICE
        )
        exam_answers = filter_answers_by_session_type(
            data.answer_records, SessionType.CHAPTER_EXAM
        )
        overall_graded = [a for a in data.answer_records if a.is_correct is not None]
        overall_stats = DimensionStats(
            answered_count=len(overall_graded),
            correct_count=sum(1 for a in overall_graded if a.is_correct),
            accuracy=profile.overall_accuracy,
            subjective_avg_score=profile.subjective_avg_score,
            trend=trend,
            weak_points=weak_points,
        )
        breakdown = AnalyticsBreakdown(
            practice=build_dimension_stats(
                practice_answers, data.chapter_titles, advice_map=advice_map
            ),
            exam=build_dimension_stats(
                exam_answers, data.chapter_titles, advice_map=advice_map
            ),
            overall=overall_stats,
        )
        return StudentAnalytics(
            student_id=data.student_id,
            profile=profile,
            trend=trend,
            weak_points=weak_points,
            breakdown=breakdown,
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

    def _resolve_chat_reply(self, context: AnalyticsChatContext) -> tuple[str, str]:
        if self._chat_agent is None:
            return build_fallback_chat_reply(context), "fallback"

        try:
            raw_reply = self._chat_agent.reply(context)
        except Exception:
            logger.warning(
                "学情对话 Agent 执行失败，回退确定性兜底回复: student_id=%s",
                context.student_id,
                exc_info=True,
            )
            return build_fallback_chat_reply(context), "fallback"

        cleaned = raw_reply.strip()
        if not cleaned:
            return build_fallback_chat_reply(context), "fallback"
        return cleaned, "agent"


__all__ = ["LearningAnalyticsService"]
