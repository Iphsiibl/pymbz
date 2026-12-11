"""学情分析 REST 响应模型与领域对象映射（LA-10）。

字段严格对齐 docs/契约/API契约.md §2.5（camelCase，时间输出带 +08:00 偏移）。
"""

from __future__ import annotations

from pydantic import BaseModel

from contexts.learning_analytics.domain.models import StudentAnalytics
from shared.common.util.date_util import iso, to_cn


class StudentProfileResponse(BaseModel):
    purchasedCourseCount: int
    completedVideoCount: int
    totalVideoCount: int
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


class StudentAnalyticsResponse(BaseModel):
    studentId: str
    profile: StudentProfileResponse
    trend: list[TrendPointResponse]
    weakPoints: list[WeakPointResponse]


def to_analytics_response(analytics: StudentAnalytics) -> StudentAnalyticsResponse:
    """将领域对象转换为 API 契约响应体（naive UTC -> 北京时间 +08:00）。"""
    profile = analytics.profile
    last_active_at = iso(to_cn(profile.last_active_at)) if profile.last_active_at else None
    return StudentAnalyticsResponse(
        studentId=analytics.student_id,
        profile=StudentProfileResponse(
            purchasedCourseCount=profile.purchased_course_count,
            completedVideoCount=profile.completed_video_count,
            totalVideoCount=profile.total_video_count,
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
    )


__all__ = [
    "StudentAnalyticsResponse",
    "StudentProfileResponse",
    "TrendPointResponse",
    "WeakPointResponse",
    "to_analytics_response",
]
