from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from contexts.teaching_assistant.infrastructure.repositories import SqlConversationRepository
from contexts.teaching_assistant.interface.routes import (
    get_conversation_messages, list_conversations,
)
from shared.common.enums import MessageRole, MessageSource
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models import ConversationMessage  # noqa: F401


def _repo_with_rows():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    base = datetime(2026, 12, 11, 10, 0, 0)
    rows = [
        # conv_a：一问一答，较早
        ("m1", "conv_a", "stu_1", MessageRole.USER, "什么是 RAG？", None, base),
        ("m2", "conv_a", "stu_1", MessageRole.ASSISTANT, "RAG 是检索增强生成", [], base + timedelta(seconds=1)),
        # conv_b：另一会话，较新，长标题需截断
        ("m3", "conv_b", "stu_1", MessageRole.USER, "向量检索和关键词检索有什么区别？这是一句很长的问题", None, base + timedelta(hours=1)),
        ("m4", "conv_b", "stu_1", MessageRole.ASSISTANT, "向量检索按语义相似度召回", [{"docTitle": "12_RAG与向量检索"}], base + timedelta(hours=1, seconds=1)),
        # 别的学员、别的来源，不应出现
        ("m5", "conv_c", "stu_2", MessageRole.USER, "别人的问题", None, base + timedelta(hours=2)),
        ("m6", "conv_sales", "stu_1", MessageRole.USER, "客服问题", None, base + timedelta(hours=3)),
        # 游客会话（未登录，user_id 为 NULL）：不应出现在任何人的列表里
        ("m7", "conv_guest", None, MessageRole.USER, "游客的问题", None, base + timedelta(hours=4)),
        ("m8", "conv_guest", None, MessageRole.ASSISTANT, "游客的回答", [], base + timedelta(hours=4, seconds=1)),
    ]
    for mid, cid, uid, role, msg, sources, ts in rows:
        source = MessageSource.SALES if cid == "conv_sales" else MessageSource.TEACHING
        session.add(ConversationMessage(
            message_id=mid, conversation_id=cid, user_id=uid,
            role=role, message=msg, source=source, sources=sources, create_time=ts,
        ))
    session.commit()
    return session, SqlConversationRepository(session)


def test_list_conversations_groups_and_orders():
    session, repo = _repo_with_rows()
    items = repo.list_conversations(user_id="stu_1")
    assert [s.conversation_id for s in items] == ["conv_b", "conv_a"]  # 按最新时间倒序
    assert all(s.message_count == 2 for s in items)
    assert items[0].title == "向量检索和关键词检索有什么区别？这是一句很长的问题"[:24] + "…"
    assert items[1].title == "什么是 RAG？"
    session.close()


def test_list_conversations_excludes_other_users_and_sources():
    session, repo = _repo_with_rows()
    ids = {s.conversation_id for s in repo.list_conversations(user_id="stu_1")}
    assert ids == {"conv_a", "conv_b"}
    session.close()


def test_list_messages_keeps_sources_in_order():
    session, repo = _repo_with_rows()
    msgs = repo.list_messages(conversation_id="conv_b")
    assert [m.role for m in msgs] == ["user", "assistant"]
    assert msgs[0].message.startswith("向量检索和关键词")
    assert msgs[1].sources == [{"docTitle": "12_RAG与向量检索"}]
    session.close()


def test_guest_conversation_not_listed_to_anyone():
    """游客会话（user_id=NULL）不出现在任何人的列表：仓储按 user_id 过滤，NULL 不匹配。"""
    session, repo = _repo_with_rows()
    for user_id in ("stu_1", "stu_2", ""):
        ids = {s.conversation_id for s in repo.list_conversations(user_id=user_id)}
        assert "conv_guest" not in ids
    session.close()


def test_route_guest_conversations_returns_empty_list():
    """游客请求历史会话列表（studentId 为空）：直接返回空列表，不报 422 也不串别人的会话。"""
    session, repo = _repo_with_rows()
    listed = list_conversations(studentId="", repo=repo)
    assert listed["code"] == 0
    assert listed["data"]["conversations"] == []
    session.close()


def test_routes_return_ok_envelope():
    session, repo = _repo_with_rows()
    listed = list_conversations(studentId="stu_1", repo=repo)
    assert listed["code"] == 0
    assert [c["conversationId"] for c in listed["data"]["conversations"]] == ["conv_b", "conv_a"]
    assert "lastTime" in listed["data"]["conversations"][0]

    detail = get_conversation_messages(conversation_id="conv_a", repo=repo)
    assert detail["code"] == 0
    assert detail["data"]["conversationId"] == "conv_a"
    assert len(detail["data"]["messages"]) == 2
    assert "createTime" in detail["data"]["messages"][0]
    session.close()
