"""智能营销路由聚合（组员 2 负责的领域）。

仅公开领域 interface 层的两个学员接口，
本 router 由 api/main.py 挂到 `/api/v1/sales` 前缀下。

契约见 docs/契约/API契约.md 的「POST /api/v1/sales/chat」「POST /api/v1/sales/leads」。
"""

from __future__ import annotations

from fastapi import APIRouter

from contexts.sales_assistant.interface.routes import (
    create_sales_lead,
    sales_chat,
    sales_chat_stream,
)

# 仅挂载学员端公开契约，管理读写统一走带鉴权和脱敏的 /admin。
router = APIRouter()
router.post("/chat")(sales_chat)
router.post("/chat/stream")(sales_chat_stream)  # 逐字流式（SSE），与 /chat 业务逻辑一致
router.post("/leads")(create_sales_lead)
