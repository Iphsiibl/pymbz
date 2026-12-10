"""LLM 端口（需求书 §6.5.1 :233、§8.5.1 :509-511）。

Agent 之间用结构化 schema 通信，不用自然语言交接——所以端口提供 complete_json。
实现放在 infrastructure，本文件只定义接口（Ports & Adapters 依赖倒置）。
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class LLMPort(Protocol):
    """大模型客户端端口。"""

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        """自由文本补全。"""
        ...

    def complete_json(
        self,
        prompt: str,
        *,
        schema: dict[str, Any] | None = None,
        system: str | None = None,
    ) -> dict[str, Any]:
        """要求返回 JSON。

        解析失败时由实现内部重试一次；仍失败抛 LLMInvalidJsonError
        （需求书 :784「重试一次，仍失败则该题丢弃并记录日志」）。
        """
        ...
