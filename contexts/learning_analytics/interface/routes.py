"""学情分析 REST 路由（LA-10）。

挂载点：api/routes/analytics.py 将本 router 挂载到 `/api/v1/analytics` 下，
完整路径为 `GET /api/v1/analytics/student/{student_id}`（严格对齐 API契约.md §2.5）。
路由层不写 try/except，统一由 api/handlers.py 处理异常并返回 ok() 信封。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from contexts.learning_analytics.application.service import LearningAnalyticsService
from contexts.learning_analytics.interface.dependencies import get_analytics_service
from contexts.learning_analytics.interface.schemas import to_analytics_response
from shared.common.exception import ValidationError
from shared.infrastructure.web.response import ok

router = APIRouter()


@router.get("/student/{student_id}")
def get_student_analytics(
    student_id: str,
    service: LearningAnalyticsService = Depends(get_analytics_service),
) -> dict[str, Any]:
    """查询指定学生的学习画像、掌握度趋势与薄弱点归因（FR-022~FR-024）。"""
    cleaned_id = student_id.strip()
    if not cleaned_id:
        raise ValidationError("studentId 不能为空")
    analytics = service.get_student_analytics(cleaned_id)
    return ok(to_analytics_response(analytics).model_dump())


__all__ = ["router"]
