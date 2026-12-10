"""智能营销路由聚合（组员 2 负责的领域）。

Day 6 由组长取消下面两行注释完成聚合；在此之前本 router 为空，接口返回 404。

    from contexts.sales_assistant.interface.routes import router as sales_router
    router.include_router(sales_router)

契约见 docs/契约/API契约.md 的「POST /api/v1/sales/chat」。
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()
