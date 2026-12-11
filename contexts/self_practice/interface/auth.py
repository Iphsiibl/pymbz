"""鉴权预留（N-03）：读 header `token`，不校验。

v1.0 学员端无鉴权（决策 P-04），但保留字段便于后续接入真实校验；
所有接口都可通过 `Depends(get_token)` 拿到 token 并写入 state。
"""

from __future__ import annotations

from fastapi import Header

__all__ = ["get_token"]


def get_token(token: str | None = Header(default=None, alias="token")) -> str | None:
    """从 header 读取 token；当前不校验，仅透传。"""
    return token
