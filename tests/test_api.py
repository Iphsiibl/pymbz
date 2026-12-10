"""api 层：健康检查与统一响应。"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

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
