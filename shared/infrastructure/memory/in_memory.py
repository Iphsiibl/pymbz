"""内存版会话记忆（开发与测试用；上线可换 Redis 适配器，端口不变）。"""

from __future__ import annotations

from shared.infrastructure.memory.port import MemoryMessage


class InMemoryMemory:
    def __init__(self) -> None:
        self._store: dict[str, list[MemoryMessage]] = {}

    def append(self, session_id: str, role: str, content: str) -> None:
        self._store.setdefault(session_id, []).append(
            MemoryMessage(role=role, content=content)
        )

    def history(self, session_id: str) -> list[MemoryMessage]:
        return list(self._store.get(session_id, []))

    def clear(self, session_id: str) -> None:
        self._store.pop(session_id, None)
