"""智能助教路由聚合（组员 3 负责的领域）。

契约见 docs/契约/API契约.md 的「POST /api/v1/teaching/ask」。
"""

from __future__ import annotations

from fastapi import APIRouter

from contexts.teaching_assistant.interface.routes import router as teaching_router

router = APIRouter()
router.include_router(teaching_router)
