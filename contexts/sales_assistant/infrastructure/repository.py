"""会话与线索仓储（SA-07）。

- `conversation_message`：一次对话落两条（user + assistant），`source=sales`（FR-006 :383）；
- `lead`：留资落库，phone 明文存、展示靠 domain 的脱敏串（§12.3 :807-814）；
- 主键由这里生成（`String(64)`，业务上自己保证唯一）。
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from contexts.sales_assistant.domain.lead import LeadDraft, mask_wechat
from contexts.sales_assistant.domain.ports import (
    ConversationSummary,
    LeadFilter,
    LeadRecord,
    LeadView,
    MessageView,
    RecentUserMessage,
)
from shared.common.enums import LeadFollowStatus, MessageRole, MessageSource
from shared.common.util.date_util import now_cn_naive
from shared.common.util.string_util import mask_phone
from shared.infrastructure.db.models import ConversationMessage, Lead


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


class SqlConversationRepository:
    """`ConversationRepositoryPort` 实现：一次写两条消息。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def append_pair(
        self,
        *,
        conversation_id: str,
        user_id: str | None,
        user_message: str,
        assistant_message: str,
    ) -> None:
        now = now_cn_naive()
        self._session.add_all(
            [
                ConversationMessage(
                    message_id=_new_id("msg"),
                    conversation_id=conversation_id,
                    user_id=user_id,
                    role=MessageRole.USER,
                    message=user_message,
                    source=MessageSource.SALES,
                    create_time=now,
                ),
                ConversationMessage(
                    message_id=_new_id("msg"),
                    conversation_id=conversation_id,
                    user_id=user_id,
                    role=MessageRole.ASSISTANT,
                    message=assistant_message,
                    source=MessageSource.SALES,
                    create_time=now,
                ),
            ]
        )
        self._session.commit()


class SqlLeadRepository:
    """`LeadRepositoryPort` 实现。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, draft: LeadDraft) -> LeadRecord:
        now = now_cn_naive()
        lead_id = _new_id("lead")
        self._session.add(
            Lead(
                lead_id=lead_id,
                phone=draft.phone,
                wechat=draft.wechat,
                intent_direction=draft.intent_direction,
                remark=draft.remark,
                source="sales_chat",
                created_at=now,
                updated_at=now,
            )
        )
        self._session.commit()
        return LeadRecord(lead_id=lead_id, created_at=now)

    # ---------- 管理端查询（FR-028）：条件全部下推 SQL ----------
    def list(self, query: LeadFilter) -> tuple[int, list[LeadView]]:
        conditions = []
        if query.direction:
            conditions.append(Lead.intent_direction == query.direction)
        if query.source:
            conditions.append(Lead.source == query.source)
        if query.vip is not None:
            conditions.append(Lead.is_vip_reported.is_(query.vip))
        if query.status:
            conditions.append(Lead.follow_status == query.status)
        if query.keyword:
            like = f"%{query.keyword}%"
            conditions.append(
                or_(Lead.phone.like(like), Lead.wechat.like(like), Lead.remark.like(like))
            )

        total = self._session.execute(
            select(func.count()).select_from(Lead).where(*conditions)
        ).scalar_one()

        rows = (
            self._session.execute(
                select(Lead)
                .where(*conditions)
                .order_by(Lead.created_at.desc())
                .limit(query.limit)
                .offset(query.offset)
            )
            .scalars()
            .all()
        )
        return total, [self._to_view(row) for row in rows]

    def get(self, lead_id: str) -> LeadView | None:
        row = self._session.get(Lead, lead_id)
        return self._to_view(row) if row else None

    def update(
        self,
        lead_id: str,
        *,
        follow_status: str | None = None,
        remark: str | None = None,
    ) -> LeadView | None:
        row = self._session.get(Lead, lead_id)
        if row is None:
            return None
        if follow_status is not None:
            row.follow_status = LeadFollowStatus(follow_status)
        if remark is not None:
            row.remark = remark
        row.updated_at = now_cn_naive()
        self._session.commit()
        return self._to_view(row)

    @staticmethod
    def _to_view(row: Lead) -> LeadView:
        """展示形态：管理端要明文，同时保留脱敏串给招生侧复用。"""
        return LeadView(
            lead_id=row.lead_id,
            phone=row.phone,
            wechat=row.wechat,
            phone_masked=mask_phone(row.phone) if row.phone else None,
            wechat_masked=mask_wechat(row.wechat) if row.wechat else None,
            intent_direction=row.intent_direction,
            remark=row.remark,
            source=row.source,
            follow_status=(
                row.follow_status.value
                if hasattr(row.follow_status, "value")
                else str(row.follow_status)
            ),
            is_vip_reported=bool(row.is_vip_reported),
            created_at=row.created_at,
        )


class SqlConversationAudit:
    """`ConversationAuditPort` 实现：跨会话按时间倒序捞用户原话。

    条件全部下推 SQL（source / role / 时间），不在应用层过滤；
    只要 user 消息，assistant 回复不参与缺口判定。
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def recent_user_messages(
        self,
        *,
        limit: int,
        since: datetime | None = None,
    ) -> list[RecentUserMessage]:
        conditions = [
            ConversationMessage.source == MessageSource.SALES,
            ConversationMessage.role == MessageRole.USER,
        ]
        if since is not None:
            conditions.append(ConversationMessage.create_time >= since)

        rows = self._session.execute(
            select(
                ConversationMessage.conversation_id,
                ConversationMessage.user_id,
                ConversationMessage.message,
                ConversationMessage.create_time,
            )
            .where(*conditions)
            .order_by(ConversationMessage.create_time.desc())
            .limit(max(1, limit))
        ).all()
        return [
            RecentUserMessage(
                conversation_id=conversation_id,
                user_id=user_id,
                message=message,
                created_at=created_at,
            )
            for conversation_id, user_id, message, created_at in rows
        ]


