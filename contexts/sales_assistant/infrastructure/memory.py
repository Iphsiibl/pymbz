"""运行期会话记忆适配器。

包装 shared 的 `InMemoryMemory`（`MemoryPort`），对外暴露 domain 的 `DialogueTurn`，
让 application 层不感知 shared.infrastructure 的实现细节（FR-001 :350 多轮记忆）。
"""

from __future__ import annotations

from collections.abc import Sequence

from contexts.sales_assistant.domain.ports import DialogueTurn
from shared.infrastructure.memory.in_memory import InMemoryMemory
from shared.infrastructure.memory.port import MemoryPort


class MemoryStoreAdapter:
    """`DialogueMemoryPort` 实现。"""

    def __init__(self, store: MemoryPort | None = None) -> None:
        self._store: MemoryPort = store or InMemoryMemory()

    def append(self, session_id: str, role: str, content: str) -> None:
        self._store.append(session_id, role, content)

    def history(self, session_id: str) -> Sequence[DialogueTurn]:
        return [
            DialogueTurn(role=message.role, content=message.content)
            for message in self._store.history(session_id)
        ]
