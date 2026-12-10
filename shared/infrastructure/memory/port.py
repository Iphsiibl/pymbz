"""会话记忆端口（需求书 §6.5.1 :234）。

需求书 FR-006（:383）与 FR-009（:402）要求会话记录落库；
本端口只管"运行期多轮上下文"，落库由各领域的 repository 负责。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class MemoryMessage:
    role: str
    content: str


@runtime_checkable
class MemoryPort(Protocol):
    def append(self, session_id: str, role: str, content: str) -> None:
        """追加一条消息。"""
        ...

    def history(self, session_id: str) -> list[MemoryMessage]:
        """按时间顺序返回该会话的消息。"""
        ...

    def clear(self, session_id: str) -> None:
        """清空会话。"""
        ...