class SqlConversationQuery:
    """`ConversationQueryPort` 实现：会话列表按 conversation_id 聚合。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list(
        self,
        *,
        source: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[int, list[ConversationSummary]]:
        conditions = []
        if source:
            conditions.append(ConversationMessage.source == source)

        total = self._session.execute(
            select(func.count(func.distinct(ConversationMessage.conversation_id))).where(*conditions)
        ).scalar_one()

        rows = self._session.execute(
            select(
                ConversationMessage.conversation_id,
                func.count(ConversationMessage.message_id),
                func.min(ConversationMessage.create_time),
                func.max(ConversationMessage.create_time),
            )
            .where(*conditions)
            .group_by(ConversationMessage.conversation_id)
            .order_by(func.max(ConversationMessage.create_time).desc())
            .limit(limit)
            .offset(offset)
        ).all()

        ids = [row[0] for row in rows]
        first_questions = self._first_questions(ids)
        return total, [
            ConversationSummary(
                conversation_id=cid,
                message_count=count,
                started_at=started,
                last_at=lasted,
                first_question=first_questions.get(cid),
            )
            for cid, count, started, lasted in rows
        ]

    def _first_questions(self, ids: list[str]) -> dict[str, str]:
        if not ids:
            return {}
        rows = self._session.execute(
            select(ConversationMessage.conversation_id, ConversationMessage.message)
            .where(
                ConversationMessage.conversation_id.in_(ids),
                ConversationMessage.role == MessageRole.USER,
            )
            .order_by(ConversationMessage.create_time)
        ).all()
        out: dict[str, str] = {}
        for cid, message in rows:
            out.setdefault(cid, message)
        return out

    def messages(self, conversation_id: str) -> list[MessageView]:
        rows = (
            self._session.execute(
                select(ConversationMessage)
                .where(ConversationMessage.conversation_id == conversation_id)
                .order_by(ConversationMessage.create_time)
            )
            .scalars()
            .all()
        )
        return [
            MessageView(
                role=row.role.value if hasattr(row.role, "value") else str(row.role),
                message=row.message,
                created_at=row.create_time,
            )
            for row in rows
        ]
