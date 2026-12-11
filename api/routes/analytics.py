"""学情分析路由聚合（组员 4 负责的领域）。

聚合领域自己的 interface 层 router（contexts/learning_analytics/interface/routes.py），
本 router 由 api/main.py 挂到 `/api/v1/analytics` 前缀下。

契约见 docs/契约/API契约.md 的「GET /api/v1/analytics/student/{studentId}」。
"""

from __future__ import annotations

from fastapi import APIRouter

from contexts.learning_analytics.interface.routes import router as analytics_router

router = APIRouter()
router.include_router(analytics_router)
