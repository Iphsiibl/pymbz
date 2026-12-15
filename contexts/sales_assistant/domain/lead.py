"""留资校验与脱敏（SA-02）。

口径（FR-005 :371-376、契约 §2.3、§12.3 :807-814）：
- `phone` 与 `wechat` **至少填一个**，否则抛 `SalesLeadInvalidError`（50002）；
- phone 落库明文，**任何展示都必须脱敏**——统一走 `shared.common.util.string_util.mask_phone`；
- 微信号同理，展示时保留首尾、中间打码。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from contexts.sales_assistant.domain.errors import SalesLeadInvalidError
from shared.common.util.string_util import mask_phone

MIN_PHONE_DIGITS = 7
MAX_PHONE_DIGITS = 15
MIN_WECHAT_LENGTH = 2

# 11 位手机号按内地号段校验（1 开头、第二位 3-9）；7-15 位留给座机/境外号，只校验长度
_MOBILE_11 = re.compile(r"^1[3-9]\d{9}$")
# 允许的书写字符：数字 + 常见分隔符；出现字母等字符直接判非法
# （否则 "111111111dfa" 会被洗成 9 位假号码）
_PHONE_SHAPE = re.compile(r"^[\d\s\-+()]+$")


def normalize_phone(raw: str | None) -> str | None:
    """去掉分隔符，只留数字。空值返回 None。"""
    if raw is None:
        return None
    digits = re.sub(r"\D", "", raw)
    return digits or None


def normalize_wechat(raw: str | None) -> str | None:
    if raw is None:
        return None
    value = raw.strip()
    return value or None


def mask_wechat(wechat: str) -> str:
    """微信号脱敏：保留首尾 2 位，中间打码。"""
    if len(wechat) <= 4:
        return "*" * len(wechat)
    return f"{wechat[:2]}***{wechat[-2:]}"


@dataclass(frozen=True, slots=True)
class LeadDraft:
    """待落库的线索（已通过校验）。"""

    phone: str | None
    wechat: str | None
    intent_direction: str | None = None
    remark: str | None = None
    conversation_id: str | None = None

    @property
    def masked_contact(self) -> str:
        """日志/展示专用：手机号与微信号都脱敏。"""
        parts: list[str] = []
        if self.phone:
            parts.append(f"phone={mask_phone(self.phone)}")
        if self.wechat:
            parts.append(f"wechat={mask_wechat(self.wechat)}")
        return " ".join(parts)


def build_lead(
    *,
    phone: str | None = None,
    wechat: str | None = None,
    intent_direction: str | None = None,
    remark: str | None = None,
    conversation_id: str | None = None,
) -> LeadDraft:
    """校验并归一化留资信息。缺联系方式或格式明显不合法都抛 50002。"""
    if phone and phone.strip() and not _PHONE_SHAPE.match(phone.strip()):
        raise SalesLeadInvalidError("手机号只能填数字，请检查后重试")

    normalized_phone = normalize_phone(phone)
    normalized_wechat = normalize_wechat(wechat)

    if not normalized_phone and not normalized_wechat:
        raise SalesLeadInvalidError()

    if normalized_phone and not (
        MIN_PHONE_DIGITS <= len(normalized_phone) <= MAX_PHONE_DIGITS
    ):
        raise SalesLeadInvalidError("手机号格式不正确，请检查后重试")

    # "111111111dfa" 这种去字母后凑成 11 位的假号码要挡住（客户会照着打不通）
    if normalized_phone and len(normalized_phone) == 11 and not _MOBILE_11.match(normalized_phone):
        raise SalesLeadInvalidError("手机号格式不正确，请检查后重试")

    if normalized_wechat and len(normalized_wechat) < MIN_WECHAT_LENGTH:
        raise SalesLeadInvalidError("微信号格式不正确，请检查后重试")

    direction = (intent_direction or "").strip() or None
    note = (remark or "").strip() or None
    conversation = (conversation_id or "").strip() or None

    return LeadDraft(
        phone=normalized_phone,
        wechat=normalized_wechat,
        intent_direction=direction,
        remark=note,
        conversation_id=conversation,
    )
