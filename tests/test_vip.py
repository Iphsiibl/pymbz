from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.main import app
from contexts.platform.application.service import ListCourseVideosUseCase, SaveVideoProgressUseCase
from contexts.platform.domain.membership import add_months, next_period
from contexts.platform.domain.models import CourseKnowledge, KnowledgePoint
from contexts.platform.infrastructure import membership
from contexts.platform.infrastructure.purchase_repository import SqlCoursePurchaseRepository
from contexts.self_practice.interface.dependencies import get_graph
from shared.common.exception import NotFoundError
from shared.infrastructure.auth.dependencies import token_service
from shared.infrastructure.db import get_session
from shared.infrastructure.db.models import (
    Course,
    Student,
    StudentVideoProgress,
    Video,
    VipPlan,
    VipSubscription,
)

VIP = "/api/v1/me/vip"
COURSE = "/api/v1/me/courses/c1"
LIBRARY = "/api/v1/me/learning-courses"


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    session.add_all(
        [
            Student(student_id="one", mobile="13900000001", password_hash="unused"),
            Student(student_id="two", mobile="13900000002", password_hash="unused"),
            Course(course_id="c1", title="Test"),
            Course(course_id="c2", title="Test2"),
        ]
    )
    session.commit()
    app.dependency_overrides[get_session] = lambda: session
    try:
        with TestClient(app) as c:
            c.headers["Authorization"] = "Bearer " + token_service().issue(student_id="one")
            yield c
    finally:
        app.dependency_overrides.pop(get_session)


def test_plans_and_auth(client: TestClient, session: Session) -> None:
    client.headers.pop("Authorization")
    plans = client.get("/api/v1/catalog/vip/plans").json()["data"]["plans"]
    assert [p["priceFen"] for p in plans] == [590000, 1490000, 4990000, 490000]
    assert client.post(VIP, json={"planCode": "month"}).status_code == 401
    assert client.get(COURSE + "/study").status_code == 401
    assert session.query(VipSubscription).count() == 0


