"""「我的课程 / 个人中心」路由聚合（平台门户上下文，组长维护）。

聚合本上下文的 me router，挂到 `/api/v1/me` 前缀下。
契约见 docs/契约/API契约.md §2.15。
"""

from __future__ import annotations

from fastapi import APIRouter

from contexts.platform.interface.avatar import router as avatar_router
from contexts.platform.interface.membership import me as vip_me
from contexts.platform.interface.routes import me_router as platform_me_router

router = APIRouter()
router.include_router(platform_me_router)
router.include_router(vip_me)
router.include_router(avatar_router)
