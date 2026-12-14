from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime

import bcrypt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.main import app
from shared.infrastructure.db import get_session
from shared.infrastructure.db.models import (
    AdminUser,
    ConversationMessage,
    Lead,
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
)

ADMIN = "/api/v1/admin"
MOBILE = "139" + "1234" + "5678"


def add_examples(session: Session) -> None:
    session.add(Lead(lead_id="lead-a", phone=MOBILE, intent_direction="Java", remark=MOBILE))
    for source in ("sales", "teaching"):
        session.add(
            ConversationMessage(
                message_id=source,
                source=source,
                user_id="test",
                conversation_id="same",
                role="user",
                message="咨询 " + MOBILE,
            )
        )
    session.add(
        PracticeSession(
            practice_id="old",
            student_id="test",
            session_type="practice",
            course_title="Java",
            status="submitted",
        )
    )
    session.flush()
    session.add(
        PracticeQuestion(
            question_id="question-a",
            practice_id="old",
            question_type="essay",
            content={"stem": "接口和抽象类的区别是什么？"},
            reference_answer={"text": "private"},
        )
    )
    session.flush()
    session.add(
        PracticeAnswer(
            answer_id="answer-a",
            practice_id="old",
            student_id="test",
            question_id="question-a",
            answer_content="历史作答",
        )
    )
    session.commit()


@pytest.fixture
def console(session: Session) -> Iterator[TestClient]:
    hashed = bcrypt.hashpw(b"test-only-pass", bcrypt.gensalt(4)).decode()
    for role in ("sales", "teacher", "admin"):
        session.add(AdminUser(admin_id=role, username=role, role=role, password_hash=hashed))
    add_examples(session)
    app.dependency_overrides[get_session] = lambda: session
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_session)


def authorize(client: TestClient, role: str) -> None:
    response = client.post(ADMIN + "/login", json={"username": role, "password": "test-only-pass"})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    client.headers["Authorization"] = "Bearer " + response.json()["data"]["token"]


def test_independent_login_and_disable(console: TestClient, session: Session) -> None:
    assert console.get(ADMIN + "/me").status_code == 401
    assert console.get("/api/v1/sales/leads").status_code == 405
    assert console.get("/api/v1/sales/conversations").status_code == 404
    assert (
        console.post(ADMIN + "/login", json={"username": "admin", "password": "bad"}).status_code
        == 401
    )
    console.headers["Authorization"] = "Bearer invalid"
    assert console.get(ADMIN + "/summary").status_code == 401
    authorize(console, "admin")
    assert console.get(ADMIN + "/me").json()["data"]["role"] == "admin"
    assert console.get("/api/v1/me/courses").status_code == 401
    session.get(AdminUser, "admin").enabled = False
    session.commit()
    assert console.get(ADMIN + "/me").status_code == 401


def test_sales_isolation(console: TestClient) -> None:
    authorize(console, "sales")
    assert console.get(ADMIN + "/questions").status_code == 403
    assert console.get(ADMIN + "/courses").status_code == 403
    assert console.get(ADMIN + "/conversations/same?source=teaching").status_code == 403
    overview = console.get(ADMIN + "/summary").json()["data"]
    assert set(overview) == {"leads", "conversations"}
    assert overview["conversations"]["total"] == 1
    assert console.get(ADMIN + "/conversations?q=test").json()["data"]["total"] == 1
    messages = console.get(ADMIN + "/conversations/same?source=sales")
    assert messages.json()["data"]["total"] == 1 and MOBILE in messages.text
    rows = console.get(ADMIN + "/leads?q=Java&status=new&vip=false&source=sales_chat")
    assert MOBILE in rows.text
    assert (
        console.patch(
            ADMIN + "/leads/lead-a", json={"status": "following", "remark": "约定回访"}
        ).status_code
        == 200
    )
    assert (
        console.get(ADMIN + "/leads?status=following").json()["data"]["items"][0]["remark"]
        == "约定回访"
    )


