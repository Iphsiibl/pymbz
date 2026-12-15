"""管理端独立入口。

`admin_console` 不能反向依赖 `sales_assistant`（`.importlinter` 的 contexts-independent），
所以「销售缺口清单」这类**跨领域的管理扩展**挂在这里——api 层是组合根，允许同时依赖两者。

路径与 admin_console 现有风格一致（`/api/v1/admin/<area>`），前端 `Records.vue`
按 `area` 直接请求，无需为它单独写页面。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from contexts.admin_console.interface.routes import router as console_router
from contexts.admin_console.interface.security import Current
from contexts.sales_assistant.application.admin import (
    ListUnmatchedQueriesUseCase,
    UnmatchedQueryParams,
)
from contexts.sales_assistant.interface.dependencies import get_unmatched_use_case
from shared.infrastructure.web.response import ok

router = APIRouter()
router.include_router(console_router)


@router.get("/unmatched")
def list_unmatched(
    user: Current,
    limit: int = 50,
    days: int = 30,
    scan: int = 300,
    use_case: ListUnmatchedQueriesUseCase = Depends(get_unmatched_use_case),
) -> dict[str, Any]:
    """销售咨询的未命中问题清单（FAQ 缺口），与「会话抽检」同一权限位。

    与 `/api/v1/sales/unmatched-queries` 是同一个用例，区别只在入口：
    这里带管理端鉴权、并补齐 `Records.vue` 需要的 `page/pageSize` 字段。
    """
    user.require("unmatched")
    result = use_case.execute(
        UnmatchedQueryParams(
            limit=max(1, min(limit, 200)),
            days=max(1, min(days, 90)),
            scan=max(10, min(scan, 1000)),
        )
    )
    return ok(
        {
            "total": result["total"],
            "items": result["items"],
            "page": 1,
            "pageSize": max(1, min(limit, 200)),
            "scanned": result["scanned"],
            "audited": result["audited"],
            "candidates": result["candidates"],
            "days": result["days"],
        }
    )


__all__ = ["router"]
