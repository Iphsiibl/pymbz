"""会话与线索仓储（SA-07）。

- `conversation_message`：一次对话落两条（user + assistant），`source=sales`（FR-006 :383）；
- `lead`：留资落库，phone 明文存、展示靠 domain 的脱敏串（§12.3 :807-814）；
- 主键由这里生成（`String(64)`，业务上自己保证唯一）。
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from contexts.sales_assistant.domain.lead import LeadDraft
from contexts.sales_assistant.domain.ports import LeadRecord
from shared.common.enums import MessageRole, MessageSource
from shared.common.util.date_util import utc_now_naive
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
        now = utc_now_naive()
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
        now = utc_now_naive()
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
