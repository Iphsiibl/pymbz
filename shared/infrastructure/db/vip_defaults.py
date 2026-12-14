"""首版 VIP 套餐快照。供 5fc63960a301 和 init_db 使用，后续调价通过新迁移。"""

from __future__ import annotations

VIP_PLANS_V1 = [
    dict(
        code="month",
        name="包月会员",
        months=1,
        price_fen=5900,
        recurring=False,
        enabled=True,
        position=1,
    ),
    dict(
        code="quarter",
        name="季度会员",
        months=3,
        price_fen=14900,
        recurring=False,
        enabled=True,
        position=2,
    ),
    dict(
        code="year",
        name="年度会员",
        months=12,
        price_fen=49900,
        recurring=False,
        enabled=True,
        position=3,
    ),
    dict(
        code="continuous",
        name="连续包月",
        months=1,
        price_fen=4900,
        recurring=True,
        enabled=True,
        position=4,
    ),
]
