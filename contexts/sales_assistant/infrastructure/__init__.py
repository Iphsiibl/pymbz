"""infrastructure 层：端口实现（repository / adapter）。

依赖 domain 与 shared.infrastructure（db / llm / memory 等技术能力）。
"""

from __future__ import annotations

from contexts.sales_assistant.infrastructure.catalog import CategoryTreeCache, SqlCourseCatalog
from contexts.sales_assistant.infrastructure.memory import MemoryStoreAdapter
from contexts.sales_assistant.infrastructure.reply import LLMReplyComposer
from contexts.sales_assistant.infrastructure.repository import (
    SqlConversationRepository,
    SqlLeadRepository,
)

__all__ = [
    "CategoryTreeCache",
    "LLMReplyComposer",
    "MemoryStoreAdapter",
    "SqlConversationRepository",
    "SqlCourseCatalog",
    "SqlLeadRepository",
]