def test_teaching_and_history(console: TestClient, session: Session) -> None:
    from scripts.course_materials import seed_course_materials
    from scripts.seed import seed_upstream_courses

    seed_course_materials(session, seed_upstream_courses(session))
    session.commit()
    authorize(console, "teacher")
    assert console.get(ADMIN + "/leads").status_code == 403
    assert console.get(ADMIN + "/conversations").status_code == 403
    assert console.patch(ADMIN + "/leads/lead-a", json={"status": "closed"}).status_code == 403
    assert console.get(ADMIN + "/summary").json()["data"]["courses"]["lessons"] == 39
    courses = console.get(ADMIN + "/courses?q=JavaSE&direction=后端&subject=Java").json()["data"]
    assert courses["total"] == 6
    details = console.get(ADMIN + "/courses/" + courses["items"][0]["id"]).json()["data"]
    assert details["chapters"][0]["lessons"][0]["content"]
    assert console.get(ADMIN + "/courses/not-found").status_code == 404
    questions = console.get(ADMIN + "/questions?q=Java&kind=essay&status=active")
    assert questions.json()["data"]["total"] == 1 and "private" not in questions.text
    assert (
        console.patch(ADMIN + "/questions/question-a", json={"status": "deprecated"}).status_code
        == 200
    )
    assert console.get(ADMIN + "/questions?status=active").json()["data"]["total"] == 0
    assert session.get(PracticeAnswer, "answer-a").answer_content == "历史作答"


def test_admin_separates_sources(console: TestClient) -> None:
    authorize(console, "admin")
    data = console.get(ADMIN + "/conversations?start=2000-01-01&end=2099-01-01").json()["data"]
    assert data["total"] == 2
    assert console.get(ADMIN + "/conversations?start=2025-01-01&end=2024-01-01").status_code == 422
    assert console.get(ADMIN + "/conversations/same?source=teaching").json()["data"]["total"] == 1
    keys = {item["source"]: item["conversationKey"] for item in data["items"]}
    assert keys["sales"] != keys["teaching"]
    path = ADMIN + "/conversations/by-message/" + keys["teaching"]
    assert console.get(path + "?source=teaching").json()["data"]["total"] == 1
    assert console.get(path + "?source=sales").status_code == 404
    assert console.get(ADMIN + "/conversations/by-message/bad?source=sales").status_code == 404
    assert (
        console.patch(ADMIN + "/questions/question-a", json={"status": "invalid"}).status_code
        == 422
    )
    authorize(console, "sales")
    assert console.get(path + "?source=teaching").status_code == 403


def test_conversation_anchor_and_student_filter(console: TestClient, session: Session) -> None:
    authorize(console, "sales")
    for key, role, uid, day in [
        ("z_user", "user", "stu-a", 10),
        ("a_answer_" + MOBILE, "assistant", None, 10),
        ("b_reply", "assistant", None, 11),
    ]:
        session.add(
            ConversationMessage(
                message_id=key,
                conversation_id="咨询/#?" + MOBILE,
                user_id=uid,
                source="sales",
                role=role,
                message="咨询",
                create_time=datetime(2026, 12, day, 8),
                sources=[{"excerpt": int(MOBILE)}],
            )
        )
    session.commit()
    result = console.get(ADMIN + "/conversations?q=stu-a&start=2026-12-11")
    assert MOBILE in result.text
    (summary,) = result.json()["data"]["items"]
    assert summary["count"] == 3
    assert summary["id"] == "咨询/#?" + MOBILE
    assert summary["updatedAt"].startswith("2026-12-11")
    path = ADMIN + "/conversations/by-message/" + summary["conversationKey"]
    detail = console.get(path, params={"source": "sales"})
    assert MOBILE in detail.text
    items = detail.json()["data"]["items"]
    assert [m["id"] for m in items] == ["z_user", "a_answer_" + MOBILE, "b_reply"]
    assert items[0]["sources"][0]["excerpt"] == int(MOBILE)


