"""受保护接口的鉴权依赖（决策 D-19）。

放在 `shared/infrastructure/auth/` 里，是为了让**各领域自己的 interface 层**
（练习 / 学情 / 我的课程 / 个人中心）都能直接复用同一套校验，而不需要
跨上下文互相 import（决策 D-09：上下文之间必须独立）。

`require_student` 做四件事：

1. 没带 `Authorization: Bearer <token>` → `401` + `70002 AUTH_TOKEN_REQUIRED`；
2. 令牌无效 / 被篡改 / 过期 → `401` + `70003 AUTH_TOKEN_INVALID`；
3. 令牌里的学员与账号状态对不上（账号被停用 / 已删除）→ `403`；
4. **请求里带的 studentId 与令牌里的不是同一个人** → `403` + `70004`。

第 4 条同时覆盖三种形态：路径参数（`/analytics/student/{student_id}`）、
请求体字段（`studentId`）与练习归属（`practiceId` 对应的会话是不是本人的）。
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from shared.common.exception import (
    AuthAccountDisabledError,
    AuthStudentMismatchError,
    AuthTokenInvalidError,
    AuthTokenRequiredError,
)
from shared.infrastructure.auth.tokens import AuthClaims, JwtTokenService
from shared.infrastructure.db.models import PracticeSession, Student
from shared.infrastructure.db.session import get_session

__all__ = [
    "extract_bearer_token",
    "require_student",
    "token_service",
]

_service: JwtTokenService | None = None


def token_service() -> JwtTokenService:
    """进程内单例的令牌服务（密钥在进程内缓存，改环境变量要重启）。"""
    global _service
    if _service is None:
        _service = JwtTokenService()
    return _service


def extract_bearer_token(authorization: str | None) -> str:
    """从 `Authorization: Bearer <token>` 里取出 token；也兼容裸 token。"""
    raw = (authorization or "").strip()
    if not raw:
        return ""
    if raw.lower().startswith("bearer "):
        return raw[7:].strip()
    return raw


async def _read_body(request: Request) -> dict[str, Any] | None:
    """读请求体 JSON（拿不到就当没有）。"""
    if request.method not in {"POST", "PUT", "PATCH"}:
        return None
    try:
        raw = await request.body()
    except Exception:  # noqa: BLE001 - 请求体读不出来不影响鉴权本身
        return None
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _requested_student_id(request: Request, body: dict[str, Any] | None) -> str | None:
    """请求里"声称"的学员 id：路径参数 → 查询参数 → 请求体 `studentId`。"""
    for key in ("student_id", "studentId"):
        value = request.path_params.get(key)
        if value:
            return str(value).strip()
    value = request.query_params.get("studentId")
    if value:
        return str(value).strip()
    if body:
        value = body.get("studentId")
        if value:
            return str(value).strip()
    return None


def _requested_practice_id(request: Request, body: dict[str, Any] | None) -> str | None:
    """请求里带的练习 id（路径参数或请求体 `practiceId`）。"""
    value = request.path_params.get("practice_id")
    if value:
        return str(value).strip()
    if body:
        value = body.get("practiceId")
        if value:
            return str(value).strip()
    return None


def _ensure_account_active(session: Session, student_id: str) -> None:
    """账号必须存在且未被停用，否则令牌不再有效。"""
    row = session.query(Student).filter(Student.student_id == student_id).one_or_none()
    if row is None:
        raise AuthTokenInvalidError("登录状态已失效，请重新登录")
    if row.status != "active":
        raise AuthAccountDisabledError()


def _ensure_practice_owned(session: Session, practice_id: str, student_id: str) -> None:
    """练习 / 考试会话必须属于令牌里的学员。

    查不到会话就放过——由具体接口自己回 404。
    """
    row = (
        session.query(PracticeSession)
        .filter(PracticeSession.practice_id == practice_id)
        .one_or_none()
    )
    if row is not None and row.student_id != student_id:
        raise AuthStudentMismatchError()


async def require_student(
    request: Request,
    session: Session = Depends(get_session),
) -> AuthClaims:
    """受保护接口的统一入口依赖：返回当前学员的身份。"""
    token = extract_bearer_token(request.headers.get("authorization"))
    if not token:
        raise AuthTokenRequiredError()

    claims = token_service().decode(token)
    body = await _read_body(request)

    requested = _requested_student_id(request, body)
    if requested and requested != claims.student_id:
        raise AuthStudentMismatchError()

    _ensure_account_active(session, claims.student_id)

    practice_id = _requested_practice_id(request, body)
    if practice_id:
        _ensure_practice_owned(session, practice_id, claims.student_id)

    return claims
