"""学情分析路由聚合（组员 4 负责的领域）。

Day 6 由组长取消下面两行注释完成聚合；在此之前本 router 为空，接口返回 404。

    from contexts.learning_analytics.interface.routes import router as analytics_router
    router.include_router(analytics_router)

契约见 docs/契约/API契约.md 的「GET /api/v1/analytics/student/{studentId}」。
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()
