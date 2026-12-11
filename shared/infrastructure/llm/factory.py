"""LLM 工厂：按环境变量选择适配器（决策 P-08 修订：Provider 可切换）。

- `LLM_PROVIDER=fake`（默认）：`FakeLLMAdapter`，单测/CI/离线演示用，零成本；
- `LLM_PROVIDER=real`：`OpenAICompatAdapter`（OpenAI 兼容接口），
  需在 `.env` 配 `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL`（模板见 `.env.example`）；
  可选 `LLM_RESPONSE_FORMAT=json_object` 开服务端 JSON 模式
  （GLM/DeepSeek 等主流服务支持；报 HTTP 4xx 说明该服务不支持，删掉此行回退）；
  可选 `LLM_TIMEOUT` 覆盖超时秒数（默认 60）。
- 凭据只经环境变量注入，严禁写进代码与仓库。
"""

from __future__ import annotations

import os

from shared.common.exception import LLMUnavailableError
from shared.infrastructure.llm.fake_adapter import FakeLLMAdapter
from shared.infrastructure.llm.openai_compat_adapter import OpenAICompatAdapter
from shared.infrastructure.llm.port import LLMPort

_REAL_PROVIDERS = {"real", "openai", "http"}
_JSON_FORMAT_ON = {"json_object", "json", "1", "true", "yes", "on"}


def get_llm() -> LLMPort:
    provider = os.getenv("LLM_PROVIDER", "fake").lower()
    if provider == "fake":
        return FakeLLMAdapter(default_json={})
    if provider in _REAL_PROVIDERS:
        base_url = os.getenv("LLM_BASE_URL", "").rstrip("/")
        api_key = os.getenv("LLM_API_KEY", "")
        model = os.getenv("LLM_MODEL", "")
        if not base_url or not api_key or not model:
            raise LLMUnavailableError(
                "LLM 配置缺失：请在 .env 中设置 LLM_BASE_URL / LLM_API_KEY / LLM_MODEL（模板见 .env.example）"
            )
        timeout = float(os.getenv("LLM_TIMEOUT", "60"))
        response_format_json = os.getenv("LLM_RESPONSE_FORMAT", "").strip().lower() in _JSON_FORMAT_ON
        return OpenAICompatAdapter(
            base_url=base_url,
            api_key=api_key,
            model=model,
            timeout=timeout,
            response_format_json=response_format_json,
        )
    raise NotImplementedError(f"LLM_PROVIDER={provider!r} 不支持；可用值：fake / real")
