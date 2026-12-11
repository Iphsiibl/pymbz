"""路由聚合层。

每个 <领域>.py 是一个**空 router**，由组长在 Day 6 统一 include 各领域的 router：
领域自己在 contexts/<领域>/interface/routes.py 里定义 router（DDD 的 interface 层）。
"""

from __future__ import annotations

from api.routes import analytics, auth, catalog, health, me, practice, sales, teaching

__all__ = ["analytics", "auth", "catalog", "health", "me", "practice", "sales", "teaching"]
