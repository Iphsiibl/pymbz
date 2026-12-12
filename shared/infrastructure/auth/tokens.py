"""JWT 令牌（决策 D-19）。

旧的演示登录发的是**进程内随机串**：无签名、无持久化，重启即失效。
正式登录改为 **HS256 签名的 JWT**，载荷里带 `studentId` 与 `role`，
受保护接口据此识别"当前学员是谁"。

- 签名密钥：`shared.infrastructure.auth.config.secret_key()`——环境变量 `AUTH_SECRET_KEY`，
  未设置时回退进程内随机密钥（重启后令牌失效），代码里没有固定默认密钥；
- 有效期：默认 24 小时（`AUTH_TOKEN_TTL_SECONDS`）。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt

from shared.common.exception import AuthTokenInvalidError
from shared.infrastructure.auth.config import secret_key, token_ttl_seconds

ALGORITHM = "HS256"

__all__ = ["ALGORITHM", "AuthClaims", "JwtTokenService"]


@dataclass(frozen=True, slots=True)
class AuthClaims:
    """令牌里带的身份信息。"""

    student_id: str
    role: str = "student"
    expires_at: datetime | None = None

    def to_api(self) -> dict[str, object]:
        """给接口用的身份摘要（不含任何敏感信息）。"""
        return {"studentId": self.student_id, "role": self.role}


class JwtTokenService:
    """签发与解析 JWT。"""

    def __init__(
        self,
        *,
        secret: str | None = None,
        ttl_seconds: int | None = None,
    ) -> None:
        self._secret = secret or secret_key()
        self._ttl = ttl_seconds or token_ttl_seconds()

    @property
    def ttl_seconds(self) -> int:
        """默认有效期（秒）。"""
        return self._ttl

    def issue(
        self,
        *,
        student_id: str,
        role: str = "student",
        ttl_seconds: int | None = None,
    ) -> str:
        """签发令牌：载荷含 `sub` / `studentId` / `role` / `iat` / `exp`。"""
        if not student_id:
            raise ValueError("student_id 不能为空")
        now = datetime.now(timezone.utc)
        ttl = ttl_seconds if ttl_seconds and ttl_seconds > 0 else self._ttl
        payload = {
            "sub": student_id,
            "studentId": student_id,
            "role": role,
            "iat": now,
            "exp": now + timedelta(seconds=ttl),
        }
        return jwt.encode(payload, self._secret, algorithm=ALGORITHM)

    def decode(self, token: str) -> AuthClaims:
        """解析令牌。

        令牌无效、被篡改或已过期时抛 `AuthTokenInvalidError`（401 / `70003`）。
        """
        cleaned = (token or "").strip()
        if not cleaned:
            raise AuthTokenInvalidError("登录状态已失效，请重新登录")
        try:
            payload = jwt.decode(cleaned, self._secret, algorithms=[ALGORITHM])
        except jwt.InvalidTokenError as exc:
            raise AuthTokenInvalidError("登录状态已失效，请重新登录") from exc
        student_id = str(payload.get("studentId") or payload.get("sub") or "").strip()
        if not student_id:
            raise AuthTokenInvalidError("登录状态已失效，请重新登录")
        expires_at = payload.get("exp")
        return AuthClaims(
            student_id=student_id,
            role=str(payload.get("role") or "student"),
            expires_at=datetime.fromtimestamp(expires_at, tz=timezone.utc)
            if expires_at
            else None,
        )
