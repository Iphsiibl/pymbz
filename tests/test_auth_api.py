"""学员端正式鉴权的端到端测试（决策 D-19，组长维护）。

走**真实应用**（`api.main:app`），验证：

- 未带令牌 → 401（`70002`）；
- 令牌无效 / 过期 → 401（`70003`）；
- 请求里的 studentId 与令牌不一致 → 403（`70004`）；
- 带令牌访问受保护接口 → 200；
- 公开接口（课程目录 / 分类 / 登录 / 健康检查）不受影响。
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.main import app
from shared.common.exception.codes import ErrorCode
from shared.infrastructure.auth.config import secret_key
from shared.infrastructure.auth.passwords import hash_password, verify_password
from shared.infrastructure.db import get_session
from shared.infrastructure.db.models import (
    Chapter,
    Course,
    Student,
    StudentCoursePurchase,
    StudentVideoProgress,
    Video,
)

DEMO_MOBILE = "13800000000"
DEMO_PASSWORD = "stu123"
STUDENT_ID = "stu_1001"
DEMO_PASSWORD_HASH = hash_password(DEMO_PASSWORD)


def _seed(session: Session) -> None:
    """演示学员 + 一门有学习记录的课。"""
    session.add(
        Student(
            student_id=STUDENT_ID,
            mobile=DEMO_MOBILE,
            password_hash=DEMO_PASSWORD_HASH,
            role="student",
            status="active",
            display_name="学员 · 张同学",
            login_times=0,
        )
    )
    session.add(
        Course(
            course_id="course_001",
            title="机器学习入门",
            subject_level1="人工智能",
            subject_level2="机器学习",
            listed=False,
        )
    )
    session.add(Chapter(chapter_id="chap_001", course_id="course_001", title="第 1 章"))
    session.add(
        Video(
            video_id="vid_01",
            chapter_id="chap_001",
            course_id="course_001",
            title="1.1 概述",
            duration_seconds=1500,
        )
    )
    session.flush()
    session.add(
        StudentVideoProgress(
            student_id=STUDENT_ID,
            video_id="vid_01",
            chapter_id="chap_001",
        )
    )
    session.add(
        StudentCoursePurchase(
            student_id=STUDENT_ID,
            course_id="course_001",
            status="active",
        )
    )
    session.commit()


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    """真实应用 + 内存库（表由 conftest 的 session 夹具建好）。"""
    _seed(session)
    app.dependency_overrides[get_session] = lambda: session
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_session, None)


def _login(client: TestClient) -> str:
    resp = client.post(
        "/api/v1/auth/login", json={"mobile": DEMO_MOBILE, "password": DEMO_PASSWORD}
    )
    assert resp.status_code == 200
    return resp.json()["data"]["token"]


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ------------------------------------------------------------------ 登录


def test_login_returns_jwt_and_masked_user(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/auth/login", json={"mobile": DEMO_MOBILE, "password": DEMO_PASSWORD}
    )

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["token"]
    assert data["expiresIn"] == 24 * 3600
    assert data["user"]["studentId"] == STUDENT_ID
    assert data["user"]["mobile"] == "138****0000"
    # 令牌是 JWT（三段式）
    assert data["token"].count(".") == 2


def test_login_increments_login_times(client: TestClient) -> None:
    token = _login(client)

    profile = client.get("/api/v1/me/profile", headers=_headers(token)).json()["data"]

    assert profile["loginTimes"] == 1
    assert profile["lastLoginAt"] is not None


# ------------------------------------------------------------------ 未登录 / 令牌无效


@pytest.mark.parametrize(
    "method,url",
    [
        ("get", "/api/v1/me/courses"),
        ("get", "/api/v1/me/profile"),
        ("get", "/api/v1/me/practice-records"),
        ("get", "/api/v1/analytics/student/stu_1001"),
        ("post", "/api/v1/analytics/agent"),
        ("post", "/api/v1/practice/generate"),
        ("get", "/api/v1/practice/pr_001"),
    ],
)
def test_protected_endpoints_require_token(client: TestClient, method: str, url: str) -> None:
    kwargs = {"json": {}} if method == "post" else {}
    resp = getattr(client, method)(url, **kwargs)

    assert resp.status_code == 401
    assert resp.json()["code"] == int(ErrorCode.AUTH_TOKEN_REQUIRED)


def test_invalid_token_is_rejected(client: TestClient) -> None:
    resp = client.get("/api/v1/me/courses", headers=_headers("not-a-jwt"))

    assert resp.status_code == 401
    assert resp.json()["code"] == int(ErrorCode.AUTH_TOKEN_INVALID)


def test_token_signed_with_leaked_fixed_secret_is_rejected(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """安全回归（决策 D-19 密钥管理）：未设置 AUTH_SECRET_KEY 时，
    用任何已知写死密钥（如已删除的旧默认值）伪造的令牌过不了鉴权——401 / 70003。"""
    monkeypatch.delenv("AUTH_SECRET_KEY", raising=False)
    forged = jwt.encode(
        {
            "sub": STUDENT_ID,
            "studentId": STUDENT_ID,
            "role": "student",
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        },
        "mbz-dev-secret-please-override-in-production",  # 旧默认密钥（已从代码删除）
        algorithm="HS256",
    )

    resp = client.get("/api/v1/me/profile", headers=_headers(forged))

    assert resp.status_code == 401
    assert resp.json()["code"] == int(ErrorCode.AUTH_TOKEN_INVALID)


def test_expired_token_is_rejected(client: TestClient) -> None:
    # 造一个已经过期的令牌（同一个签名密钥）
    token = jwt.encode(
        {
            "sub": STUDENT_ID,
            "studentId": STUDENT_ID,
            "role": "student",
            "exp": 1_700_000_000,
        },
        secret_key(),
        algorithm="HS256",
    )

    resp = client.get("/api/v1/me/courses", headers=_headers(token))

    assert resp.status_code == 401
    assert resp.json()["code"] == int(ErrorCode.AUTH_TOKEN_INVALID)


# ------------------------------------------------------------------ studentId 不一致


def test_me_practice_records_with_other_student_id_is_forbidden(client: TestClient) -> None:
    token = _login(client)

    resp = client.get(
        "/api/v1/me/practice-records", headers=_headers(token), params={"studentId": "stu_9999"}
    )

    assert resp.status_code == 403
    assert resp.json()["code"] == int(ErrorCode.AUTH_STUDENT_MISMATCH)


def test_analytics_with_other_student_id_is_forbidden(client: TestClient) -> None:
    token = _login(client)

    resp = client.get("/api/v1/analytics/student/stu_9999", headers=_headers(token))

    assert resp.status_code == 403
    assert resp.json()["code"] == int(ErrorCode.AUTH_STUDENT_MISMATCH)


def test_analytics_agent_with_other_student_id_is_forbidden(client: TestClient) -> None:
    token = _login(client)

    resp = client.post(
        "/api/v1/analytics/agent",
        headers=_headers(token),
        json={"studentId": "stu_9999", "message": "我最近怎么样"},
    )

    assert resp.status_code == 403
    assert resp.json()["code"] == int(ErrorCode.AUTH_STUDENT_MISMATCH)


def test_practice_generate_with_other_student_id_is_forbidden(client: TestClient) -> None:
    token = _login(client)

    resp = client.post(
        "/api/v1/practice/generate",
        headers=_headers(token),
        json={
            "studentId": "stu_9999",
            "courseId": "course_001",
            "videos": [{"videoId": "vid_01"}],
        },
    )

    assert resp.status_code == 403
    assert resp.json()["code"] == int(ErrorCode.AUTH_STUDENT_MISMATCH)


# ------------------------------------------------------------------ 带令牌访问


def test_me_courses_with_token(client: TestClient) -> None:
    token = _login(client)

    resp = client.get("/api/v1/me/courses", headers=_headers(token))

    assert resp.status_code == 200
    assert resp.json()["data"]["total"] == 1


def test_me_profile_with_token(client: TestClient) -> None:
    token = _login(client)

    resp = client.get("/api/v1/me/profile", headers=_headers(token))

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["studentId"] == STUDENT_ID
    assert data["accountId"] == STUDENT_ID
    # 手机号展示必须脱敏
    assert data["mobile"] == "138****0000"


def test_analytics_with_own_student_id(client: TestClient) -> None:
    token = _login(client)

    resp = client.get("/api/v1/analytics/student/stu_1001", headers=_headers(token))

    assert resp.status_code == 200
    assert resp.json()["data"]["studentId"] == STUDENT_ID


# ------------------------------------------------------------------ 公开接口


@pytest.mark.parametrize(
    "method,url",
    [
        ("get", "/api/v1/health"),
        ("get", "/api/v1/catalog/courses"),
        ("get", "/api/v1/catalog/categories"),
        ("get", "/api/v1/auth/demo-accounts"),
    ],
)
def test_public_endpoints_stay_open(client: TestClient, method: str, url: str) -> None:
    resp = getattr(client, method)(url)

    assert resp.status_code == 200
    assert resp.json()["code"] == int(ErrorCode.OK)


# ------------------------------------------------------------------ 账号状态


def test_disabled_account_cannot_use_existing_token(client: TestClient) -> None:
    token = _login(client)

    session: Session = client.app.dependency_overrides[get_session]()
    account = session.query(Student).filter(Student.student_id == STUDENT_ID).one()
    account.status = "disabled"
    session.commit()

    resp = client.get("/api/v1/me/courses", headers=_headers(token))

    assert resp.status_code == 403
    assert resp.json()["code"] == int(ErrorCode.AUTH_ACCOUNT_DISABLED)


def test_token_of_deleted_account_is_rejected(client: TestClient) -> None:
    token = _login(client)
    session: Session = client.app.dependency_overrides[get_session]()
    session.query(Student).filter(Student.student_id == STUDENT_ID).delete()
    session.commit()

    resp = client.get("/api/v1/me/courses", headers=_headers(token))

    assert resp.status_code == 401
    assert resp.json()["code"] == int(ErrorCode.AUTH_TOKEN_INVALID)


# ------------------------------------------------------------------ 自助注册（决策 D-21）

REGISTER_MOBILE = "13911112222"
REGISTER_PASSWORD = "secret6"


def _db(client: TestClient) -> Session:
    return client.app.dependency_overrides[get_session]()


def test_register_creates_student_with_hashed_password(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/auth/register",
        json={"mobile": REGISTER_MOBILE, "password": REGISTER_PASSWORD},
    )

    assert resp.status_code == 200
    data = resp.json()["data"]
    # 注册即登录：响应结构与登录一致（token + 脱敏 user）
    assert data["token"].count(".") == 2
    assert data["user"]["mobile"] == "139****2222"
    assert data["user"]["studentId"].startswith("stu_")
    assert data["expiresIn"] == 24 * 3600

    row = _db(client).query(Student).filter(Student.mobile == REGISTER_MOBILE).one()
    # 时间字段：中国本地时间（naive，与表默认值同一口径）
    assert row.created_at is not None and row.updated_at is not None
    # 密码落库的是 bcrypt 哈希，**不是明文**
    assert row.password_hash != REGISTER_PASSWORD
    assert row.password_hash.startswith("$2")
    assert verify_password(REGISTER_PASSWORD, row.password_hash)
    # 新账号档案字段不编造
    assert row.role == "student"
    assert row.status == "active"


def test_register_then_login_then_access_protected_api(client: TestClient) -> None:
    """新账号注册 → 用手机号 + 密码登录 → 用令牌访问受保护接口。"""
    resp = client.post(
        "/api/v1/auth/register",
        json={"mobile": REGISTER_MOBILE, "password": REGISTER_PASSWORD},
    )
    assert resp.status_code == 200

    login = client.post(
        "/api/v1/auth/login", json={"mobile": REGISTER_MOBILE, "password": REGISTER_PASSWORD}
    )
    assert login.status_code == 200
    token = login.json()["data"]["token"]

    profile = client.get("/api/v1/me/profile", headers=_headers(token))
    assert profile.status_code == 200
    assert profile.json()["data"]["mobile"] == "139****2222"


def test_register_duplicate_mobile_returns_conflict_without_new_row(client: TestClient) -> None:
    """重复注册：409 + 70008 明确提示，且**不产生第二条记录**。"""
    first = client.post(
        "/api/v1/auth/register",
        json={"mobile": REGISTER_MOBILE, "password": REGISTER_PASSWORD},
    )
    assert first.status_code == 200

    second = client.post(
        "/api/v1/auth/register",
        json={"mobile": REGISTER_MOBILE, "password": "another6"},
    )

    assert second.status_code == 409
    assert second.json()["code"] == int(ErrorCode.AUTH_MOBILE_REGISTERED)
    assert "已注册" in second.json()["message"]
    assert _db(client).query(Student).filter(Student.mobile == REGISTER_MOBILE).count() == 1


def test_register_allows_different_mobile_alongside_demo_account(client: TestClient) -> None:
    """注册不影响既有账号；新学员 id 在种子学员（stu_1001）之后递增。"""
    resp = client.post(
        "/api/v1/auth/register",
        json={"mobile": REGISTER_MOBILE, "password": REGISTER_PASSWORD},
    )

    assert resp.status_code == 200
    new_id = resp.json()["data"]["user"]["studentId"]
    assert new_id != STUDENT_ID
    assert int(new_id.split("_")[1]) > int(STUDENT_ID.split("_")[1])
    # 演示账号仍在
    assert _db(client).query(Student).filter(Student.student_id == STUDENT_ID).count() == 1


def test_demo_account_still_logs_in_after_register_feature(client: TestClient) -> None:
    """演示账号 stu_1001 保持可登录（注册功能不破坏既有登录）。"""
    login = client.post(
        "/api/v1/auth/login", json={"mobile": DEMO_MOBILE, "password": DEMO_PASSWORD}
    )

    assert login.status_code == 200
    assert login.json()["data"]["user"]["studentId"] == STUDENT_ID


@pytest.mark.parametrize(
    "payload",
    [
        {"mobile": "12345", "password": "secret6"},  # 手机号格式错
        {"mobile": "138abc00000", "password": "secret6"},  # 手机号带字母
        {"mobile": REGISTER_MOBILE, "password": "12345"},  # 口令过短
        {"mobile": REGISTER_MOBILE},  # 缺口令
        {"password": "secret6"},  # 缺手机号
    ],
)
def test_register_validation_errors(client: TestClient, payload: dict) -> None:
    resp = client.post("/api/v1/auth/register", json=payload)

    assert resp.status_code == 422
    assert _db(client).query(Student).filter(Student.mobile == REGISTER_MOBILE).count() == 0


def test_validate_all_declared_student_ids(client: TestClient) -> None:
    headers = _headers(_login(client))
    duplicate = client.get(
        "/api/v1/me/profile",
        params=[("studentId", "another"), ("studentId", STUDENT_ID)],
        headers=headers,
    )
    assert duplicate.status_code == 403
    mixed = client.post(
        "/api/v1/practice/generate",
        params={"studentId": STUDENT_ID},
        json={"studentId": "another", "videos": []},
        headers=headers,
    )
    assert mixed.status_code == 403
    assert mixed.json()["code"] == ErrorCode.AUTH_STUDENT_MISMATCH
