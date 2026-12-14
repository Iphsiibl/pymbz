"""学情分析 REST 请求/响应模型与领域对象映射（LA-10 + 对话诊断接口）。

主看板字段严格对齐 docs/契约/API契约.md §2.5（camelCase，时间输出带 +08:00 偏移）。
"""

from __future__ import annotations

from pydantic import BaseModel

from contexts.learning_analytics.domain.models import (
    AnalyticsBreakdown,
    AnalyticsChatReply,
    DimensionStats,
    StudentAnalytics,
)
from shared.common.util.date_util import iso, to_cn


class StudentProfileResponse(BaseModel):
    purchasedCourseCount: int
    completedVideoCount: int
    totalVideoCount: int
    practiceAccuracy: float | None = None
    examAccuracy: float | None = None
    overallAccuracy: float | None
    subjectiveAvgScore: float | None
    lastActiveAt: str | None


class TrendPointResponse(BaseModel):
    chapterId: str
    chapterTitle: str
    date: str
    accuracy: float


class WeakPointResponse(BaseModel):
    chapterId: str
    chapterTitle: str
    accuracy: float
    advice: str


class DimensionStatsResponse(BaseModel):
    answeredCount: int
    correctCount: int
    accuracy: float | None
    subjectiveAvgScore: float | None
    trend: list[TrendPointResponse]
    weakPoints: list[WeakPointResponse]


class AnalyticsBreakdownResponse(BaseModel):
    practice: DimensionStatsResponse
    exam: DimensionStatsResponse
    overall: DimensionStatsResponse


class StudentAnalyticsResponse(BaseModel):
    studentId: str
    profile: StudentProfileResponse
    trend: list[TrendPointResponse]
    weakPoints: list[WeakPointResponse]
    breakdown: AnalyticsBreakdownResponse | None = None


class AnalyticsAgentRequest(BaseModel):
    studentId: str
    message: str | None = None
    conversationId: str | None = None
    includeAnalytics: bool = False


class AnalyticsAgentResponse(BaseModel):
    studentId: str
    conversationId: str | None
    reply: str
    generatedBy: str
    quickQuestions: list[str]
    analytics: StudentAnalyticsResponse | None = None


def _to_dimension_stats_response(stats: DimensionStats) -> DimensionStatsResponse:
    return DimensionStatsResponse(
        answeredCount=stats.answered_count,
        correctCount=stats.correct_count,
        accuracy=stats.accuracy,
        subjectiveAvgScore=stats.subjective_avg_score,
        trend=[
            TrendPointResponse(
                chapterId=point.chapter_id,
                chapterTitle=point.chapter_title,
                date=point.date,
                accuracy=point.accuracy,
            )
            for point in stats.trend
        ],
        weakPoints=[
            WeakPointResponse(
                chapterId=item.chapter_id,
                chapterTitle=item.chapter_title,
                accuracy=item.accuracy,
                advice=item.advice,
            )
            for item in stats.weak_points
        ],
    )


def _to_breakdown_response(breakdown: AnalyticsBreakdown) -> AnalyticsBreakdownResponse:
    return AnalyticsBreakdownResponse(
        practice=_to_dimension_stats_response(breakdown.practice),
        exam=_to_dimension_stats_response(breakdown.exam),
        overall=_to_dimension_stats_response(breakdown.overall),
    )


def to_analytics_response(analytics: StudentAnalytics) -> StudentAnalyticsResponse:
    """将领域对象转换为 API 响应体（时间输出带 +08:00 偏移）。"""
    profile = analytics.profile
    last_active_at = iso(to_cn(profile.last_active_at)) if profile.last_active_at else None
    return StudentAnalyticsResponse(
        studentId=analytics.student_id,
        profile=StudentProfileResponse(
            purchasedCourseCount=profile.purchased_course_count,
            completedVideoCount=profile.completed_video_count,
            totalVideoCount=profile.total_video_count,
            practiceAccuracy=profile.practice_accuracy,
            examAccuracy=profile.exam_accuracy,
            overallAccuracy=profile.overall_accuracy,
            subjectiveAvgScore=profile.subjective_avg_score,
            lastActiveAt=last_active_at,
        ),
        trend=[
            TrendPointResponse(
                chapterId=point.chapter_id,
                chapterTitle=point.chapter_title,
                date=point.date,
                accuracy=point.accuracy,
            )
            for point in analytics.trend
        ],
        weakPoints=[
            WeakPointResponse(
                chapterId=item.chapter_id,
                chapterTitle=item.chapter_title,
                accuracy=item.accuracy,
                advice=item.advice,
            )
            for item in analytics.weak_points
        ],
        breakdown=(
            _to_breakdown_response(analytics.breakdown)
            if analytics.breakdown is not None
            else None
        ),
    )


def to_agent_reply_response(result: AnalyticsChatReply) -> AnalyticsAgentResponse:
    """将对话诊断领域对象转换为 camelCase 响应体。"""
    return AnalyticsAgentResponse(
        studentId=result.student_id,
        conversationId=result.conversation_id,
        reply=result.reply,
        generatedBy=result.generated_by,
        quickQuestions=list(result.quick_questions),
        analytics=(
            to_analytics_response(result.analytics) if result.analytics is not None else None
        ),
    )


__all__ = [
    "AnalyticsAgentRequest",
    "AnalyticsAgentResponse",
    "AnalyticsBreakdownResponse",
    "DimensionStatsResponse",
    "StudentAnalyticsResponse",
    "StudentProfileResponse",
    "TrendPointResponse",
    "WeakPointResponse",
    "to_agent_reply_response",
    "to_analytics_response",
]
