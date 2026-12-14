from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.main import app
from contexts.platform.domain.membership import add_months, next_period
from contexts.platform.infrastructure import membership
from shared.infrastructure.auth.dependencies import token_service
from shared.infrastructure.db import get_session
from shared.infrastructure.db.models import Course, Student, VipPlan, VipSubscription

VIP = "/api/v1/me/vip"
COURSE = "/api/v1/me/courses/c1"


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
    assert [p["priceFen"] for p in plans] == [5900, 14900, 49900, 4900]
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


def test_month_end() -> None:
    assert add_months(datetime(2028, 2, 29), 12) == datetime(2029, 2, 28)
    assert next_period(datetime(2027, 1, 31, 12), datetime(2027, 2, 28, 11), 1) == datetime(
        2027, 2, 28, 12
    )


def test_vip_can_study_across_courses_without_purchasing(client: TestClient) -> None:
    result = client.post(VIP, json={"planCode": "year"}).json()["data"]
    assert result["current"]["priceFen"] == 49900
    for course_id in ("c1", "c2"):
        path = f"/api/v1/me/courses/{course_id}"
        study = client.get(path + "/study").json()["data"]
        assert study["source"] == "vip"
        assert study["lessons"]["courseId"] == course_id
        assert not client.get(path + "/purchase").json()["data"]["purchased"]
        other = {"Authorization": "Bearer " + token_service().issue(student_id="two")}
        assert client.get(path + "/study", headers=other).json()["data"]["source"] is None
