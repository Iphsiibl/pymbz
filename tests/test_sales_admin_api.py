"""管理端接口测试（FR-028，契约外）：线索列表/详情/更新、会话列表/详情。

自建 app + 依赖覆盖，不改 `api/`；数据直接写库，验证筛选下推与脱敏。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.handlers import register_exception_handlers
from contexts.sales_assistant.interface.routes import router
from shared.common.enums import LeadFollowStatus, MessageRole, MessageSource
from shared.common.util.date_util import now_cn_naive
from shared.infrastructure.db import get_session
from shared.infrastructure.db.models import ConversationMessage, Lead

BASE = "/api/v1/sales"


@dataclass
class Api:
    client: TestClient
    session: Session


@pytest.fixture
def api(session: Session) -> Api:
    now = now_cn_naive()
    session.add_all(
        [
            Lead(
                lead_id="lead_a",
                phone="13812345678",
                wechat=None,
                intent_direction="人工智能",
                remark="想周末班",
                source="sales_chat",
                follow_status=LeadFollowStatus.NEW,
                is_vip_reported=False,
                created_at=now,
                updated_at=now,
            ),
            Lead(
                lead_id="lead_b",
                phone=None,
                wechat="wx_helper",
                intent_direction="前端开发",
                remark="在职学习",
                source="sales_chat",
                follow_status=LeadFollowStatus.FOLLOWING,
                is_vip_reported=True,
                created_at=now - timedelta(hours=1),
                updated_at=now - timedelta(hours=1),
            ),
            ConversationMessage(
                message_id="msg_a1",
                conversation_id="conv_admin",
                role=MessageRole.USER,
                message="学费多少",
                source=MessageSource.SALES,
                create_time=now - timedelta(minutes=2),
            ),
            ConversationMessage(
                message_id="msg_a2",
                conversation_id="conv_admin",
                role=MessageRole.ASSISTANT,
                message="学费按当期标准执行。",
                source=MessageSource.SALES,
                create_time=now - timedelta(minutes=2),
            ),
            ConversationMessage(
                message_id="msg_b1",
                conversation_id="conv_other",
                role=MessageRole.USER,
                message="机器学习怎么学",
                source=MessageSource.SALES,
                create_time=now - timedelta(minutes=1),
            ),
        ]
    )
    session.commit()

    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(router, prefix=BASE)
    app.dependency_overrides[get_session] = lambda: session
    return Api(client=TestClient(app), session=session)


def test_leads_list_returns_plaintext_contact_for_admin(api: Api) -> None:
    """管理端展示完整联系方式（演示期显式豁免 §12.3）。"""
    body = api.client.get(f"{BASE}/leads").json()

    assert body["code"] == 0
    assert body["data"]["total"] == 2
    first = body["data"]["items"][0]
    assert first["leadId"] == "lead_a"
    assert first["phone"] == "13812345678"
    assert first["wechat"] is None


def test_leads_list_filters_push_down(api: Api) -> None:
    by_direction = api.client.get(f"{BASE}/leads", params={"direction": "前端开发"}).json()
    assert by_direction["data"]["total"] == 1

    vip = api.client.get(f"{BASE}/leads", params={"vip": "true"}).json()["data"]
    assert [item["leadId"] for item in vip["items"]] == ["lead_b"]

    status = api.client.get(f"{BASE}/leads", params={"status": "following"}).json()["data"]
    assert [item["leadId"] for item in status["items"]] == ["lead_b"]

    keyword = api.client.get(f"{BASE}/leads", params={"keyword": "周末"}).json()["data"]
    assert [item["leadId"] for item in keyword["items"]] == ["lead_a"]


def test_lead_detail_and_not_found(api: Api) -> None:
    body = api.client.get(f"{BASE}/leads/lead_b").json()
    assert body["data"]["wechat"] == "wx_helper"

    missing = api.client.get(f"{BASE}/leads/lead_x")
    assert missing.status_code == 404
    assert missing.json()["code"] == 10002


def test_patch_lead_updates_status_and_remark(api: Api) -> None:
    resp = api.client.patch(
        f"{BASE}/leads/lead_a",
        json={"followStatus": "converted", "remark": "已报名"},
    )

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["followStatus"] == "converted"
    assert data["remark"] == "已报名"

    stored = api.session.get(Lead, "lead_a")
    assert stored is not None and stored.follow_status is LeadFollowStatus.CONVERTED


def test_patch_lead_rejects_unknown_status(api: Api) -> None:
    resp = api.client.patch(f"{BASE}/leads/lead_a", json={"followStatus": "乱写"})

    assert resp.status_code == 422
    assert resp.json()["code"] == 10001


def test_conversations_are_grouped(api: Api) -> None:
    body = api.client.get(f"{BASE}/conversations").json()["data"]

    assert body["total"] == 2
    first = body["items"][0]
    assert first["conversationId"] == "conv_other"
    assert first["messageCount"] == 1
    assert first["firstQuestion"] == "机器学习怎么学"
    assert first["lastAt"].endswith("+08:00")


def test_conversation_messages_keep_role(api: Api) -> None:
    data = api.client.get(f"{BASE}/conversations/conv_admin").json()["data"]

    assert data["conversationId"] == "conv_admin"
    assert [m["role"] for m in data["messages"]] == ["user", "assistant"]
    assert data["messages"][1]["message"] == "学费按当期标准执行。"
