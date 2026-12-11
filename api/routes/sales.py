"""智能营销路由聚合（组员 2 负责的领域）。

聚合领域自己的 interface 层 router（contexts/sales_assistant/interface/routes.py），
本 router 由 api/main.py 挂到 `/api/v1/sales` 前缀下。

契约见 docs/契约/API契约.md 的「POST /api/v1/sales/chat」「POST /api/v1/sales/leads」。
"""

from __future__ import annotations

from fastapi import APIRouter

from contexts.sales_assistant.interface.routes import router as sales_router

router = APIRouter()
router.include_router(sales_router)
