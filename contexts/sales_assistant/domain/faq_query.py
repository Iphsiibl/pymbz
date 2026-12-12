"""FAQ 检索的 query 改写（SA-13 补强）。

问题：多轮里用户只说「那服务多久」「这个怎么收费」，单句向量检索会漏掉前文主题，
命中率明显低于完整问句。这里做一条**纯规则**的轻量改写：只在句子里出现指代/承接词时，
把上一条用户消息拼到前面，帮 embedding 找到主题；完整问句原样不动，避免把检索带偏。

不调 LLM、不查库，纯函数，方便单测。
"""

from __future__ import annotations

from collections.abc import Sequence

# 指代/承接开头：出现这些词说明这句话依赖上文
_CONTEXT_PREFIXES: tuple[str, ...] = (
    "那",
    "这",
    "它",
    "还有",
    "再",
    "另外",
    "同样",
    "刚说",
    "上面",
)

# 句子里的指代词（不要求在开头，如「它服务多久」）
_CONTEXT_MARKERS: tuple[str, ...] = ("它", "这个", "那个", "这些", "上面", "刚才")

# 太长的句子一般自带主题，不做拼接，避免把两条问题混成一个语义
_MAX_ECHO_LENGTH = 16


def needs_context(text: str) -> bool:
    """判断这句话是否需要靠上文补全主题。"""
    clean = (text or "").strip()
    if not clean:
        return False
    if len(clean) > _MAX_ECHO_LENGTH:
        return False
    if any(clean.startswith(prefix) for prefix in _CONTEXT_PREFIXES):
        return True
    return any(marker in clean for marker in _CONTEXT_MARKERS)


def build_search_query(message: str, recent_user_messages: Sequence[str] = ()) -> str:
    """拼检索用的 query：需要上文时接上一条用户原话，否则原样返回。"""
    text = (message or "").strip()
    if not text or not recent_user_messages:
        return text
    if not needs_context(text):
        return text
    previous = (recent_user_messages[-1] or "").strip()
    if not previous or previous == text:
        return text
    return f"{previous} {text}"


__all__ = ["build_search_query", "needs_context"]
