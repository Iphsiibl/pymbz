"""学情分析 REST 路由（LA-10 + 对话式诊断追问接口）。

挂载点：api/routes/analytics.py 将本 router 挂载到 `/api/v1/analytics` 下：
- `GET  /api/v1/analytics/student/{student_id}`（冻结契约 §2.5，纯数据 + 薄弱点归因）
- `POST /api/v1/analytics/agent`（学习分析 Agent 综合诊断与聊天追问输出）

路由层不写 try/except，统一由 api/handlers.py 处理异常并返回 ok() 信封。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from contexts.learning_analytics.application.service import LearningAnalyticsService
from contexts.learning_analytics.interface.dependencies import get_analytics_service
from contexts.learning_analytics.interface.schemas import (
    AnalyticsAgentRequest,
    to_agent_reply_response,
    to_analytics_response,
)
from shared.common.exception import ValidationError
from shared.infrastructure.web.response import ok

router = APIRouter()


def _require_student_id(student_id: str) -> str:
    cleaned = student_id.strip()
    if not cleaned:
        raise ValidationError("studentId 不能为空")
    return cleaned


@router.get("/student/{student_id}")
def get_student_analytics(
    student_id: str,
    service: LearningAnalyticsService = Depends(get_analytics_service),
) -> dict[str, Any]:
    """查询指定学生的学习画像、掌握度趋势与薄弱点归因（FR-022~FR-024）。"""
    cleaned_id = _require_student_id(student_id)
    analytics = service.get_student_analytics(cleaned_id)
    return ok(to_analytics_response(analytics).model_dump())


@router.post("/agent")
def chat_with_analytics_agent(
    body: AnalyticsAgentRequest,
    service: LearningAnalyticsService = Depends(get_analytics_service),
) -> dict[str, Any]:
    """学习分析 Agent 综合诊断与底部聊天追问接口。"""
    cleaned_id = _require_student_id(body.studentId)
    result = service.chat_with_agent(
        cleaned_id,
        message=body.message,
        conversation_id=body.conversationId,
        include_analytics=body.includeAnalytics,
    )
    return ok(to_agent_reply_response(result).model_dump())


__all__ = ["router"]
