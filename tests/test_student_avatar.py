from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.main import app
from contexts.platform.infrastructure import membership
from shared.infrastructure.auth.dependencies import token_service
from shared.infrastructure.db import get_session
from shared.infrastructure.db.models import Student

AVATAR = "/api/v1/me/avatar"
VIP = "/api/v1/me/vip"


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    session.add_all(
        [
            Student(student_id="a", mobile="13900000001", password_hash="unused"),
            Student(student_id="b", mobile="13900000002", password_hash="unused"),
        ]
    )
    session.commit()
    app.dependency_overrides[get_session] = lambda: session
    try:
        with TestClient(app) as c:
            c.headers["Authorization"] = "Bearer " + token_service().issue(student_id="a")
            yield c
    finally:
        app.dependency_overrides.pop(get_session)


def test_presets_persist_to_own_profile(client: TestClient, session: Session) -> None:
    assert client.get(AVATAR).json()["data"]["avatar"] is None
    for choice in ("fox", "bot", "cat", "penguin"):
        response = client.put(AVATAR, json={"avatar": choice})
        assert response.json()["data"]["avatar"] == choice
        session.expire_all()
        assert client.get(AVATAR).json()["data"]["avatar"] == choice
        assert client.get("/api/v1/me/profile").json()["data"]["avatar"] == choice
    assert session.get(Student, "b").avatar is None


def test_avatar_only_accepts_authenticated_preset(client: TestClient, session: Session) -> None:
    assert client.put(AVATAR, json={"studentId": "b", "avatar": "fox"}).status_code == 403
    for payload in ({"avatar": "https://invalid.example/avatar"}, {"avatar": "fox", "vipLevel": 1}):
        assert client.put(AVATAR, json=payload).status_code in (400, 422)
    client.headers.pop("Authorization")
    assert client.get(AVATAR).status_code == 401
    assert client.put(AVATAR, json={"avatar": "cat"}).status_code == 401
    assert session.get(Student, "a").avatar is session.get(Student, "b").avatar is None


def test_avatar_survives_expiry_and_cancellation(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime(2027, 4, 10, 9)
    monkeypatch.setattr(membership, "cn_now_naive", lambda: now)
    client.put(AVATAR, json={"avatar": "cat"})
    client.post(VIP, json={"planCode": "month"})
    vip = client.get(AVATAR).json()["data"]["vip"]
    assert vip["active"] and vip["expiresAt"] == "2027-05-10T09:00:00+08:00"
    now = datetime(2027, 5, 10, 9)
    assert not client.get(AVATAR).json()["data"]["vip"]["active"]
    current = client.post(VIP, json={"planCode": "continuous"}).json()["data"]["current"]
    subscription = VIP + "/" + current["id"]
    client.delete(subscription + "/renewal")
    assert client.get(AVATAR).json()["data"]["vip"]["active"]
    client.delete(subscription)
    result = client.get(AVATAR).json()["data"]
    assert result["avatar"] == "cat" and not result["vip"]["active"]
