"""营销接口的请求模型。

字段严格对齐 `docs/契约/API契约.md` §2.2 / §2.3（camelCase，请求体不加壳）。
响应结构由 application 层的 `ChatOutcome.to_api()` / `LeadOutcome.to_api()` 产出，
不在这里重复定义，避免字段名两处维护、联调时对不上。
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from contexts.sales_assistant.application.admin import FOLLOW_STATUSES


class SalesChatRequest(BaseModel):
    """`POST /api/v1/sales/chat` 请求体。"""

    conversationId: str = Field(min_length=1, max_length=64, description="前端生成的会话 id")
    message: str = Field(min_length=1, max_length=2000, description="用户咨询内容")
    userId: str | None = Field(default=None, max_length=64, description="游客为空")

    @field_validator("conversationId", "message")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("不能为空白")
        return cleaned


class SalesLeadRequest(BaseModel):
    """`POST /api/v1/sales/leads` 请求体。phone 与 wechat 至少填一个。"""

    phone: str | None = Field(default=None, max_length=32)
    wechat: str | None = Field(default=None, max_length=64)
    intentDirection: str | None = Field(default=None, max_length=100)
    remark: str | None = Field(default=None, max_length=500)
    conversationId: str | None = Field(default=None, max_length=64)

    @field_validator("phone", "wechat", "intentDirection", "remark", "conversationId")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class SalesLeadUpdateRequest(BaseModel):
    """管理端更新线索（FR-028）：只允许改跟进状态与备注。"""

    followStatus: str | None = Field(default=None, max_length=32)
    remark: str | None = Field(default=None, max_length=500)

    @field_validator("followStatus")
    @classmethod
    def _known_status(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if cleaned not in FOLLOW_STATUSES:
            raise ValueError(f"followStatus 只能是 {'/'.join(FOLLOW_STATUSES)}")
        return cleaned

    @field_validator("remark")
    @classmethod
    def _strip_remark(cls, value: str | None) -> str | None:
        return value.strip() if value and value.strip() else None
