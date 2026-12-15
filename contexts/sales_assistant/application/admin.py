"""管理端用例（FR-028 线索管理 + 用户对话查看）。

只做参数搬运与出参整形；筛选/分页/脱敏分别由仓储与 domain 负责。
契约外接口（管理端），字段风格与 API契约 §0 一致：camelCase、时间带 +08:00。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from contexts.sales_assistant.domain.intent import detect_intent
from contexts.sales_assistant.domain.ports import (
    ConversationAuditPort,
    ConversationQueryPort,
    ConversationSummary,
    CourseCatalogPort,
    FaqIndexPort,
    LeadFilter,
    LeadRepositoryPort,
    LeadView,
    MessageView,
)
from contexts.sales_assistant.domain.unmatched import (
    UnmatchedCandidate,
    aggregate,
    is_auditable,
    needs_attention,
)
from shared.common.util.date_util import cn_now_naive, iso, to_cn

FOLLOW_STATUSES = ("new", "following", "converted", "closed")

# 单次审计回捞的用户消息上限：每条候选要跑一次 FAQ 检索，
# 没有上限的话运营点一次列表就会打爆 embedding 配额。
UNMATCHED_SCAN_LIMIT = 300
UNMATCHED_DEFAULT_DAYS = 30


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


@dataclass(frozen=True, slots=True)
class UnmatchedQueryParams:
    """缺口清单入参：`scan` 是回捞条数，`limit` 是最终展示条数。"""

    limit: int = 50
    days: int = UNMATCHED_DEFAULT_DAYS
    scan: int = UNMATCHED_SCAN_LIMIT


class ListUnmatchedQueriesUseCase:
    """未命中问题清单（FAQ 缺口清单）。

    链路：回捞最近 N 条 user 原话 → 跳过寒暄/依赖上文的 → 规则判意图 →
    用 FAQ 检索确认是否真的没答上 → 同问法聚合计数。

    这是**运营按周看的诊断接口**，不是实时列表：每条候选都要一次 embedding，
    所以有 scan 上限；重复问法由 LocalFaqIndex 的查询向量 LRU 兜住。
    """

    def __init__(
        self,
        *,
        audit: ConversationAuditPort,
        faq_index: FaqIndexPort,
        catalog: CourseCatalogPort,
    ) -> None:
        self._audit = audit
        self._faq = faq_index
        self._catalog = catalog

    def execute(self, params: UnmatchedQueryParams) -> dict[str, Any]:
        since = cn_now_naive() - timedelta(days=max(1, params.days))
        messages = self._audit.recent_user_messages(limit=params.scan, since=since)

        # 分类树用按天的缓存键：会话级缓存不过期，固定键会把课程更新永久钉住
        tree_key = f"__unmatched_audit_{cn_now_naive().date().isoformat()}"
        tree = self._catalog.get_tree(conversation_id=tree_key)

        candidates: list[UnmatchedCandidate] = []
        audited = 0
        for message in messages:
            if not is_auditable(message.message):
                continue
            audited += 1
            intent = detect_intent(message.message, tree=tree)
            hits = self._faq.search_topk(message.message, k=1)
            if not needs_attention(intent, faq_hits=len(hits), query=message.message):
                continue
            candidates.append(
                UnmatchedCandidate(
                    query=message.message,
                    conversation_id=message.conversation_id,
                    created_at=message.created_at,
                    intent=intent,
                )
            )

        items = aggregate(candidates, limit=params.limit)
        return {
            "scanned": len(messages),
            "audited": audited,
            "candidates": len(candidates),
            "total": len(items),
            "days": params.days,
            "items": [
                {**item.to_api(), "lastAt": iso(to_cn(item.last_at))}
                for item in items
            ],
        }


__all__ = [
    "FOLLOW_STATUSES",
    "GetConversationUseCase",
    "GetLeadUseCase",
    "LeadQuery",
    "ListConversationsUseCase",
    "ListLeadsUseCase",
    "ListUnmatchedQueriesUseCase",
    "UNMATCHED_DEFAULT_DAYS",
    "UNMATCHED_SCAN_LIMIT",
    "UnmatchedQueryParams",
    "UpdateLeadUseCase",
]
