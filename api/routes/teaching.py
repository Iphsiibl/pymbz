"""智能助教路由聚合（组员 3 负责的领域）。

聚合领域自己的 interface 层 router（contexts/teaching_assistant/interface/routes.py）。

注意前缀：领域 router 自身已经带 `/teaching` 前缀（`APIRouter(prefix="/teaching")`），
所以本 router 在 `api/main.py` 里挂在 `/api/v1` 下，最终对外路径就是
`/api/v1/teaching/ask`（契约 §2.4）——不能再叠一层 `/teaching`，否则会变成
`/api/v1/teaching/teaching/ask`。

契约见 docs/契约/API契约.md 的「POST /api/v1/teaching/ask」。
"""

from __future__ import annotations

from fastapi import APIRouter

from contexts.teaching_assistant.interface.routes import router as teaching_router

router = APIRouter()
router.include_router(teaching_router)
