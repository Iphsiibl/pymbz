"""管理端读模型，只暴露页面需要的字段。"""

from __future__ import annotations

from base64 import b32decode, b32encode
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.orm import Session

from shared.common.enums import (
    LeadFollowStatus,
    MessageRole,
    MessageSource,
    QuestionStatus,
    QuestionType,
)
from shared.common.exception import NotFoundError
from shared.common.util.date_util import iso_cn_naive
from shared.common.util.string_util import mask_phone
from shared.infrastructure.db.models import (
    Chapter,
    Course,
    Lead,
    PracticeSession,
    Video,
)
from shared.infrastructure.db.models import (
    ConversationMessage as Message,
)
from shared.infrastructure.db.models import (
    PracticeQuestion as Question,
)

Data = dict[str, Any]


def page_of(db: Session, stmt: Select, page: int, render: Callable[..., Data]) -> Data:
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = db.execute(stmt.offset((page - 1) * 12).limit(12))
    return {"total": total, "page": page, "pageSize": 12, "items": [render(*row) for row in rows]}


def lookup(db: Session, model: type, key: str) -> Any:
    row = db.get(model, key)
    if row is None:
        raise NotFoundError()
    return row


def course_row(c: Course) -> Data:
    return dict(
        id=c.course_id,
        title=c.title,
        direction=c.subject_level1,
        subject=c.subject_level2,
        listed=c.listed,
        lessonNum=c.lesson_num,
    )


def courses(db: Session, page: int, q: str, direction: str, subject: str) -> Data:
    stmt = select(Course).order_by(Course.listed.desc(), Course.course_id)
    if direction:
        stmt = stmt.where(Course.subject_level1.contains(direction, autoescape=True))
    if subject:
        stmt = stmt.where(Course.subject_level2.contains(subject, autoescape=True))
    if q:
        stmt = stmt.where(or_(Course.title.contains(q, autoescape=True), Course.course_id == q))
    return page_of(db, stmt, page, course_row)


def course_detail(db: Session, key: str) -> Data:
    c = lookup(db, Course, key)
    groups = {
        ch.chapter_id: dict(title=ch.title, content=ch.content_md, lessons=[])
        for ch in db.scalars(
            select(Chapter)
            .where(Chapter.course_id == key)
            .order_by(Chapter.sort_order, Chapter.chapter_id)
        )
    }
    for v in db.scalars(
        select(Video).where(Video.course_id == key).order_by(Video.sort_order, Video.video_id)
    ):
        groups[v.chapter_id]["lessons"].append(
            dict(
                id=v.video_id,
                title=v.title,
                seconds=v.duration_seconds,
                summary=v.summary,
                content=v.content_md,
            )
        )
    return dict(**course_row(c), description=c.description, chapters=list(groups.values()))


def question_row(item: Question) -> Data:
    return dict(
        id=item.question_id,
        videoId=item.video_id,
        type=item.question_type,
        content={
            field: item.content[field]
            for field in ("scenario", "stem", "options", "code")
            if field in item.content
        },
        status=item.status,
        createdAt=iso_cn_naive(item.created_at),
    )


def questions(
    db: Session, page: int, q: str, kind: QuestionType | None, status: QuestionStatus | None
) -> Data:
    stmt = (
        select(Question, PracticeSession.course_title)
        .join(PracticeSession)
        .order_by(Question.created_at.desc(), Question.question_id)
    )
    if q:
        stmt = stmt.where(
            or_(
                Question.video_id == q,
                Question.question_id == q,
                PracticeSession.course_title.contains(q, autoescape=True),
            )
        )
    if kind:
        stmt = stmt.where(Question.question_type == kind)
    if status:
        stmt = stmt.where(Question.status == status)
    return page_of(
        db, stmt, page, lambda item, title: dict(**question_row(item), courseTitle=title)
    )


def change_question(db: Session, key: str, status: QuestionStatus) -> Data:
    item = lookup(db, Question, key)
    item.status = status
    db.commit()
    return question_row(item)


def lead_row(item: Lead) -> Data:
    return dict(
        id=item.lead_id,
        phone=mask_phone(item.phone) if item.phone else None,
        wechat=item.wechat,
        direction=item.intent_direction,
        remark=item.remark,
        source=item.source,
        vip=item.is_vip_reported,
        status=item.follow_status,
        createdAt=iso_cn_naive(item.created_at),
        updatedAt=iso_cn_naive(item.updated_at),
    )


