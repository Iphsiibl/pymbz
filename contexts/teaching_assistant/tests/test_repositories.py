from __future__ import annotations

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from contexts.teaching_assistant.infrastructure.repositories import SqlConversationRepository
from contexts.teaching_assistant.domain.models import SourceRef
from shared.common.enums import MessageRole, MessageSource
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models import ConversationMessage  # noqa: F401 注册表
from shared.common.util.date_util import utc_now_naive


def test_save_turn_writes_two_rows_with_sources():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    repo = SqlConversationRepository(session)
    src = SourceRef("chap_1", "第1章", "vid_1", "# 标题", "摘录", 0.9)
    repo.save_turn(conversation_id="conv_1", user_id="stu_1",
                   question="问题？", answer="答案", sources=[src])

    rows = session.execute(select(ConversationMessage)).scalars().all()
    assert len(rows) == 2
    user = [r for r in rows if r.role == MessageRole.USER][0]
    assistant = [r for r in rows if r.role == MessageRole.ASSISTANT][0]
    assert user.message == "问题？"
    assert user.sources is None
    assert assistant.message == "答案"
    assert assistant.source == MessageSource.TEACHING
    assert assistant.sources[0]["chapterId"] == "chap_1"
    assert assistant.user_id == "stu_1"
    session.close()
