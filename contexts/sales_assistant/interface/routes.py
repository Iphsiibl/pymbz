"""智能营销 REST 路由（SA-08）。

挂载点：`api/routes/sales.py` 将本 router 挂到 `/api/v1/sales` 下（组长 Day 6 聚合），
完整路径为 `POST /api/v1/sales/chat`、`POST /api/v1/sales/leads`（API契约 §2.2 / §2.3），
以及管理端 5 个契约外接口（FR-028）。
路由层不写 try/except，异常统一由 api/handlers.py 转成 {code, message, data}。
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from contexts.sales_assistant.application.admin import (
    GetConversationUseCase,
    GetLeadUseCase,
    LeadQuery,
    ListConversationsUseCase,
    ListLeadsUseCase,
    ListUnmatchedQueriesUseCase,
    UnmatchedQueryParams,
    UpdateLeadUseCase,
)
from contexts.sales_assistant.application.chat import ChatCommand, SalesChatUseCase
from contexts.sales_assistant.application.lead import LeadCommand, SubmitLeadUseCase
from contexts.sales_assistant.interface.dependencies import (
    get_chat_use_case,
    get_conversation_use_case,
    get_lead_detail_use_case,
    get_lead_use_case,
    get_list_conversations_use_case,
    get_list_leads_use_case,
    get_unmatched_use_case,
    get_update_lead_use_case,
)
from contexts.sales_assistant.interface.schemas import (
    SalesChatRequest,
    SalesLeadRequest,
    SalesLeadUpdateRequest,
)
from shared.common.exception import NotFoundError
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


def _sse_frame(event: Any) -> str:
    """把一个 StreamEvent 序列化成标准 SSE 帧（event + data 两行）。"""
    data = json.dumps(event.payload, ensure_ascii=False)
    return f"event: {event.kind}\ndata: {data}\n\n"


@router.post("/chat/stream")
def sales_chat_stream(
    payload: SalesChatRequest,
    use_case: SalesChatUseCase = Depends(get_chat_use_case),
) -> StreamingResponse:
    """逐字流式对话（SSE）：delta 增量 → 可选 replace → done 带完整契约 data。

    `media_type=text/event-stream` 禁缓存，前端用 fetch + ReadableStream 读取。
    业务逻辑与 `/chat` 完全一致，仅输出方式不同；终审不通过时以 replace 覆盖。
    """

    def generate() -> Iterator[str]:
        for event in use_case.execute_stream(
            ChatCommand(
                conversation_id=payload.conversationId,
                message=payload.message,
                user_id=payload.userId,
            )
        ):
            yield _sse_frame(event)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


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


# ---------------------------------------------------------------- 管理端（FR-028，契约外）

@router.get("/leads")
def list_sales_leads(
    direction: str | None = None,
    source: str | None = None,
    vip: bool | None = None,
    status: str | None = None,
    keyword: str | None = None,
    limit: int = 20,
    offset: int = 0,
    use_case: ListLeadsUseCase = Depends(get_list_leads_use_case),
) -> dict[str, Any]:
    """线索列表：筛选与分页全部下推 SQL，联系方式已脱敏。"""
    return ok(
        use_case.execute(
            LeadQuery(
                direction=direction,
                source=source,
                vip=vip,
                status=status,
                keyword=keyword,
                limit=max(1, min(limit, 100)),
                offset=max(0, offset),
            )
        )
    )


@router.get("/leads/{lead_id}")
def get_sales_lead(
    lead_id: str,
    use_case: GetLeadUseCase = Depends(get_lead_detail_use_case),
) -> dict[str, Any]:
    view = use_case.execute(lead_id)
    if view is None:
        raise NotFoundError("线索不存在")
    return ok(view)


@router.patch("/leads/{lead_id}")
def update_sales_lead(
    lead_id: str,
    payload: SalesLeadUpdateRequest,
    use_case: UpdateLeadUseCase = Depends(get_update_lead_use_case),
) -> dict[str, Any]:
    """更新跟进状态与备注；状态枚举非法由请求模型挡住（10001）。"""
    view = use_case.execute(
        lead_id,
        follow_status=payload.followStatus,
        remark=payload.remark,
    )
    if view is None:
        raise NotFoundError("线索不存在")
    return ok(view)


@router.get("/conversations")
def list_sales_conversations(
    source: str | None = "sales",
    limit: int = 20,
    offset: int = 0,
    use_case: ListConversationsUseCase = Depends(get_list_conversations_use_case),
) -> dict[str, Any]:
    return ok(
        use_case.execute(
            source=source,
            limit=max(1, min(limit, 100)),
            offset=max(0, offset),
        )
    )


@router.get("/conversations/{conversation_id}")
def get_sales_conversation(
    conversation_id: str,
    use_case: GetConversationUseCase = Depends(get_conversation_use_case),
) -> dict[str, Any]:
    return ok(use_case.execute(conversation_id))


@router.get("/unmatched-queries")
def list_sales_unmatched_queries(
    limit: int = 50,
    days: int = 30,
    scan: int = 300,
    use_case: ListUnmatchedQueriesUseCase = Depends(get_unmatched_use_case),
) -> dict[str, Any]:
    """未命中问题清单（契约外，FR-028 管理端扩展）：FAQ 缺口，供运营补知识库。

    回捞最近 `days` 天的 user 原话（最多 `scan` 条），用当前规则与知识库重新判定，
    聚合出「现在也答不上」的问法。每条候选要跑一次 FAQ 检索，别当实时接口轮询。
    """
    return ok(
        use_case.execute(
            UnmatchedQueryParams(
                limit=max(1, min(limit, 200)),
                days=max(1, min(days, 90)),
                scan=max(10, min(scan, 1000)),
            )
        )
    )
