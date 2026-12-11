"""平台门户的请求模型。

字段严格对齐 `docs/契约/API契约.md` §2.12~§2.14（camelCase，请求体不加壳）。
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    """`POST /api/v1/auth/login` 请求体。"""

    username: str = Field(min_length=1, max_length=64, description="演示账号")
    password: str = Field(min_length=1, max_length=64, description="演示口令")

    @field_validator("username")
    @classmethod
    def _strip_username(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("账号不能为空白")
        return cleaned


__all__ = ["LoginRequest"]
