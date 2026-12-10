"""自主练习 / 章节考试路由聚合（组员 1 负责的领域）。

Day 6 由组长取消下面两行注释完成聚合；在此之前本 router 为空，接口返回 404。

    from contexts.self_practice.interface.routes import router as practice_router
    router.include_router(practice_router)

契约见 docs/契约/API契约.md 的练习部分（注意决策 D-03：路径用 generate / grade，
不是规划文档里的 start / submit）。
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()
