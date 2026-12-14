"""课程权益列表。保留原有 /me/courses 的单课购课口径。"""

from __future__ import annotations

from typing import Any, Literal

from sqlalchemy import and_, case, func, or_, select, union_all
from sqlalchemy.orm import Session

from contexts.platform.domain.models import MyCoursePage
from contexts.platform.infrastructure.learning_repository import SqlLearningRepository
from contexts.platform.infrastructure.membership import entitlement
from shared.common.enums import PurchaseStatus
from shared.common.util.date_util import iso_cn_naive
from shared.infrastructure.db.models import (
    Course,
    PracticeSession,
    Video,
    VipSubscription,
)
from shared.infrastructure.db.models import (
    StudentCoursePurchase as Purchase,
)
from shared.infrastructure.db.models import (
    StudentVideoProgress as Progress,
)

Scope = Literal["all", "purchase", "vip", "recent"]
Purpose = Literal["study", "practice", "exam"]


def _activity(student_id: str):
    # 未完成的视频也可以续学。历史试卷按创建时间归属权益周期。
    events = union_all(
        select(
            Video.course_id,
            func.coalesce(Progress.last_watched_at, Progress.completed_at).label("at"),
        )
        .join(Progress, Progress.video_id == Video.video_id)
        .where(Progress.student_id == student_id),
        select(PracticeSession.course_id, PracticeSession.started_at).where(
            PracticeSession.student_id == student_id
        ),
    ).subquery()
    return (
        select(
            events.c.course_id,
            func.max(events.c.at).label("last_at"),
            func.count(VipSubscription.subscription_id).label("vip_visits"),
        )
        .outerjoin(
            VipSubscription,
            and_(
                VipSubscription.student_id == student_id,
                VipSubscription.started_at <= events.c.at,
                or_(VipSubscription.expires_at.is_(None), VipSubscription.expires_at > events.c.at),
            ),
        )
        .where(events.c.at.is_not(None))
        .group_by(events.c.course_id)
        .subquery()
    )


def learning_courses(
    db: Session,
    student_id: str,
    scope: Scope,
    purpose: Purpose,
    keyword: str,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    vip = entitlement(db, student_id)
    purchased = Purchase.course_id.is_not(None)
    activity = _activity(student_id)
    available = or_(purchased, and_(Course.listed.is_(True), vip["active"]))
    query = (
        select(Course, purchased.label("owned"), activity.c.last_at)
        .outerjoin(
            Purchase,
            and_(
                Purchase.course_id == Course.course_id,
                Purchase.student_id == student_id,
                Purchase.status == PurchaseStatus.ACTIVE,
            ),
        )
        .outerjoin(activity, activity.c.course_id == Course.course_id)
    )
    if purpose == "study":
        query = query.where(or_(available, activity.c.vip_visits > 0))
    else:
        query = query.where(available)
    if scope == "purchase":
        query = query.where(purchased)
    elif scope == "vip":
        query = query.where(~purchased, Course.listed.is_(True), vip["active"])
    elif scope == "recent":
        query = query.where(activity.c.last_at.is_not(None))
    if keyword:
        query = query.where(
            or_(
                Course.title.contains(keyword, autoescape=True),
                Course.description.contains(keyword, autoescape=True),
            )
        )
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    if scope != "recent":
        query = query.order_by(case((purchased, 0), (available, 1), else_=2))
    rows = db.execute(
        query.order_by(activity.c.last_at.desc(), Course.course_id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()
    cards = SqlLearningRepository(db).course_cards(student_id, [r[0] for r in rows])
    result = MyCoursePage(items=cards, total=total, page=page, page_size=page_size).to_api()
    result["vip"] = vip
    ready = set()
    if rows and purpose != "study":
        content = Video.content_md if purpose == "practice" else Video.summary
        ready = set(
            db.scalars(
                select(Video.course_id)
                .where(
                    Video.course_id.in_([c.course_id for c in cards]),
                    func.length(func.trim(content)) > 0,
                )
                .distinct()
            )
        )
    for card, (course, owned, last_at) in zip(result["items"], rows, strict=True):
        source = "vip" if vip["active"] and course.listed else "locked"
        card["access"] = "purchase" if owned else source
        card["lastLearnedAt"] = iso_cn_naive(last_at)
        if purpose != "study":
            card["hasMaterial"] = course.course_id in ready
    return result
