"""LLM 端口（需求书 §6.5.1 :233、§8.5.1 :509-511）。

Agent 之间用结构化 schema 通信，不用自然语言交接——所以端口提供 complete_json。
实现放在 infrastructure，本文件只定义接口（Ports & Adapters 依赖倒置）。

本端口不在冻结契约守卫范围（tests/test_ports_contract.py 只守 self_practice
端口），采样参数等扩展走"可选关键字参数、默认值不变"的兼容式演进。
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


@dataclass
class LLMCall:
    """一次 LLM 调用的记录。两个适配器共用，测试据此断言"调用了几次、传了什么"。"""

    prompt: str
    system: str | None
    schema: dict[str, Any] | None
    temperature: float | None = None
    max_tokens: int | None = None


@runtime_checkable
class LLMPort(Protocol):
    """大模型客户端端口。"""

    def complete(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        """自由文本补全。采样参数可选；不传由服务端默认值决定。"""
        ...

    def stream(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> Iterator[str]:
        """流式自由文本补全：逐块 yield 文本增量。

        与 `complete` 语义一致，但把 OpenAI 兼容服务的 SSE delta 透传给调用方，
        用于咨询助手的逐字流式答复；不传采样参数时由服务端默认值决定。
        """
        ...

    def complete_json(
        self,
        prompt: str,
        *,
        schema: dict[str, Any] | None = None,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        """要求返回 JSON。

        解析失败时由实现内部重试一次；仍失败抛 LLMInvalidJsonError
        （需求书 :784「重试一次，仍失败则该题丢弃并记录日志」）。
        实现可对传了 schema 的结果做结构校验，不合格视同解析失败。
        """
        ...
