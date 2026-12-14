"""课程目录路由聚合（平台门户上下文，组长维护）。

聚合本上下文的 catalog router，挂到 `/api/v1/catalog` 前缀下。
契约见 docs/契约/API契约.md §2.12 / §2.13。
"""

from __future__ import annotations

from fastapi import APIRouter

from contexts.platform.interface.membership import catalog as vip_catalog
from contexts.platform.interface.routes import catalog_router as platform_catalog_router

router = APIRouter()
router.include_router(platform_catalog_router)
router.include_router(vip_catalog)
