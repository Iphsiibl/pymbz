"""智能助教领域模型（dataclass，纯数据，无框架依赖）。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class ConversationSummary:
    """会话列表中的一条会话（由 conversation_message 按 conversation_id 归组）。"""
    conversation_id: str
    title: str            # 首条 user 消息截断
    message_count: int    # 组内消息条数（user + assistant）
    last_time: datetime   # 组内最新消息时间（naive UTC）


@dataclass(frozen=True)
class ConversationMessageItem:
    """会话详情中的一条已落库消息。"""
    role: str             # user / assistant
    message: str
    sources: list[dict] | None
    create_time: datetime


@dataclass(frozen=True)
class RetrievalHit:
    """一次向量检索命中。"""
    chunk_id: str
    doc_id: str
    title: str
    anchor: str
    content: str
    score: float
    strategy: str = ""


@dataclass(frozen=True)
class SourceRef:
    """溯源引用（回给前端/落库）。字段按 API 契约 camelCase 在 interface 层转换。"""
    chapter_id: str
    chapter_title: str
    video_id: str
    anchor: str
    excerpt: str
    score: float = 0.0
    doc_title: str = ""  # 文献/课件名称（如 15_大模型Agent），与切片标题区分


@dataclass
class AskResult:
    """一次答疑结果。"""
    answer: str
    has_evidence: bool
    sources: list[SourceRef] = field(default_factory=list)
    degraded: bool = False
