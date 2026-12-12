"""助教领域端口（Ports & Adapters 依赖倒置；只依赖 domain 自身与标准库）。"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from contexts.teaching_assistant.domain.models import (
    ConversationMessageItem, ConversationSummary, RetrievalHit, SourceRef,
)


@runtime_checkable
class EmbeddingPort(Protocol):
    """文本向量化端口（云端 Qwen 实现在 infrastructure）。"""

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        ...


@runtime_checkable
class RetrievalPort(Protocol):
    """向量检索端口。"""

    def search(self, query_vector: Sequence[float], *, top_k: int,
               min_score: float) -> list[RetrievalHit]:
        ...


@runtime_checkable
class ExplanationPort(Protocol):
    """把检索到的依据讲成人话的端口（LLM 或 Fake 实现）。"""

    def explain(self, question: str, context: str) -> str:
        ...


@runtime_checkable
class ConversationRepositoryPort(Protocol):
    """会话记录仓储端口。"""

    def save_turn(self, *, conversation_id: str, user_id: str,
                  question: str, answer: str,
                  sources: list[SourceRef]) -> None:
        ...


@runtime_checkable
class ConversationQueryPort(Protocol):
    """会话列表/详情查询端口：从 conversation_message 归组读出历史会话。"""

    def list_conversations(self, *, user_id: str) -> list[ConversationSummary]:
        ...

    def list_messages(self, *, conversation_id: str) -> list[ConversationMessageItem]:
        ...
