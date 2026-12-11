"""application 层：用例编排。

只依赖 domain（含端口）与 shared.common；**不得** import infrastructure（依赖倒置）。
需要外部能力时依赖 domain 里定义的 Port，由 interface/dependencies.py 注入实现。
"""

from __future__ import annotations

from contexts.sales_assistant.application.chat import (
    ChatCommand,
    ChatOutcome,
    SalesChatUseCase,
    need_lead_for,
)
from contexts.sales_assistant.application.lead import (
    LeadCommand,
    LeadOutcome,
    SubmitLeadUseCase,
)

__all__ = [
    "ChatCommand",
    "ChatOutcome",
    "LeadCommand",
    "LeadOutcome",
    "SalesChatUseCase",
    "SubmitLeadUseCase",
    "need_lead_for",
]
