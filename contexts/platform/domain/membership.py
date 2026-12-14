"""按开通日计算自然月，短月份取当月末日，次月恢复原锚点。"""

from __future__ import annotations

from calendar import monthrange
from datetime import datetime
from typing import Protocol, runtime_checkable

from contexts.platform.domain.ports import CoursePurchasePort


@runtime_checkable
class MembershipReader(Protocol):
    def vip_covers(self, student_id: str, course_id: str) -> bool: ...


def study_source(purchases: CoursePurchasePort, student_id: str, course_id: str) -> str | None:
    """学习、播放、进度和出题统一使用。单课优先，VIP 仅覆盖上架课程。"""
    purchase = purchases.get_purchase(student_id=student_id, course_id=course_id)
    if purchase and purchase.is_active:
        return "purchase"
    if isinstance(purchases, MembershipReader) and purchases.vip_covers(student_id, course_id):
        return "vip"
    return None


def add_months(start: datetime, months: int) -> datetime:
    year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
    day = min(start.day, monthrange(year, month + 1)[1])
    return start.replace(year=year, month=month + 1, day=day)


def next_period(start: datetime, now: datetime, months: int) -> datetime:
    elapsed = (now.year - start.year) * 12 + now.month - start.month
    offset = elapsed // months * months
    boundary = add_months(start, offset)
    return boundary if boundary > now else add_months(start, offset + months)
