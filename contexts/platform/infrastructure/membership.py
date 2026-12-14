"""测试订阅独立存储，不生成支付流水，也不修改单课购课记录。"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from contexts.platform.domain.membership import add_months, next_period
from shared.common.exception import ConflictError, NotFoundError
from shared.common.util.date_util import cn_now_naive, iso_cn_naive
from shared.infrastructure.db.models import Student, VipPlan, VipSubscription

Data = dict[str, Any]


def plans(db: Session) -> list[Data]:
    rows = db.scalars(select(VipPlan).where(VipPlan.enabled.is_(True)).order_by(VipPlan.position))
    return [
        dict(code=p.code, name=p.name, priceFen=p.price_fen, months=p.months, recurring=p.recurring)
        for p in rows
    ]


def _current(db: Session, student_id: str, *, lock: bool = False) -> VipSubscription | None:
    stmt = select(VipSubscription).where(
        VipSubscription.student_id == student_id, VipSubscription.current_slot == 1
    )
    if lock:
        db.execute(
            select(Student.student_id).where(Student.student_id == student_id).with_for_update()
        )
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def _active(row: VipSubscription | None, now: datetime) -> bool:
    return (
        row is not None
        and row.started_at <= now
        and (row.expires_at is None or row.expires_at > now)
    )


def has_vip(db: Session, student_id: str) -> bool:
    return _active(_current(db, student_id), cn_now_naive())


def _view(row: VipSubscription, now: datetime) -> Data:
    return dict(
        id=row.subscription_id,
        planCode=row.plan_code,
        planName=row.plan_name,
        priceFen=row.price_fen,
        active=_active(row, now),
        autoRenew=row.expires_at is None,
        startedAt=iso_cn_naive(row.started_at),
        cancelledAt=iso_cn_naive(row.cancelled_at),
        periodEnd=iso_cn_naive(row.expires_at or next_period(row.started_at, now, row.months)),
    )


def status(db: Session, student_id: str) -> Data:
    now = cn_now_naive()
    rows = db.scalars(
        select(VipSubscription)
        .where(VipSubscription.student_id == student_id)
        .order_by(VipSubscription.started_at.desc())
        .limit(20)
    )
    items = [_view(row, now) for row in rows]
    return dict(current=next((item for item in items if item["active"]), None), history=items)


def subscribe(db: Session, student_id: str, code: str) -> Data:
    previous = _current(db, student_id, lock=True)
    now = cn_now_naive().replace(microsecond=0)
    if previous is not None and _active(previous, now):
        if previous.plan_code == code:
            return status(db, student_id)
        raise ConflictError("已有生效中的 VIP，请在到期后更换方案")
    plan = db.get(VipPlan, code)
    if not plan or not plan.enabled:
        raise NotFoundError("该套餐已下架，请刷新后再试")
    if previous is not None:
        previous.current_slot = None
        db.flush()
    db.add(
        VipSubscription(
            subscription_id=uuid4().hex,
            student_id=student_id,
            current_slot=1,
            plan_code=plan.code,
            plan_name=plan.name,
            price_fen=plan.price_fen,
            months=plan.months,
            started_at=now,
            expires_at=None if plan.recurring else add_months(now, plan.months),
        )
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if has_vip(db, student_id):
            raise ConflictError("已有生效中的 VIP，请刷新查看") from exc
        raise
    return status(db, student_id)


def stop_renewal(db: Session, student_id: str, subscription_id: str) -> Data:
    row = _current(db, student_id, lock=True)
    if row is None or row.subscription_id != subscription_id:
        raise NotFoundError("未找到当前订阅")
    if row.expires_at is None:
        row.cancelled_at = cn_now_naive()
        row.expires_at = next_period(row.started_at, row.cancelled_at, row.months)
        db.commit()
    return status(db, student_id)