def test_expiry_and_ownership(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime(2028, 1, 31, 10)
    monkeypatch.setattr(membership, "cn_now_naive", lambda: now)
    assert client.get(COURSE + "/study").json()["data"]["source"] is None
    assert client.post(VIP, json={"planCode": "year", "priceFen": 0}).status_code >= 400
    assert client.post(VIP, json={"planCode": "unknown"}).status_code == 404
    session.get(VipPlan, "year").enabled = False
    session.commit()
    assert client.post(VIP, json={"planCode": "year"}).status_code == 404
    for _ in range(2):
        sub = client.post(VIP, json={"planCode": "month"}).json()["data"]["current"]
        assert sub["periodEnd"] == "2028-02-29T10:00:00+08:00"
    assert session.query(VipSubscription).count() == 1
    assert client.post(VIP, json={"planCode": "quarter"}).status_code == 409
    assert client.get("/api/v1/me/profile").json()["data"]["vipLevel"] == 1
    assert client.get(COURSE + "/study").json()["data"]["source"] == "vip"
    assert client.get(COURSE + "/purchase").json()["data"]["purchased"] is False
    assert client.post(COURSE + "/purchase").status_code == 200
    now = datetime(2028, 2, 29, 10)
    assert client.get(VIP).json()["data"]["current"] is None
    assert client.get("/api/v1/me/profile").json()["data"]["vipLevel"] == 0
    assert client.get(COURSE + "/study").json()["data"]["source"] == "purchase"
    assert client.get("/api/v1/me/courses/c2/study").json()["data"]["source"] is None
    result = client.post(VIP, json={"planCode": "quarter"}).json()["data"]
    assert result["current"]["periodEnd"].startswith("2028-05-29")
    assert len(result["history"]) == 2


def test_continuous_cancel(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime(2027, 1, 31)
    monkeypatch.setattr(membership, "cn_now_naive", lambda: now)
    sub = client.post(VIP, json={"planCode": "continuous"}).json()["data"]["current"]
    assert sub["autoRenew"]
    now = datetime(2027, 2, 28)
    cancel = VIP + "/" + sub["id"] + "/renewal"
    assert (
        client.delete(
            cancel, headers={"Authorization": "Bearer " + token_service().issue(student_id="two")}
        ).status_code
        == 404
    )
    for _ in range(2):
        result = client.delete(cancel).json()["data"]["current"]
        assert not result["autoRenew"]
        assert result["periodEnd"].startswith("2027-03-31")
    now = datetime(2027, 3, 31)
    assert client.get(VIP).json()["data"]["current"] is None


@pytest.mark.parametrize("code", ["month", "quarter", "year", "continuous"])
def test_end_test_membership_immediately(client: TestClient, code: str) -> None:
    client.post(COURSE + "/purchase")
    plan = client.post(VIP, json={"planCode": code}).json()["data"]["current"]
    path = VIP + "/" + plan["id"]
    other = {"Authorization": "Bearer " + token_service().issue(student_id="two")}
    assert client.delete(path, headers=other).status_code == 404
    if code == "continuous":
        assert client.delete(path + "/renewal").json()["data"]["current"]["active"]
    for _ in range(2):
        result = client.delete(path).json()["data"]
        assert result["current"] is None
        assert result["history"][0]["cancelledAt"] == result["history"][0]["periodEnd"]
    assert client.get(COURSE + "/study").json()["data"]["source"] == "purchase"
    assert client.get("/api/v1/me/courses/c2/study").json()["data"]["source"] is None
    assert client.get(LIBRARY, params={"purpose": "exam"}).json()["data"]["total"] == 1
    again = client.post(VIP, json={"planCode": "year"}).json()["data"]["current"]
    assert again["id"] != plan["id"]
    assert client.delete(path).status_code == 404
    assert client.get(VIP).json()["data"]["current"]["id"] == again["id"]


def test_month_end() -> None:
    assert add_months(datetime(2028, 2, 29), 12) == datetime(2029, 2, 28)
    assert next_period(datetime(2027, 1, 31, 12), datetime(2027, 2, 28, 11), 1) == datetime(
        2027, 2, 28, 12
    )


def test_library_sources_filters_and_locked_history(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime(2027, 1, 1)
    monkeypatch.setattr(membership, "cn_now_naive", lambda: now)
    session.add_all(
        [
            Course(course_id="hidden", title="Internal", listed=False),
            Video(
                video_id="v2", chapter_id="ch2", course_id="c2", title="Intro", content_md="notes"
            ),
        ]
    )
    session.commit()

    def library(**params):
        res = client.get(LIBRARY, params=params)
        assert res.status_code == 200
        return res.json()["data"]

    assert library()["total"] == 0
    client.post(COURSE + "/purchase")
    client.post(VIP, json={"planCode": "month"})
    assert [c["access"] for c in library()["items"]] == ["purchase", "vip"]
    assert client.get("/api/v1/me/courses/hidden/study").json()["data"]["source"] is None
    assert library(scope="purchase")["total"] == 1
    assert library(scope="vip", keyword="Test2")["items"][0]["courseId"] == "c2"
    assert library(page=2, pageSize=1)["totalPages"] == 2
    assert library(purpose="practice")["items"][1]["hasMaterial"]
    assert not library(purpose="exam")["items"][1]["hasMaterial"]
    assert client.get("/api/v1/me/courses").json()["data"]["total"] == 1
    session.add(
        StudentVideoProgress(
            student_id="one", video_id="v2", chapter_id="ch2", last_watched_at=datetime(2027, 1, 3)
        )
    )
    session.commit()
    now = datetime(2027, 2, 1)
    assert [c["access"] for c in library()["items"]] == ["purchase", "locked"]
    assert library(scope="recent")["items"][0]["courseId"] == "c2"
    assert library(scope="vip")["total"] == 0
    assert library(purpose="practice")["total"] == library(purpose="exam")["total"] == 1
    client.post(VIP, json={"planCode": "quarter"})
    assert library(scope="recent")["items"][0]["access"] == "vip"


@pytest.mark.parametrize("action", ["generate", "chapter-exam"])
def test_generation_checks_entitlement_before_quota(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch, action: str
) -> None:
    now = datetime(2027, 1, 1)
    monkeypatch.setattr(membership, "cn_now_naive", lambda: now)
    session.add_all(
        [
            Video(
                video_id="v" + i,
                chapter_id="ch" + i,
                course_id="c" + i,
                title="Intro",
                content_md="abc",
                summary="intro",
            )
            for i in ("1", "2")
        ]
    )
    session.commit()
    graph = Mock()
    graph.invoke_generate.return_value = {
        "__interrupt__": [SimpleNamespace(value={"questions": [], "warnings": []})]
    }
    monkeypatch.setitem(app.dependency_overrides, get_graph, lambda: graph)
    path = "/api/v1/practice/" + action
    body = {"studentId": "one", "courseId": "c2", "videos": [{"videoId": "v2", "summary": "intro"}]}
    client.post(COURSE + "/purchase")
    assert client.post(path, json=body).json()["code"] == 70007
    assert client.post(path, json={**body, "courseId": "c1"}).status_code >= 400
    assert client.post(path, json={**body, "courseId": None}).json()["code"] == 70007
    graph.invoke_generate.assert_not_called()
    client.post(VIP, json={"planCode": "month"})
    assert client.post(path, json=body).status_code == 200
    now = datetime(2027, 2, 1)
    assert client.post(path, json=body).json()["code"] == 70007
    graph.invoke_generate.assert_called_once()
    assert (
        client.post(
            path, json={**body, "courseId": "c1", "videos": [{"videoId": "v1", "summary": "intro"}]}
        ).status_code
        == 200
    )


def test_vip_course_videos_and_progress(client: TestClient, session: Session) -> None:
    catalog, learning = Mock(), Mock()
    catalog.list_knowledge_points.return_value = CourseKnowledge(
        "c1", "Test", items=(KnowledgePoint("v1", "Intro"), KnowledgePoint("v2", "Demo"))
    )
    learning.list_video_progress.return_value = {}
    learning.course_id_of_video.return_value = "c1"
    purchases = SqlCoursePurchaseRepository(session)
    outline = ListCourseVideosUseCase(catalog, learning, purchases)
    save = SaveVideoProgressUseCase(learning, purchases)
    with pytest.raises(NotFoundError):
        save.execute(student_id="one", video_id="v1", position_seconds=20)
    learning.save_video_progress.assert_not_called()
    assert client.post(VIP, json={"planCode": "year"}).status_code == 200
    result = outline.execute(student_id="one", course_id="c1")
    assert len(result.chapters[0].videos) == 2
    save.execute(student_id="one", video_id="v1", position_seconds=20)
    learning.save_video_progress.assert_called_once()
