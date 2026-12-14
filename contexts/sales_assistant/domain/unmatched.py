"""未命中问题沉淀（SA-14）。

问题：FAQ 没命中、意图又没听懂时，用户这句原话只进了日志，运营看不到，
知识库也就永远补不上——这是 RAG 系统唯一可持续的优化闭环。

本模块只做两件事，纯函数、不碰存储与 LLM：
1. `needs_attention()`：这句话是否"该被运营看见"；
2. `aggregate()`：同一种问法合并计数，按出现次数排出待补清单。

口径为什么这么定：
- **已答上不算缺口**：FAQ 命中说明知识库覆盖了，不进清单；
- **依赖上文的短句跳过**：像"那这个呢""它多少钱"，单独判定必然误判，
  宁可不记，也不要拿噪声淹没运营；
- **寒暄跳过**："你好""在吗"不是知识缺口；
- 剩下三类才记，且分得清根因：
  - `ANSWER_FAQ` 无命中 —— 用户问了业务问题，知识库没这条（最该补）；
  - `CLARIFY` —— 说了但没听懂，多半缺口语说法/别名；
  - `ASK_LEVEL1` —— 没识别出方向，可能是新方向或非常规表达。
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from contexts.sales_assistant.domain.faq_query import needs_context
from contexts.sales_assistant.domain.value_objects import GuidanceAction, Intent
from shared.common.util.string_util import normalize_text

# 只有这三类动作在"无 FAQ 命中"时才算没答上；ASK_LEVEL2 / RECOMMEND / NO_MATCH
# 都是流程中的正常引导，用户下一轮会继续，不该进缺口清单。
_AUDIT_ACTIONS: frozenset[GuidanceAction] = frozenset(
    {
        GuidanceAction.ANSWER_FAQ,
        GuidanceAction.CLARIFY,
        GuidanceAction.ASK_LEVEL1,
    }
)

_GREETINGS: frozenset[str] = frozenset(
    {
        "你好",
        "您好",
        "你们好",
        "在吗",
        "在么",
        "在不在",
        "有人吗",
        "有人么",
        "哈喽",
        "嗨",
        "hi",
        "hello",
        "hey",
        "喂",
        "客服",
        "老师好",
    }
)

# 开放式询问：用户没给方向，系统把四个方向摆出来就是有效回答，不该算缺口。
# 实测「有什么课程推荐？」会被记成 ask_level1 且因重复出现排到清单第一，
# 把「Jaavaee」这种真正该补别名的问题挤下去——噪声比漏记更伤。
_OPEN_ENDED: tuple[str, ...] = (
    "推荐",
    "有什么课",
    "学什么",
    "怎么学",
    "哪个好",
    "适合我",
    "怎么选",
    "想学点什么",
    "了解一下",
    "了解下",
)


def _key(text: str) -> str:
    """聚合键：去标点与空白、小写，让「学费多少？」和「学费多少」合并成一条。"""
    return re.sub(r"[^\w\u4e00-\u9fff]+", "", normalize_text(text).casefold())


def is_noise(text: str) -> bool:
    """寒暄与过短碎片不是知识缺口。"""
    key = _key(text)
    return len(key) < 2 or key in _GREETINGS


def is_open_ended(query: str) -> bool:
    """开放式询问：用户没指向具体方向，系统反问你学什么就是答上了。"""
    return any(word in query for word in _OPEN_ENDED)


def needs_attention(intent: Intent, *, faq_hits: int, query: str = "") -> bool:
    """本轮是否"没答上"：FAQ 没命中，且状态机落在这三类里。

    `ASK_LEVEL1` 要看问法：开放式询问（"有什么课程推荐"）系统反问方向是有效回答，
    只有用户明显给了指向却没识别出来（错别字、新方向）才算真缺口。
    """
    if faq_hits > 0:
        return False
    if intent.action is GuidanceAction.ASK_LEVEL1 and is_open_ended(query):
        return False
    return intent.action in _AUDIT_ACTIONS


def is_auditable(query: str) -> bool:
    """单句是否值得送去做判定：太短、寒暄、依赖上文的一律跳过。

    跳过"依赖上文"是关键：这类句子单独看必然像"没听懂"，
    记进来只会让清单里全是「那这个呢」，运营反而看不到真问题。
    """
    return not is_noise(query) and not needs_context(query)


@dataclass(frozen=True, slots=True)
class UnmatchedCandidate:
    """一条待审计的用户原话（来自 conversation_message 的 user 消息）。"""

    query: str
    conversation_id: str
    created_at: datetime
    intent: Intent


@dataclass(frozen=True, slots=True)
class UnmatchedQuery:
    """聚合后的一条缺口：同一问法出现几次、最近一次是什么状态。"""

    query: str
    count: int
    last_at: datetime
    conversation_id: str
    level1: str | None
    action: GuidanceAction

    def to_api(self) -> dict[str, object]:
        """管理端列表字段（时间由调用方按 +08:00 序列化）。"""
        return {
            "query": self.query,
            "count": self.count,
            "lastAt": self.last_at,
            "conversationId": self.conversation_id,
            "level1": self.level1,
            "action": self.action.value,
        }


def aggregate(
    candidates: Sequence[UnmatchedCandidate],
    *,
    limit: int = 50,
) -> list[UnmatchedQuery]:
    """同问法合并计数，按「出现次数 → 最近时间」降序。

    合并时保留**最近一次**的会话与状态：运营点进去要看的是最新那条对话。
    """
    buckets: dict[str, UnmatchedQuery] = {}
    for candidate in candidates:
        key = _key(candidate.query) or candidate.query
        previous = buckets.get(key)
        if previous is None:
            buckets[key] = UnmatchedQuery(
                query=candidate.query.strip(),
                count=1,
                last_at=candidate.created_at,
                conversation_id=candidate.conversation_id,
                level1=candidate.intent.level1,
                action=candidate.intent.action,
            )
            continue
        # 合并时状态跟「最近一次」走：运营点进去要看的是最新那条对话
        is_newer = candidate.created_at >= previous.last_at
        buckets[key] = UnmatchedQuery(
            query=previous.query,
            count=previous.count + 1,
            last_at=max(previous.last_at, candidate.created_at),
            conversation_id=candidate.conversation_id if is_newer else previous.conversation_id,
            level1=candidate.intent.level1 if is_newer else previous.level1,
            action=candidate.intent.action if is_newer else previous.action,
        )

    ordered = sorted(buckets.values(), key=lambda item: (item.count, item.last_at), reverse=True)
    return ordered[: max(1, limit)]


__all__ = [
    "UnmatchedCandidate",
    "UnmatchedQuery",
    "aggregate",
    "is_auditable",
    "is_noise",
    "is_open_ended",
    "needs_attention",
]
