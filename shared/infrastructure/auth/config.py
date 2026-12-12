"""鉴权配置（决策 D-19）。

- `AUTH_SECRET_KEY`：JWT 签名密钥。**部署必须用环境变量设置**
  （生成命令 `openssl rand -hex 32`），代码里**不保留**任何可用于签名/验签的
  固定密钥。未设置时本地开发回退为**进程内随机密钥**：能正常登录使用，
  但重启后所有已签发令牌失效（与旧演示版 token 的行为一致），
  并在首次使用时打 WARNING 提示。
- `AUTH_TOKEN_TTL_SECONDS`：令牌有效期（秒），默认 24 小时。

两个值都能用环境变量改；改完**重启进程**才生效（密钥在进程内缓存）。
生产环境的必填强检放在**部署入口**：`docker-compose.yml` 的 backend 服务用
`${AUTH_SECRET_KEY:?...}` 拦截（缺变量 compose 直接报错拒绝启动，
与 `MYSQL_PASSWORD` 同一模式），操作步骤见 `docs/部署手册.md` §3 / §6。
"""

from __future__ import annotations

import os
import secrets

from shared.infrastructure.observability.logging import get_logger

logger = get_logger("mbz.auth")

# 令牌默认有效期：24 小时（与旧演示 token 的口径一致）。
DEFAULT_TTL_SECONDS = 24 * 3600

__all__ = [
    "DEFAULT_TTL_SECONDS",
    "secret_key",
    "token_ttl_seconds",
]

# 进程内随机密钥的缓存：同一进程里签发与验签必须用同一把，
# 所以只生成一次，之后整个进程生命周期内稳定。
_ephemeral_key: str | None = None


def _ephemeral_secret_key() -> str:
    """未设置 `AUTH_SECRET_KEY` 时的开发回退：进程内随机密钥。

    - 同一进程内稳定（登录签发与受保护接口验签一致）；
    - **重启即换新**：已签发的令牌全部失效（70003），不会跨进程复用；
    - 首次生成时打 WARNING：提醒部署环境必须显式设置密钥，开发时忽略即可。
    """
    global _ephemeral_key
    if _ephemeral_key is None:
        _ephemeral_key = secrets.token_urlsafe(48)
        logger.warning(
            "AUTH_SECRET_KEY 未设置：本次进程使用临时随机密钥，重启后已签发的登录令牌会全部失效。"
            "部署环境必须在 .env / 环境变量中设置 AUTH_SECRET_KEY"
            "（生成命令：openssl rand -hex 32）；docker-compose 启动会强制检查该变量。"
        )
    return _ephemeral_key


def secret_key() -> str:
    """当前生效的 JWT 签名密钥。

    设置了 `AUTH_SECRET_KEY` 就用它（重启后令牌仍然有效）；未设置时回退
    进程内随机密钥（见 `_ephemeral_secret_key`）。函数**永不返回固定值**。
    """
    raw = os.getenv("AUTH_SECRET_KEY", "").strip()
    return raw if raw else _ephemeral_secret_key()


def token_ttl_seconds() -> int:
    """当前生效的令牌有效期（秒）；环境变量非法时回落到默认值。"""
    raw = (os.getenv("AUTH_TOKEN_TTL_SECONDS") or "").strip()
    if not raw:
        return DEFAULT_TTL_SECONDS
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_TTL_SECONDS
    return value if value > 0 else DEFAULT_TTL_SECONDS
