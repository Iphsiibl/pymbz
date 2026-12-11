"""智能营销 REST 路由（SA-08）。

挂载点：`api/routes/sales.py` 将本 router 挂到 `/api/v1/sales` 下（组长 Day 6 聚合），
完整路径为 `POST /api/v1/sales/chat`、`POST /api/v1/sales/leads`（API契约 §2.2 / §2.3）。
路由层不写 try/except，异常统一由 api/handlers.py 转成 {code, message, data}。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from contexts.sales_assistant.application.chat import ChatCommand, SalesChatUseCase
from contexts.sales_assistant.application.lead import LeadCommand, SubmitLeadUseCase
from contexts.sales_assistant.interface.dependencies import (
    get_chat_use_case,
    get_lead_use_case,
)
from contexts.sales_assistant.interface.schemas import SalesChatRequest, SalesLeadRequest
from shared.infrastructure.web.response import ok

router = APIRouter()


@router.post("/chat")
def sales_chat(
    payload: SalesChatRequest,
    use_case: SalesChatUseCase = Depends(get_chat_use_case),
) -> dict[str, Any]:
    """营销对话：分类引导 → 课程推荐 → 引导留资（FR-001~FR-004、FR-006）。"""
    outcome = use_case.execute(
        ChatCommand(
            conversation_id=payload.conversationId,
            message=payload.message,
            user_id=payload.userId,
        )
    )
    return ok(outcome.to_api())


@router.post("/leads")
def create_sales_lead(
    payload: SalesLeadRequest,
    use_case: SubmitLeadUseCase = Depends(get_lead_use_case),
) -> dict[str, Any]:
    """线索留资（FR-005）：phone 与 wechat 至少一个，否则 50002。"""
    outcome = use_case.execute(
        LeadCommand(
            phone=payload.phone,
            wechat=payload.wechat,
            intent_direction=payload.intentDirection,
            remark=payload.remark,
            conversation_id=payload.conversationId,
        )
    )
    return ok(outcome.to_api())


__all__ = ["router"]
