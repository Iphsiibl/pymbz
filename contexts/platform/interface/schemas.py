"""平台门户的请求模型。

字段严格对齐 `docs/契约/API契约.md` §2.12~§2.21（camelCase，请求体不加壳）。
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from shared.common.util.string_util import CN_MOBILE_PATTERN, is_valid_cn_mobile

# 中国大陆手机号：1 开头，第二位 3-9，共 11 位（正则唯一出处：shared/common/util/string_util）
MOBILE_PATTERN = CN_MOBILE_PATTERN

# 口令长度：注册与登录同一口径（bcrypt 只处理前 72 字节，64 字符已是宽松上限）
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 64


def _validate_mobile(value: str) -> str:
    """手机号字段校验：非空白 + 11 位中国大陆手机号。"""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("手机号不能为空白")
    if not is_valid_cn_mobile(cleaned):
        raise ValueError("手机号格式不正确")
    return cleaned


class LoginRequest(BaseModel):
    """`POST /api/v1/auth/login` 请求体（决策 D-19：手机号 + 口令）。"""

    mobile: str = Field(min_length=1, max_length=20, description="登录手机号")
    password: str = Field(min_length=1, max_length=64, description="登录口令")

    @field_validator("mobile")
    @classmethod
    def _check_mobile(cls, value: str) -> str:
        return _validate_mobile(value)


class RegisterRequest(BaseModel):
    """`POST /api/v1/auth/register` 请求体（决策 D-21：手机号 + 口令）。

    「确认密码」由前端本地校验，**接口不收**（契约 §2.21）。
    """

    mobile: str = Field(min_length=1, max_length=20, description="注册手机号")
    password: str = Field(
        min_length=PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
        description=f"注册口令（{PASSWORD_MIN_LENGTH}~{PASSWORD_MAX_LENGTH} 位）",
    )

    @field_validator("mobile")
    @classmethod
    def _check_mobile(cls, value: str) -> str:
        return _validate_mobile(value)


__all__ = [
    "MOBILE_PATTERN",
    "PASSWORD_MAX_LENGTH",
    "PASSWORD_MIN_LENGTH",
    "LoginRequest",
    "RegisterRequest",
]
