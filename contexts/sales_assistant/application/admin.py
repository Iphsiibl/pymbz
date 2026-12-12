"""管理端用例（FR-028 线索管理 + 用户对话查看）。

只做参数搬运与出参整形；筛选/分页/脱敏分别由仓储与 domain 负责。
契约外接口（管理端），字段风格与 API契约 §0 一致：camelCase、时间带 +08:00。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from contexts.sales_assistant.domain.ports import (
    ConversationQueryPort,
    ConversationSummary,
    LeadFilter,
    LeadRepositoryPort,
    LeadView,
    MessageView,
)
from shared.common.util.date_util import iso, to_cn

FOLLOW_STATUSES = ("new", "following", "converted", "closed")


@dataclass(frozen=True, slots=True)
class LeadQuery:
    direction: str | None = None
    source: str | None = None
    vip: bool | None = None
    status: str | None = None
    keyword: str | None = None
    limit: int = 20
    offset: int = 0


def lead_to_api(view: LeadView) -> dict[str, Any]:
    return {
        "leadId": view.lead_id,
        "phone": view.phone,
        "wechat": view.wechat,
        "intentDirection": view.intent_direction,
        "remark": view.remark,
        "source": view.source,
        "followStatus": view.follow_status,
        "isVipReported": view.is_vip_reported,
        "createdAt": iso(to_cn(view.created_at)),
    }


class ListLeadsUseCase:
    def __init__(self, leads: LeadRepositoryPort) -> None:
        self._leads = leads

    def execute(self, query: LeadQuery) -> dict[str, Any]:
        total, items = self._leads.list(
            LeadFilter(
                direction=query.direction,
                source=query.source,
                vip=query.vip,
                status=query.status,
                keyword=query.keyword,
                limit=query.limit,
                offset=query.offset,
            )
        )
        return {
            "total": total,
            "items": [lead_to_api(view) for view in items],
            "limit": query.limit,
            "offset": query.offset,
        }


class GetLeadUseCase:
    def __init__(self, leads: LeadRepositoryPort) -> None:
        self._leads = leads

    def execute(self, lead_id: str) -> dict[str, Any] | None:
        view = self._leads.get(lead_id)
        return lead_to_api(view) if view else None


class UpdateLeadUseCase:
    def __init__(self, leads: LeadRepositoryPort) -> None:
        self._leads = leads

    def execute(
        self,
        lead_id: str,
        *,
        follow_status: str | None = None,
        remark: str | None = None,
    ) -> dict[str, Any] | None:
        view = self._leads.update(lead_id, follow_status=follow_status, remark=remark)
        return lead_to_api(view) if view else None


def conversation_to_api(view: ConversationSummary) -> dict[str, Any]:
    return {
        "conversationId": view.conversation_id,
        "messageCount": view.message_count,
        "startedAt": iso(to_cn(view.started_at)),
        "lastAt": iso(to_cn(view.last_at)),
        "firstQuestion": view.first_question,
    }


def message_to_api(view: MessageView) -> dict[str, Any]:
    return {
        "role": view.role,
        "message": view.message,
        "createdAt": iso(to_cn(view.created_at)),
    }


class ListConversationsUseCase:
    def __init__(self, query: ConversationQueryPort) -> None:
        self._query = query

    def execute(self, *, source: str | None, limit: int, offset: int) -> dict[str, Any]:
        total, items = self._query.list(source=source, limit=limit, offset=offset)
        return {
            "total": total,
            "items": [conversation_to_api(view) for view in items],
            "limit": limit,
            "offset": offset,
        }


class GetConversationUseCase:
    def __init__(self, query: ConversationQueryPort) -> None:
        self._query = query

    def execute(self, conversation_id: str) -> dict[str, Any]:
        messages = self._query.messages(conversation_id)
        return {
            "conversationId": conversation_id,
            "messages": [message_to_api(view) for view in messages],
        }


__all__ = [
    "FOLLOW_STATUSES",
    "GetConversationUseCase",
    "GetLeadUseCase",
    "LeadQuery",
    "ListConversationsUseCase",
    "ListLeadsUseCase",
    "UpdateLeadUseCase",
]
