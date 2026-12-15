"""interface 层单测：两个 REST 接口（SA-08）。

`api/routes/sales.py` 归组长聚合，这里自建 app + 依赖覆盖做接口测试，不改 `api/`。
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.handlers import register_exception_handlers
from contexts.sales_assistant.infrastructure.catalog import CategoryTreeCache, SqlCourseCatalog
from contexts.sales_assistant.infrastructure.memory import MemoryStoreAdapter
from contexts.sales_assistant.infrastructure.reply import LLMReplyComposer
from contexts.sales_assistant.interface.dependencies import (
    get_catalog,
    get_composer,
    get_faq_index,
    get_memory,
)
from contexts.sales_assistant.interface.routes import router
from shared.common.enums import MessageRole, MessageSource
from shared.common.exception.codes import ErrorCode
from shared.infrastructure.db import get_session
from shared.infrastructure.db.models import (
    Chapter,
    ConversationMessage,
    Lead,
    Video,
)
from shared.infrastructure.db.models import (
    Course as CourseModel,
)
from shared.infrastructure.llm.fake_adapter import FakeLLMAdapter

CHAT_URL = "/api/v1/sales/chat"
LEADS_URL = "/api/v1/sales/leads"
UNMATCHED_URL = "/api/v1/sales/unmatched-queries"


@dataclass
class Api:
    client: TestClient
    app: FastAPI
    session: Session


def _seed(session: Session) -> None:
    session.add(
        CourseModel(
            course_id="course_001",
            title="机器学习入门",
            subject_level1="人工智能",
            subject_level2="机器学习",
            description="从零入门机器学习",
        )
    )
    session.flush()
    session.add(Chapter(chapter_id="chap_001", course_id="course_001", title="第 1 章"))
    session.flush()
    session.add_all(
        [
            Video(
                video_id="vid_01",
                chapter_id="chap_001",
                course_id="course_001",
                title="1.1 概述",
                duration_seconds=1500,
            ),
            Video(
                video_id="vid_02",
                chapter_id="chap_001",
                course_id="course_001",
                title="1.2 过拟合",
                duration_seconds=1800,
            ),
            Video(
                video_id="vid_03",
                chapter_id="chap_001",
                course_id="course_001",
                title="1.3 指标",
                duration_seconds=2100,
            ),
        ]
    )
    session.commit()


@pytest.fixture
def api(session: Session) -> Api:
    _seed(session)
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(router, prefix="/api/v1/sales")
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_catalog] = lambda: SqlCourseCatalog(
        session, cache=CategoryTreeCache()
    )
    app.dependency_overrides[get_memory] = lambda: MemoryStoreAdapter()
    return Api(client=TestClient(app), app=app, session=session)


def test_chat_returns_contract_envelope_and_records_two_messages(api: Api) -> None:
    resp = api.client.post(CHAT_URL, json={"conversationId": "conv_api_1", "message": "我想学编程"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == int(ErrorCode.OK)
    assert body["message"] == "ok"

    data = body["data"]
    assert set(data) == {
        "conversationId",
        "reply",
        "intent",
        "courses",
        "needLead",
        "recorded",
    }
    assert data["conversationId"] == "conv_api_1"
    assert "四个方向" in data["reply"]
    assert data["intent"] == {"level1": None, "level2": None, "clarified": False}
    assert data["courses"] == []
    assert data["needLead"] is False
    assert data["recorded"] is True

    rows = api.session.execute(select(ConversationMessage)).scalars().all()
    assert len(rows) == 2
    assert all(row.conversation_id == "conv_api_1" for row in rows)


def test_chat_multi_turn_recommends_courses_with_duration(api: Api) -> None:
    api.client.post(CHAT_URL, json={"conversationId": "conv_api_2", "message": "我想学人工智能"})

    resp = api.client.post(CHAT_URL, json={"conversationId": "conv_api_2", "message": "机器学习"})

    data = resp.json()["data"]
    assert data["intent"] == {"level1": "人工智能", "level2": "机器学习", "clarified": True}
    assert data["courses"] == [
        {
            "courseId": "course_001",
            "title": "机器学习入门",
            "durationSeconds": 5400,
            "cover": None,
            "description": "从零入门机器学习",
        }
    ]
    assert data["needLead"] is True


def test_chat_requires_conversation_id(api: Api) -> None:
    resp = api.client.post(CHAT_URL, json={"message": "我想学编程"})

    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == int(ErrorCode.VALIDATION_ERROR)
    assert body["data"]


def test_chat_rejects_blank_message(api: Api) -> None:
    resp = api.client.post(CHAT_URL, json={"conversationId": "conv_api_3", "message": "   "})

    assert resp.status_code == 422
    assert resp.json()["code"] == int(ErrorCode.VALIDATION_ERROR)


def test_leads_without_contact_returns_50002(api: Api) -> None:
    resp = api.client.post(
        LEADS_URL,
        json={"phone": None, "wechat": None, "conversationId": "conv_api_4", "remark": "想了解"},
    )

    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == int(ErrorCode.SALES_LEAD_INVALID)
    assert body["data"] is None
    assert api.session.execute(select(Lead)).scalars().all() == []


def test_leads_with_blank_values_returns_50002(api: Api) -> None:
    resp = api.client.post(LEADS_URL, json={"phone": "   ", "wechat": "  "})

    assert resp.status_code == 422
    assert resp.json()["code"] == int(ErrorCode.SALES_LEAD_INVALID)


def test_leads_created_returns_beijing_time(api: Api) -> None:
    resp = api.client.post(
        LEADS_URL,
        json={
            "phone": "138-1234-5678",
            "intentDirection": "人工智能",
            "remark": "希望周末班",
            "conversationId": "conv_api_4",
        },
    )

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["leadId"].startswith("lead_")
    assert data["createdAt"].endswith("+08:00")

    row = api.session.get(Lead, data["leadId"])
    assert row is not None
    assert row.phone == "13812345678"
    assert row.source == "sales_chat"


def test_chat_uses_llm_reply_when_it_passes_rules(api: Api) -> None:
    text = "人工智能方向的机器学习有《机器学习入门》，讲监督学习与模型评估，可以留个联系方式详聊。"
    api.app.dependency_overrides[get_composer] = lambda: LLMReplyComposer(
        FakeLLMAdapter(responses=[text])
    )

    resp = api.client.post(CHAT_URL, json={"conversationId": "conv_api_5", "message": "机器学习"})

    assert resp.json()["data"]["reply"] == text


def test_chat_degrades_to_fallback_when_llm_output_is_unusable(api: Api) -> None:
    # FakeLLMAdapter 默认返回 "{}"，长度不足，触发兜底话术
    resp = api.client.post(CHAT_URL, json={"conversationId": "conv_api_6", "message": "机器学习"})

    data = resp.json()["data"]
    assert "机器学习入门" in data["reply"]
    assert "课时" not in data["reply"]
    assert "价格" not in data["reply"]


# ---------------------------------------------------------------- 流式对话 SSE 路由
STREAM_URL = "/api/v1/sales/chat/stream"


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    """把 SSE 响应文本解析成 (event, data) 列表。"""
    events = []
    for frame in text.strip().split("\n\n"):
        name, data = "", ""
        for line in frame.splitlines():
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                import json as _json

                data = _json.loads(line[5:].strip())
        if name:
            events.append((name, data))
    return events


def test_chat_stream_emits_delta_and_done(api: Api) -> None:
    """SSE 路由：逐块 delta + 末尾 done，事件帧格式正确。"""
    text = "人工智能方向的机器学习有《机器学习入门》，讲监督学习与模型评估，可以留个联系方式详聊。"
    api.app.dependency_overrides[get_composer] = lambda: LLMReplyComposer(
        FakeLLMAdapter(responses=[text])
    )
    resp = api.client.post(
        STREAM_URL, json={"conversationId": "conv_stream_1", "message": "机器学习"}
    )

    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    events = _parse_sse(resp.text)
    names = [name for name, _ in events]
    assert "delta" in names and names[-1] == "done"
    streamed = "".join(data["text"] for name, data in events if name == "delta")
    assert streamed == text
    assert events[-1][1]["reply"] == text
    assert "courses" in events[-1][1]


def test_chat_stream_replace_when_llm_unusable(api: Api) -> None:
    """LLM 不可用（默认返回 '{}'）→ replace 事件覆盖，done.reply 为合规兜底。"""
    resp = api.client.post(
        STREAM_URL, json={"conversationId": "conv_stream_2", "message": "机器学习"}
    )

    events = _parse_sse(resp.text)
    names = [name for name, _ in events]
    assert "replace" in names and names[-1] == "done"
    done = events[-1][1]
    assert "课时" not in done["reply"]
    assert "机器学习入门" in done["reply"]


# ---------------------------------------------------------------- 未命中问题清单


class _EmptyFaq:
    """知识库一条都命不中：模拟「用户问了但 FAQ 没覆盖」。"""

    def search(self, query: str):  # noqa: ANN201 - 测试替身
        return None

    def search_topk(self, query: str, *, raw: str | None = None, k: int = 3):
        return []


def test_unmatched_queries_reports_questions_kb_cannot_answer(api: Api) -> None:
    api.app.dependency_overrides[get_faq_index] = lambda: _EmptyFaq()
    api.session.add_all(
        [
            ConversationMessage(
                message_id="msg_u1",
                conversation_id="conv_audit_1",
                role=MessageRole.USER,
                message="你们有线下班吗",
                source=MessageSource.SALES,
            ),
            ConversationMessage(
                message_id="msg_u2",
                conversation_id="conv_audit_1",
                role=MessageRole.ASSISTANT,
                message="我们目前是线上课程。",
                source=MessageSource.SALES,
            ),
            ConversationMessage(
                message_id="msg_u3",
                conversation_id="conv_audit_2",
                role=MessageRole.USER,
                message="你好",
                source=MessageSource.SALES,
            ),
        ]
    )
    api.session.commit()

    resp = api.client.get(UNMATCHED_URL)

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["scanned"] == 2  # 只回捞 user 消息
    assert data["audited"] == 1  # 寒暄不进审计
    assert data["total"] == 1
    item = data["items"][0]
    assert item["query"] == "你们有线下班吗"
    assert item["count"] == 1
    assert item["lastAt"].endswith("+08:00")


def test_unmatched_queries_clamps_paging(api: Api) -> None:
    """参数越界一律收进安全范围，别让一个 query 参数打爆 embedding 配额。"""
    api.app.dependency_overrides[get_faq_index] = lambda: _EmptyFaq()
    data = api.client.get(UNMATCHED_URL, params={"limit": 9999, "days": 999, "scan": 99999}).json()[
        "data"
    ]
    assert data["days"] == 90
    assert data["total"] == 0
