"""shared.infrastructure.auth：学员端鉴权的技术能力（决策 D-19）。

- `passwords`：bcrypt 口令哈希；
- `tokens`：HS256 签名的 JWT（载荷含 studentId / role）；
- `dependencies`：`require_student` —— 受保护接口的统一鉴权依赖；
- `config`：签名密钥与有效期（环境变量 `AUTH_SECRET_KEY` / `AUTH_TOKEN_TTL_SECONDS`）。

放在 `shared/` 是因为练习、学情、我的课程、个人中心都要用同一套校验，
而各上下文之间不能互相 import（决策 D-09）。
"""

from __future__ import annotations

from shared.infrastructure.auth.config import (
    DEFAULT_TTL_SECONDS,
    secret_key,
    token_ttl_seconds,
)
from shared.infrastructure.auth.dependencies import (
    extract_bearer_token,
    require_student,
    token_service,
)
from shared.infrastructure.auth.passwords import hash_password, verify_password
from shared.infrastructure.auth.tokens import AuthClaims, JwtTokenService

__all__ = [
    "AuthClaims",
    "DEFAULT_TTL_SECONDS",
    "JwtTokenService",
    "extract_bearer_token",
    "hash_password",
    "require_student",
    "secret_key",
    "token_service",
    "token_ttl_seconds",
    "verify_password",
]