def test_lead_uuid_remains_editable_when_digits_look_like_a_phone(
    console: TestClient, session: Session
) -> None:
    key = "lead_" + MOBILE + "a4aaa8aaafedcfedcfedc"
    session.add(Lead(lead_id=key, phone=MOBILE, remark=MOBILE))
    session.commit()
    authorize(console, "sales")
    result = console.get(ADMIN + "/leads", params={"q": key}).json()["data"]["items"][0]
    assert result["phone"] == result["remark"] == MOBILE
    assert result["id"] == key
    updated = console.patch(ADMIN + "/leads/" + result["id"], json={"status": "following"})
    assert updated.status_code == 200 and updated.json()["data"]["id"] == key


def test_contact_info_is_plain_in_remarks(console: TestClient) -> None:
    authorize(console, "sales")
    long_id = "1947866074820304898"
    spaced = MOBILE[:3] + "  " + MOBILE[3:5] + "-" + MOBILE[5:7] + "－" + MOBILE[7:]
    result = console.patch(
        ADMIN + "/leads/lead-a",
        json={"status": "following", "remark": f"课程 {long_id}，电话 +86 {spaced}"},
    )
    assert result.json()["data"]["remark"] == f"课程 {long_id}，电话 +86 {spaced}"


def test_create_and_disable_admin(
    session: Session, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from sqlalchemy import select

    from scripts import admin_user
    from shared.infrastructure.auth.passwords import verify_password
    from shared.infrastructure.db import session as sessions

    monkeypatch.setattr(
        "shared.infrastructure.db.SessionLocal", sessions.sessionmaker(session.get_bind())
    )
    monkeypatch.setattr("sys.argv", ["admin_user", "operator", "--role", "admin"])
    monkeypatch.setattr(admin_user.getpass, "getpass", lambda _: "test-create-pass")
    admin_user.main()
    output = capsys.readouterr().out
    assert "登录用户名  operator" in output and "权限角色    admin" in output
    assert "/admin/login" in output and "test-create-pass" not in output
    row = session.scalar(select(AdminUser))
    assert row and row.role == "admin" and verify_password("test-create-pass", row.password_hash)
    assert row.password_hash not in output
    app.dependency_overrides[get_session] = lambda: session
    try:
        with TestClient(app) as client:
            credentials = {"username": "operator", "password": "test-create-pass"}
            login = client.post(ADMIN + "/login", json=credentials)
            assert login.status_code == 200
            assert login.json()["data"]["username"] == "operator"
            assert login.json()["data"]["role"] == "admin"
            credentials["username"] = "admin"
            assert client.post(ADMIN + "/login", json=credentials).status_code == 401
    finally:
        app.dependency_overrides.pop(get_session)
    with pytest.raises(SystemExit):
        admin_user.main()
    monkeypatch.setattr("sys.argv", ["admin_user", "operator", "--disable"])
    admin_user.main()
    session.refresh(row)
    assert not row.enabled


def test_unmatched_queries_route_requires_conversations_permission(
    console: TestClient,
) -> None:
    """跨领域管理扩展：走 admin 鉴权，权限位与「会话抽检」一致（teacher 无权限）。"""
    from contexts.sales_assistant.interface.dependencies import get_unmatched_use_case

    class FakeUseCase:
        def execute(self, params):  # noqa: ANN001, ANN202 - 测试替身
            return {
                "total": 1,
                "items": [
                    {
                        "query": "你们有线下班吗",
                        "count": 2,
                        "lastAt": "2026-12-14T21:30:00+08:00",
                        "conversationId": "conv_1",
                        "level1": None,
                        "action": "answer_faq",
                    }
                ],
                "scanned": 5,
                "audited": 3,
                "candidates": 1,
                "days": params.days,
            }

    assert console.get(ADMIN + "/unmatched").status_code == 401

    app.dependency_overrides[get_unmatched_use_case] = FakeUseCase
    try:
        authorize(console, "teacher")
        assert console.get(ADMIN + "/unmatched").status_code == 403

        authorize(console, "sales")
        result = console.get(ADMIN + "/unmatched", params={"limit": 9999})
        assert result.status_code == 200
        data = result.json()["data"]
        assert data["page"] == 1
        assert data["pageSize"] == 200  # 越界参数收进上限
        assert data["items"][0]["query"] == "你们有线下班吗"
        assert data["scanned"] == 5
    finally:
        app.dependency_overrides.pop(get_unmatched_use_case)
