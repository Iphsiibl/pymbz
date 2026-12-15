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


class VideoProgressRequest(BaseModel):
    """`POST /api/v1/me/videos/{video_id}/progress` 请求体（假视频观看进度上报）。

    - `positionSeconds`：播放器当前播放位置（秒），服务端会截到 `[0, 视频时长]`；
    - `watchedDeltaSeconds`：自上次上报新增的观看秒数（服务端强制非负后累加）；
    - `completed`：业务侧显式标记看完；position 四舍五入后 ≥80%（D-23 看完门槛）时服务端也自动标记。
    """

    position_seconds: int = Field(
        ge=0,
        le=86400 * 7,  # 一周的秒数是宽松上限，防脏数据
        alias="positionSeconds",
        description="播放器当前播放位置（秒）",
    )
    watched_delta_seconds: int = Field(
        default=0,
        ge=0,
        le=3600 * 6,
        alias="watchedDeltaSeconds",
        description="自上次上报新增的观看秒数",
    )
    completed: bool = Field(default=False, description="是否看完本节视频")

    model_config = {"populate_by_name": True}

    @field_validator("position_seconds", "watched_delta_seconds", mode="before")
    @classmethod
    def _round_seconds(cls, value: object) -> object:
        """播放器给的是小数秒（如 11.37），先取整再校验，避免整条上报被 422 拒掉。

        库里记的是整秒，取整不丢信息；前端也已经取整，这里只是兜住别的客户端。
        """
        if isinstance(value, float):
            return int(round(value))
        return value


class LessonNoteRequest(BaseModel):
    """`PUT /api/v1/me/videos/{video_id}/note` 请求体（决策 D-24，课时笔记）。

    - `contentMd`：Markdown 源文本（前端 Tiptap 富文本编辑器双向转换），
      存储即导出格式（个人中心「导出 Markdown」直接下载本字段）；
    - 空串表示清空笔记；上限 20000 字符，超出直接 422。
    """

    content_md: str = Field(
        default="",
        max_length=20000,
        alias="contentMd",
        description="Markdown 源文本；空串表示清空笔记",
    )

    model_config = {"populate_by_name": True}


__all__ = [
    "MOBILE_PATTERN",
    "PASSWORD_MAX_LENGTH",
    "PASSWORD_MIN_LENGTH",
    "LessonNoteRequest",
    "LoginRequest",
    "RegisterRequest",
    "VideoProgressRequest",
]
