"""智能助教路由聚合（组员 3 负责的领域）。

聚合领域自己的 interface 层 router（contexts/teaching_assistant/interface/routes.py）。

前缀约定：领域 router 定义**裸路径**（`/ask`、`/conversations` 等，不带 `/teaching`），
对外前缀由本聚合层统一补 `prefix="/teaching"`，再由 `api/main.py` 挂到 `/api/v1` 下，
最终对外路径即契约 §2.4 的 `/api/v1/teaching/ask`——
不能叠成 `/api/v1/teaching/teaching/ask`，也不能漏掉这一层（否则路由挂在 `/api/v1/ask`）。

契约见 docs/契约/API契约.md 的「POST /api/v1/teaching/ask」。
"""

from __future__ import annotations

from fastapi import APIRouter

from contexts.teaching_assistant.interface.routes import router as teaching_router

router = APIRouter()
router.include_router(teaching_router, prefix="/teaching")
