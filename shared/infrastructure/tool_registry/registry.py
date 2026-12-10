"""工具注册基础设施（需求书 §6.5.1 :236）。

v1.0 只提供注册表骨架，供各 Agent 登记可调用工具；不含任何业务工具。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


class ToolRegistry:
    """按名字注册/查询可调用工具。"""

    def __init__(self) -> None:
        self._tools: dict[str, Callable[..., Any]] = {}

    def register(self, name: str, func: Callable[..., Any]) -> None:
        if name in self._tools:
            raise ValueError(f"工具已注册: {name}")
        self._tools[name] = func

    def get(self, name: str) -> Callable[..., Any]:
        if name not in self._tools:
            raise KeyError(f"未注册的工具: {name}")
        return self._tools[name]

    def names(self) -> list[str]:
        return sorted(self._tools)


registry = ToolRegistry()
