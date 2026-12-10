"""会话记录仓储（infrastructure 层）。

写 conversation_message（source=teaching），一次答疑两条（user + assistant），
assistant 记录携带 sources（JSON）。会话 ID / 前端生成，userId 存 studentId。
"""
from __future__ import annotations

from uuid import uuid4

from sqlalchemy.orm import Session

from contexts.teaching_assistant.domain.models import SourceRef
from contexts.teaching_assistant.domain.ports import ConversationRepositoryPort
from shared.common.enums import MessageRole, MessageSource
from shared.common.util.date_util import utc_now_naive
from shared.infrastructure.db.models import ConversationMessage


class SqlConversationRepository(ConversationRepositoryPort):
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