def leads(
    db: Session, page: int, q: str, source: str, status: LeadFollowStatus | None, vip: bool | None
) -> Data:
    stmt = select(Lead).order_by(Lead.updated_at.desc(), Lead.lead_id)
    if q:
        stmt = stmt.where(
            or_(Lead.intent_direction.contains(q, autoescape=True), Lead.lead_id == q)
        )
    if source:
        stmt = stmt.where(Lead.source == source)
    if status:
        stmt = stmt.where(Lead.follow_status == status)
    if vip is not None:
        stmt = stmt.where(Lead.is_vip_reported == vip)
    return page_of(db, stmt, page, lead_row)


def follow(db: Session, key: str, status: LeadFollowStatus, remark: str | None) -> Data:
    item = lookup(db, Lead, key)
    item.follow_status = status
    if remark is not None:
        item.remark = remark
    db.commit()
    return lead_row(item)


def conversations(
    db: Session,
    page: int,
    q: str,
    source: MessageSource | None,
    start: date | None,
    end: date | None,
) -> Data:
    latest = func.max(Message.create_time)
    stmt = (
        select(
            Message.conversation_id,
            Message.source,
            latest,
            func.count(),
            func.max(Message.user_id),
            func.min(Message.message_id),
        )
        .group_by(Message.conversation_id, Message.source)
        .order_by(latest.desc(), Message.conversation_id, Message.source)
    )
    if q:
        # 匹配任意一条消息就保留整个会话，助手消息可能不带学员 ID。
        matches_student = func.max(case((Message.user_id == q, 1), else_=0))
        stmt = stmt.having(or_(Message.conversation_id == q, matches_student == 1))
    if source:
        stmt = stmt.where(Message.source == source)
    if start:
        stmt = stmt.having(latest >= start)
    if end and end < date.max:
        stmt = stmt.having(latest < end + timedelta(days=1))
    return page_of(
        db,
        stmt,
        page,
        lambda key, src, time, count, uid, anchor: dict(
            id=key,
            # Base32 的字符集没有 1 或 /，随机 ID 中的长数字也不会触发手机脱敏。
            conversationKey=b32encode(anchor.encode()).decode(),
            source=src,
            updatedAt=iso_cn_naive(time),
            count=count,
            userId=uid,
        ),
    )


def messages_by_anchor(db: Session, anchor: str, source: MessageSource, page: int) -> Data:
    # 会话号由前端提供，可能包含路径分隔符或已被脱敏；用服务端消息 ID 回查原值。
    try:
        message_id = b32decode(anchor).decode()
    except ValueError as exc:
        raise NotFoundError() from exc
    key = db.scalar(
        select(Message.conversation_id).where(
            Message.message_id == message_id, Message.source == source
        )
    )
    if key is None:
        raise NotFoundError()
    return messages(db, key, source, page)


def messages(db: Session, key: str, source: MessageSource, page: int) -> Data:
    # 同一轮的提问和回答使用相同时间戳，随机消息 ID 只能用于最终稳定排序。
    role_order = case((Message.role == MessageRole.USER, 0), else_=1)
    stmt = (
        select(Message)
        .where(Message.conversation_id == key, Message.source == source)
        .order_by(Message.create_time, role_order, Message.message_id)
    )
    return page_of(
        db,
        stmt,
        page,
        lambda m: dict(
            id=m.message_id,
            role=m.role,
            text=m.message,
            sources=m.sources,
            createdAt=iso_cn_naive(m.create_time),
        ),
    )


def summary(db: Session, areas: tuple[str, ...], sales_only: bool) -> Data:
    result: Data = {}
    if "courses" in areas:
        result["courses"] = dict(
            total=db.query(Course).count(),
            listed=db.query(Course).filter(Course.listed.is_(True)).count(),
            lessons=db.query(Video)
            .filter(Video.content_md.is_not(None), func.trim(Video.content_md) != "")
            .count(),
        )
    if "questions" in areas:
        result["questions"] = dict(
            total=db.query(Question).count(),
            active=db.query(Question).filter(Question.status == QuestionStatus.ACTIVE).count(),
        )
    if "leads" in areas:
        result["leads"] = dict(
            total=db.query(Lead).count(),
            pending=db.query(Lead).filter(Lead.follow_status == LeadFollowStatus.NEW).count(),
            following=db.query(Lead)
            .filter(Lead.follow_status == LeadFollowStatus.FOLLOWING)
            .count(),
        )
    if "conversations" in areas:
        chats = db.query(Message.conversation_id, Message.source)
        if sales_only:
            chats = chats.filter(Message.source == MessageSource.SALES)
        result["conversations"] = dict(
            total=chats.distinct().count(),
            sales=chats.filter(Message.source == MessageSource.SALES).distinct().count(),
        )
    return result
