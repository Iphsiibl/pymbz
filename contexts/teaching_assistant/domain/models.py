"""智能助教领域模型（dataclass，纯数据，无框架依赖）。"""
from __future__ import annotations

from dataclasses import dataclass, field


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


@dataclass
class AskResult:
    """一次答疑结果。"""
    answer: str
    has_evidence: bool
    sources: list[SourceRef] = field(default_factory=list)
    degraded: bool = False
