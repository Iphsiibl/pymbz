"""演示登录路由聚合（平台门户上下文，组长维护）。

聚合本上下文的 auth router，挂到 `/api/v1/auth` 前缀下。
契约见 docs/契约/API契约.md §2.14。
"""

from __future__ import annotations

from fastapi import APIRouter

from contexts.platform.interface.routes import auth_router as platform_auth_router

router = APIRouter()
router.include_router(platform_auth_router)
