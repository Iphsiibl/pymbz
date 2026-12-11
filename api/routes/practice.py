"""自主练习 / 章节考试路由聚合（组员 1 负责的领域）。

Day 6 已由组长取消注释完成聚合；领域 router 定义在
`contexts/self_practice/interface/routes.py`，这里只做装配。

契约见 docs/契约/API契约.md 的练习部分（注意决策 D-03：路径用 generate / grade，
不是规划文档里的 start / submit）。
"""

from __future__ import annotations

from fastapi import APIRouter

from contexts.self_practice.interface.routes import router as practice_router

router = APIRouter()
router.include_router(practice_router)
