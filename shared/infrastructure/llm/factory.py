"""LLM 工厂：按环境变量选适配器。

决策 P-08：v1.0 只提供 fake；真实 provider 留位，不实现。
"""

from __future__ import annotations

import os

from shared.infrastructure.llm.fake_adapter import FakeLLMAdapter
from shared.infrastructure.llm.port import LLMPort


def get_llm() -> LLMPort:
    provider = os.getenv("LLM_PROVIDER", "fake").lower()
    if provider == "fake":
        return FakeLLMAdapter(default_json={})
    raise NotImplementedError(
        f"LLM_PROVIDER={provider!r} 尚未实现；v1.0 只支持 fake（决策 P-08）"
    )
