"""健康检查（需求书 §15.2 :1091-1093）。

上线自测清单（规划 :271）用它确认 /api/v1/... 正常响应。
"""

from __future__ import annotations

from fastapi import APIRouter

from api import APP_VERSION
from shared.infrastructure.web.response import ok

router = APIRouter()


@router.get("/health")
def health() -> dict:
    return ok({"status": "up", "service": "mbz", "version": APP_VERSION})
