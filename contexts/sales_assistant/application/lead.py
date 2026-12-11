"""留资用例（SA-05）。

链路：校验并归一化（domain）→ 写 lead 表 → 返回 leadId + createdAt（+08:00）。
业务异常直接向上抛，由 api/handlers.py 统一转 {code, message, data}；
本层不做 try/except——留资失败必须让用户看到 50002，而不是静默成功。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from contexts.sales_assistant.domain.lead import build_lead
from contexts.sales_assistant.domain.ports import LeadRepositoryPort
from shared.common.util.date_util import iso, to_cn

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class LeadCommand:
    """一次留资请求（契约 §2.3，phone / wechat 至少填一个）。"""

    phone: str | None = None
    wechat: str | None = None
    intent_direction: str | None = None
    remark: str | None = None
    conversation_id: str | None = None


@dataclass(frozen=True, slots=True)
class LeadOutcome:
    """留资结果。created_at 是库里存的 naive UTC，输出时转北京时间。"""

    lead_id: str
    created_at: datetime

    def to_api(self) -> dict[str, Any]:
        """契约 §2.3 的 data：{leadId, createdAt}，时间为带 +08:00 的 ISO8601。"""
        return {"leadId": self.lead_id, "createdAt": iso(to_cn(self.created_at))}


class SubmitLeadUseCase:
    """线索留资。"""

    def __init__(self, *, leads: LeadRepositoryPort) -> None:
        self._leads = leads

    def execute(self, command: LeadCommand) -> LeadOutcome:
        draft = build_lead(
            phone=command.phone,
            wechat=command.wechat,
            intent_direction=command.intent_direction,
            remark=command.remark,
            conversation_id=command.conversation_id,
        )
        record = self._leads.create(draft)
        # 线索里是手机号明文，日志只能用脱敏串（§12.3 :807-814）
        logger.info("留资已记录 leadId=%s %s", record.lead_id, draft.masked_contact)
        return LeadOutcome(lead_id=record.lead_id, created_at=record.created_at)
