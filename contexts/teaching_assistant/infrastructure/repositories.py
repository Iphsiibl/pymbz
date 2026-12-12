"""会话记录仓储（infrastructure 层）。

写 conversation_message（source=teaching），一次答疑两条（user + assistant），
assistant 记录携带 sources（JSON）。会话 ID / 前端生成，userId 存 studentId。
"""
from __future__ import annotations

from uuid import uuid4

from sqlalchemy.orm import Session

from contexts.teaching_assistant.domain.models import (
    ConversationMessageItem, ConversationSummary, SourceRef,
)
from contexts.teaching_assistant.domain.ports import (
    ConversationQueryPort, ConversationRepositoryPort,
)
from shared.common.enums import MessageRole, MessageSource
from shared.common.util.date_util import utc_now_naive
from shared.infrastructure.db.models import ConversationMessage


class SqlConversationRepository(ConversationRepositoryPort, ConversationQueryPort):
    """会话仓储：写（save_turn）+ 读（list_conversations / list_messages）。

    会话列表不建独立表，直接从 conversation_message 按 conversation_id 归组，
    与后台 ADM-06 口径一致；标题取首条 user 消息，时间取组内最新消息。
    """

    TITLE_LIMIT = 24

    def __init__(self, session: Session):
        self.session = session

    def save_turn(self, *, conversation_id: str, user_id: str,
                  question: str, answer: str,
                  sources: list[SourceRef]) -> None:
        now = utc_now_naive()
        self.session.add(ConversationMessage(
            message_id=f"msg_{uuid4().hex[:16]}",
            conversation_id=conversation_id,
            user_id=user_id or None,
            role=MessageRole.USER,
            message=question,
            source=MessageSource.TEACHING,
            sources=None,
            create_time=now,
        ))
        # 落库 sources 用 camelCase（与 API 契约/前端一致）
        sources_json = [
            {
                "chapterId": s.chapter_id,
                "chapterTitle": s.chapter_title,
                "videoId": s.video_id,
                "anchor": s.anchor,
                "excerpt": s.excerpt,
                "score": s.score,
                "docTitle": s.doc_title,
            }
            for s in sources
        ]
        self.session.add(ConversationMessage(
            message_id=f"msg_{uuid4().hex[:16]}",
            conversation_id=conversation_id,
            user_id=user_id or None,
            role=MessageRole.ASSISTANT,
            message=answer,
            source=MessageSource.TEACHING,
            sources=sources_json or None,
            create_time=now,
        ))
        self.session.commit()

    # ---------- 查询：会话列表 / 详情（按 conversation_id 归组，不建新表） ----------
    def list_conversations(self, *, user_id: str) -> list[ConversationSummary]:
        rows = (self.session.query(ConversationMessage)
                .filter(ConversationMessage.source == MessageSource.TEACHING)
                .filter(ConversationMessage.user_id == user_id)
                .order_by(ConversationMessage.create_time)
                .all())
        grouped: dict[str, list[ConversationMessage]] = {}
        for row in rows:
            grouped.setdefault(row.conversation_id, []).append(row)

        summaries = []
        for conv_id, msgs in grouped.items():
            first_user = next((m.message for m in msgs if m.role == MessageRole.USER), "")
            title = first_user.strip().replace("\n", " ")
            if len(title) > self.TITLE_LIMIT:
                title = title[:self.TITLE_LIMIT] + "…"
            summaries.append(ConversationSummary(
                conversation_id=conv_id,
                title=title or "（无标题会话）",
                message_count=len(msgs),
                last_time=max(m.create_time for m in msgs),
            ))
        summaries.sort(key=lambda s: s.last_time, reverse=True)
        return summaries

    def list_messages(self, *, conversation_id: str) -> list[ConversationMessageItem]:
        rows = (self.session.query(ConversationMessage)
                .filter(ConversationMessage.conversation_id == conversation_id)
                .filter(ConversationMessage.source == MessageSource.TEACHING)
                .order_by(ConversationMessage.create_time)
                .all())
        return [
            ConversationMessageItem(
                role=row.role.value if hasattr(row.role, "value") else str(row.role),
                message=row.message,
                sources=row.sources,
                create_time=row.create_time,
            )
            for row in rows
        ]
