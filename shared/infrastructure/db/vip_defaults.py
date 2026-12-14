"""首版 VIP 套餐快照。供 5fc63960a301 和 init_db 使用，后续调价通过新迁移。

2026-12-14 组长决定「知识是无价的」：四档价格后面加两个零（迁移 a7f3d2c91e84 同步既有库）。
"""

from __future__ import annotations

VIP_PLANS_V1 = [
    dict(
        code="month",
        name="包月会员",
        months=1,
        price_fen=590000,
        recurring=False,
        enabled=True,
        position=1,
    ),
    dict(
        code="quarter",
        name="季度会员",
        months=3,
        price_fen=1490000,
        recurring=False,
        enabled=True,
        position=2,
    ),
    dict(
        code="year",
        name="年度会员",
        months=12,
        price_fen=4990000,
        recurring=False,
        enabled=True,
        position=3,
    ),
    dict(
        code="continuous",
        name="连续包月",
        months=1,
        price_fen=490000,
        recurring=True,
        enabled=True,
        position=4,
    ),
]
