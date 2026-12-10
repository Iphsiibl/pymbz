"""OpenAI 兼容 Chat Completions 适配器（决策 P-08 修订）。

适用：DeepSeek / 通义 / 智谱 / Kimi / 本地 Ollama 等所有 OpenAI 兼容服务——
只需在 `.env` 配置 `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL`。

语义与 `FakeLLMAdapter` 一致（需求书 :784）：
- `complete_json` 解析失败自动重试一次，仍失败抛 `LLMInvalidJsonError`；
- HTTP 非 2xx 或网络异常抛 `LLMUnavailableError`（由上层降级提示，需求书 §11.1）。

凭据与地址只从 `.env` / 环境变量注入，严禁写进代码与仓库。
"""

from __future__ import annotations

from typing import Any

import httpx

from shared.common.exception import LLMInvalidJsonError, LLMUnavailableError
from shared.common.util import json_util


class OpenAICompatAdapter:
    """通过 OpenAI 兼容 `/chat/completions` 接口调用真实 LLM。"""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 60.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self._transport = transport
        self._client: httpx.Client | None = None
        self.call_count = 0

    def _get_client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                base_url=self.base_url,
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=self.timeout,
                transport=self._transport,
            )
        return self._client

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        """自由文本补全，返回 choices[0].message.content。"""
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload: dict[str, Any] = {"model": self.model, "messages": messages}
        try:
            resp = self._get_client().post("/chat/completions", json=payload)
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(f"无法连接 LLM 服务：{exc}") from exc
        if resp.status_code < 200 or resp.status_code >= 300:
            raise LLMUnavailableError(f"LLM 服务返回 HTTP {resp.status_code}")
        self.call_count += 1
        try:
            return resp.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMUnavailableError("LLM 服务响应结构异常") from exc

    def complete_json(
        self,
        prompt: str,
        *,
        schema: dict[str, Any] | None = None,
        system: str | None = None,
    ) -> dict[str, Any]:
        """要求返回 JSON：解析失败自动重试一次，仍失败抛 LLMInvalidJsonError。"""
        for _ in range(2):  # 首次 + 重试一次（需求书 :784）
            raw = self.complete(prompt, system=system)
            try:
                return json_util.loads(raw)
            except json_util.JsonParseError:
                continue
        raise LLMInvalidJsonError("LLM 两次输出均无法解析为 JSON，已按约定丢弃")
