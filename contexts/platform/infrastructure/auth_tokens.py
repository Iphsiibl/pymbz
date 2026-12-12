"""登录令牌的签发（决策 D-19：JWT）。

平台门户的应用层只认 `AuthTokenPort`（domain 端口），
真正的 JWT 实现放在 infrastructure，包装 `shared.infrastructure.auth` 的令牌服务。
"""

from __future__ import annotations

from shared.infrastructure.auth.tokens import JwtTokenService

__all__ = ["JwtAuthTokenAdapter"]


class JwtAuthTokenAdapter:
    """`AuthTokenPort` 的实现：签发 HS256 签名的 JWT。

    载荷含 `studentId` 与 `role`，受保护接口据此识别"当前学员是谁"。
    密钥来自 `AUTH_SECRET_KEY` 环境变量；未设置时回退进程内随机密钥
    （服务器部署由容器入口自动生成并持久化，见 scripts/docker-entrypoint.sh）。
    """

    def __init__(self, service: JwtTokenService | None = None) -> None:
        self._service = service or JwtTokenService()

    def issue(self, *, student_id: str, role: str, ttl_seconds: int) -> str:
        """签发令牌。"""
        return self._service.issue(
            student_id=student_id,
            role=role,
            ttl_seconds=ttl_seconds,
        )
