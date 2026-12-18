"""api 层：健康检查、路由聚合与统一响应。"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.main import app
from shared.common.exception import DailyLimitExceededError, ErrorCode, NotFoundError


def test_health_returns_ok_envelope(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == int(ErrorCode.OK)
    assert body["message"] == "ok"
    assert body["data"]["status"] == "up"
    assert body["data"]["service"] == "mbz"


def test_openapi_is_available(client: TestClient) -> None:
    assert client.get("/openapi.json").status_code == 200


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/health"),
        # 组员 2 智能营销
        ("POST", "/api/v1/sales/chat"),
        ("POST", "/api/v1/sales/leads"),
        # 组员 3 智能助教（领域 router 自带 /teaching 前缀，聚合后只应有一层）
        ("POST", "/api/v1/teaching/ask"),
        # 组员 4 学情分析
        ("GET", "/api/v1/analytics/student/{student_id}"),
        ("POST", "/api/v1/analytics/agent"),
        # 组员 1 自主练习 / 章节考试
        ("POST", "/api/v1/practice/generate"),
        ("POST", "/api/v1/practice/chapter-exam"),
        ("POST", "/api/v1/practice/grade"),
        ("PUT", "/api/v1/practice/{practice_id}/draft"),
        ("POST", "/api/v1/practice/{practice_id}/retry"),
        ("GET", "/api/v1/practice/{practice_id}"),
        # 平台门户
        ("GET", "/api/v1/catalog/courses"),
        ("GET", "/api/v1/catalog/categories"),
        ("POST", "/api/v1/auth/login"),
        ("GET", "/api/v1/auth/demo-accounts"),
        ("GET", "/api/v1/me/courses"),
        ("GET", "/api/v1/me/profile"),
    ],
)
def test_domain_routers_are_aggregated_into_main_app(
    method: str, path: str
) -> None:
    """各领域 router 必须聚合进主应用，且路径与冻结契约一致。"""
    schema = app.openapi()
    assert path in schema["paths"], f"{method} {path} 未注册进主应用"
    # OpenAPI 里方法名是小写
    assert method.lower() in schema["paths"][path], f"{path} 缺少 {method} 方法"


def test_teaching_path_has_no_duplicated_prefix() -> None:
    """领域 router 自带 /teaching 前缀，聚合后不能变成 /teaching/teaching/ask。"""
    paths = app.openapi()["paths"]
    assert "/api/v1/teaching/ask" in paths
    assert "/api/v1/teaching/teaching/ask" not in paths


def test_app_error_is_rendered_as_envelope(error_app: FastAPI) -> None:
    @error_app.get("/boom")
    def boom() -> None:
        raise DailyLimitExceededError("今日练习出题次数已达上限（2 次）")

    resp = TestClient(error_app, raise_server_exceptions=False).get("/boom")
    assert resp.status_code == 429
    body = resp.json()
    assert body["code"] == int(ErrorCode.PRACTICE_DAILY_LIMIT_EXCEEDED)
    assert "已达上限" in body["message"]
    assert body["data"] is None


def test_not_found_error_uses_404(error_app: FastAPI) -> None:
    @error_app.get("/missing")
    def missing() -> None:
        raise NotFoundError("练习不存在")

    resp = TestClient(error_app, raise_server_exceptions=False).get("/missing")
    assert resp.status_code == 404
    assert resp.json()["code"] == int(ErrorCode.NOT_FOUND)


def test_validation_error_is_wrapped(error_app: FastAPI) -> None:
    @error_app.get("/need-int")
    def need_int(value: int) -> dict:
        return {"value": value}

    resp = TestClient(error_app, raise_server_exceptions=False).get("/need-int?value=abc")
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == int(ErrorCode.VALIDATION_ERROR)
    assert body["data"]  # 给出字段级错误明细


def test_unexpected_error_hides_internals(error_app: FastAPI) -> None:
    @error_app.get("/crash")
    def crash() -> None:
        raise RuntimeError("数据库密码是 hunter2")

    resp = TestClient(error_app, raise_server_exceptions=False).get("/crash")
    assert resp.status_code == 500
    body = resp.json()
    assert body["code"] == int(ErrorCode.INTERNAL_ERROR)
    assert "hunter2" not in resp.text  # 需求书 §11.3：隐藏内部错误


@pytest.mark.parametrize(
    "path,field,secret",
    [
        ("auth/login", "password", "test-private-input"),
        ("auth/register", "mobile", "139" + "11112222"),
        ("sales/leads", "phone", 139_1111_2222),
        ("admin/login", "password", "test-private-input"),
    ],
    ids=["login", "registration", "lead", "admin-login"],
)
def test_invalid_request_never_echoes_input(
    client: TestClient, path: str, field: str, secret: str | int
) -> None:
    result = client.post("/api/v1/" + path, json={field: secret})
    assert result.status_code == 422
    assert str(secret) not in result.text
    for issue in result.json()["data"]:
        assert set(issue) == {"loc", "type"}
