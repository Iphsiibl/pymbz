"""学情对话记忆适配器（包装 shared.infrastructure.memory.MemoryPort）。

实现 domain.ports.ConversationMemoryPort，屏蔽共享基础设施类型，
避免 application 层直接依赖 shared.infrastructure.memory。
"""

from __future__ import annotations

from contexts.learning_analytics.domain.models import ChatTurn
from shared.infrastructure.memory import MemoryPort


class SharedMemoryAdapter:
    """将 shared.infrastructure.memory.MemoryPort 适配为领域 ConversationMemoryPort。"""

    def __init__(self, memory: MemoryPort) -> None:
        self._memory = memory

    def get_history(self, conversation_id: str, *, limit: int = 10) -> list[ChatTurn]:
        messages = self._memory.history(conversation_id)
        if limit > 0:
            messages = messages[-limit:]
        return [ChatTurn(role=msg.role, content=msg.content) for msg in messages]

    def append_turn(
        self,
        conversation_id: str,
        *,
        user_message: str,
        assistant_reply: str,
    ) -> None:
        self._memory.append(conversation_id, "user", user_message)
        self._memory.append(conversation_id, "assistant", assistant_reply)


__all__ = ["SharedMemoryAdapter"]
