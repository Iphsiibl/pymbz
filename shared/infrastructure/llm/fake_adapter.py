"""Fake LLM 适配器（决策 P-08：全程不接真实 LLM）。

用途：单测与本地联调。它按"提示词里的关键词"返回固定 JSON，
并记录每次调用，方便测试断言"是否调用了 LLM、调用了几次"。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from shared.common.util import json_util


@dataclass
class LLMCall:
    prompt: str
    system: str | None
    schema: dict[str, Any] | None


@dataclass
class FakeLLMAdapter:
    """可编程的假 LLM。

    用法：
        llm = FakeLLMAdapter(responses=['{"a": 1}', 'not json', '{"a": 2}'])
        llm.complete_json("...")   # 第一次返回 {"a": 1}
    responses 用完后重复返回最后一条；responses 为空时返回 default_json。
    """

    responses: list[str] = field(default_factory=list)
    default_json: dict[str, Any] = field(default_factory=dict)
    calls: list[LLMCall] = field(default_factory=list)
    retry_on_invalid_json: bool = True

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        self.calls.append(LLMCall(prompt=prompt, system=system, schema=None))
        return self._next_raw()

    def complete_json(
        self,
        prompt: str,
        *,
        schema: dict[str, Any] | None = None,
        system: str | None = None,
    ) -> dict[str, Any]:
        self.calls.append(LLMCall(prompt=prompt, system=system, schema=schema))
        try:
            return json_util.loads(self._next_raw())
        except json_util.JsonParseError:
            if not self.retry_on_invalid_json:
                raise
            # 需求书 :784：重试一次
            self.calls.append(LLMCall(prompt=prompt, system=system, schema=schema))
            return json_util.loads(self._next_raw())

    @property
    def call_count(self) -> int:
        return len(self.calls)

    def _next_raw(self) -> str:
        if not self.responses:
            return json_util.dumps(self.default_json)
        index = min(len(self.calls) - 1, len(self.responses) - 1)
        return self.responses[index]
