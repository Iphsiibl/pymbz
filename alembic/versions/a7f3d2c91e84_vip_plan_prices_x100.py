"""vip plan prices x100

Revision ID: a7f3d2c91e84
Revises: c8d41e7a52b3
Create Date: 2026-12-14 19:40:00.000000

价格整体上调两位数（59 -> 5900 等，单位仍是分）：
2026-12-14 组长决定「知识是无价的」，四档价格后面加两个零。
vip_defaults（新库种子）与既有库数据同步调整；订阅历史价格不回改。
"""

from collections.abc import Sequence

from alembic import op
from sqlalchemy import column, table

from shared.infrastructure.db.vip_defaults import VIP_PLANS_V1

# revision identifiers, used by Alembic.
revision: str = "a7f3d2c91e84"
down_revision: str | Sequence[str] | None = "c8d41e7a52b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UPGRADE_BEFORE = {"month": 5900, "quarter": 14900, "year": 49900, "continuous": 4900}


def _apply(prices: dict[str, int]) -> None:
    plans = table("vip_plan", column("code"), column("price_fen"))
    for code, price in prices.items():
        op.execute(plans.update().where(plans.c.code == code).values(price_fen=price))


def upgrade() -> None:
    """按套餐代码把价格调成 VIP_PLANS_V1 的新口径（与种子同源）。"""
    _apply({plan["code"]: int(plan["price_fen"]) for plan in VIP_PLANS_V1})


def downgrade() -> None:
    """回到上调前价格（原四档：5900 / 14900 / 49900 / 4900 分）。"""
    _apply(_UPGRADE_BEFORE)
