"""OpenAI 兼容 Chat Completions 适配器（决策 P-08 修订；2026-12-11 按组员审查加固）。

适用：DeepSeek / 通义 / 智谱 / Kimi / 本地 Ollama 等所有 OpenAI 兼容服务——
只需在 `.env` 配置 `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL`。

语义与 `FakeLLMAdapter` 一致（需求书 :784）：
- `complete_json` 解析失败自动重试一次，仍失败抛 `LLMInvalidJsonError`；
- HTTP 非 2xx 或网络异常抛 `LLMUnavailableError`（由上层降级提示，需求书 §11.1）。

审查加固项（组员 1 审查报告 2026-12-11）：
- R1 调用记录改为 `calls.append` + `call_count` property，与 Fake 同语义；
  `list.append` 在 CPython 下原子，D-17 按视频并行出题时计数可靠；
- R2 `httpx.Client` 改为构造期一次性建立，消除懒加载首调竞态
  （Client 建立时不联网，仅首次请求建连）；
- R3 `complete_json` 支持服务端 JSON 模式（`response_format=json_object`，
  构造开关 `response_format_json` / 环境变量 `LLM_RESPONSE_FORMAT` 控制，
  默认关——部分兼容服务不支持该字段）与 schema 轻量结构校验；
- R4 `complete` / `complete_json` 增加可选 `temperature` / `max_tokens`，
  成功响应的 `usage` 记入日志；
- R5 错误信息带实际端点 URL 与模型名（只含 base_url，绝不含密钥头）；
- S3 服务商安全过滤返回 `content=null` 时按结构异常抛 `LLMUnavailableError`。

凭据与地址只从 `.env` / 环境变量注入，严禁写进代码与仓库。
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import httpx

from shared.common.exception import (
    LLMInvalidJsonError,
    LLMRateLimitedError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from shared.common.util import json_util
from shared.infrastructure.llm.port import LLMCall
from shared.infrastructure.observability import get_logger

logger = get_logger(__name__)

# schema 轻量校验支持的 JSON 类型（覆盖出题/建议场景的子集，不追完整规范）
_TYPE_CHECKS: dict[str, tuple[type, ...]] = {
    "string": (str,),
    "number": (int, float),
    "boolean": (bool,),
    "array": (list,),
    "object": (dict,),
    "null": (type(None),),
}


def _matches_schema(data: Any, schema: dict[str, Any]) -> bool:
    """按 JSON Schema 子集（type/properties/required）做轻量结构校验。

    只查 required 键存在 + 已声明字段的粗类型，结构不合格由调用方按
    「解析失败」处理进入重试，足够拦住 LLM 的字段错位，不引第三方依赖。
    """
    if not isinstance(data, dict):
        return False
    for key in schema.get("required", []):
        if key not in data:
            return False
    for key, spec in schema.get("properties", {}).items():
        if key not in data:
            continue
        expected = _TYPE_CHECKS.get(spec.get("type")) if isinstance(spec, dict) else None
        if expected and not isinstance(data[key], expected):
            return False
    return True


class OpenAICompatAdapter:
    """通过 OpenAI 兼容 `/chat/completions` 接口调用真实 LLM。"""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 60.0,
        transport: httpx.BaseTransport | None = None,
        response_format_json: bool = False,
        extra_body: dict[str, Any] | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.response_format_json = response_format_json  # R3 开关，默认关
        # R6：厂商私有扩展参数（如千问的 enable_thinking=false），
        # 透传到请求体顶层；空字典表示不改请求体
        self.extra_body = dict(extra_body or {})
        # R2：构造期建好（工厂在单线程里完成），不做 if None 懒加载
        self._client = httpx.Client(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {self.api_key}"},
            timeout=self.timeout,
            transport=transport,
        )
        # R1：与 Fake 同语义的调用记录；append 原子，并发下计数可靠
        self.calls: list[LLMCall] = []

    @property
    def call_count(self) -> int:
        """已发起的 LLM 调用次数（含失败与重试，与 FakeLLMAdapter 对齐）。"""
        return len(self.calls)

    def complete(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> str:
        """自由文本补全，返回 choices[0].message.content。"""
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload: dict[str, Any] = {"model": self.model, "messages": messages}
        if temperature is not None:
            payload["temperature"] = temperature
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if response_format is not None:
            payload["response_format"] = response_format
        if self.extra_body:  # R6：厂商扩展参数（如 enable_thinking）
            payload.update(self.extra_body)
        self.calls.append(
            LLMCall(prompt=prompt, system=system, schema=None,
                    temperature=temperature, max_tokens=max_tokens)
        )
        try:
            resp = self._client.post("/chat/completions", json=payload)
        except httpx.TimeoutException as exc:
            # 超时单独成类（30003）：前端可提示「响应超时」而非笼统的「服务不可用」
            raise LLMTimeoutError(
                f"LLM 服务响应超时（{self.base_url}/chat/completions，model={self.model}）：{exc}"
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(
                f"无法连接 LLM 服务（{self.base_url}/chat/completions）：{exc}"
            ) from exc
        if resp.status_code == 429:
            # 上游限流单独成类（30004），与练习每日限额（20001）区分
            raise LLMRateLimitedError(
                f"LLM 服务限流（HTTP 429，{self.base_url}/chat/completions，model={self.model}）"
            )
        if resp.status_code < 200 or resp.status_code >= 300:
            # R5：带上端点与模型名，base_url 配错时一眼定位；不含任何凭据
            raise LLMUnavailableError(
                f"LLM 服务返回 HTTP {resp.status_code}"
                f"（{self.base_url}/chat/completions，model={self.model}）"
            )
        try:
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            usage = data.get("usage")
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMUnavailableError(
                f"LLM 服务响应结构异常"
                f"（{self.base_url}/chat/completions，model={self.model}）"
            ) from exc
        if not isinstance(content, str):  # S3：安全过滤时 content 可能为 null
            raise LLMUnavailableError(
                f"LLM 返回的 content 非字符串（可能被安全过滤截断），model={self.model}"
            )
        if usage:  # R4：token 消耗可观测（成本口径见部署手册/周报）
            logger.info(
                "LLM usage model=%s prompt_tokens=%s completion_tokens=%s total_tokens=%s",
                self.model,
                usage.get("prompt_tokens"),
                usage.get("completion_tokens"),
                usage.get("total_tokens"),
            )
        return content

    def stream(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> Iterator[str]:
        """流式补全：POST `stream=true`，逐块 yield `choices[0].delta.content`。

        异常语义与 `complete` 一致（超时/连接/HTTP/限流都转成对应异常类）；
        `data: [DONE]` 结束。骨架行（只有 role 没有 content）跳过，
        网络中断在生成器内抛出，由上层话术层降级兜底。
        """
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": True,
        }
        if temperature is not None:
            payload["temperature"] = temperature
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if self.extra_body:
            payload.update(self.extra_body)
        self.calls.append(
            LLMCall(prompt=prompt, system=system, schema=None,
                    temperature=temperature, max_tokens=max_tokens)
        )
        try:
            with self._client.stream("POST", "/chat/completions", json=payload) as resp:
                if resp.status_code == 429:
                    raise LLMRateLimitedError(
                        f"LLM 服务限流（HTTP 429，{self.base_url}/chat/completions，model={self.model}）"
                    )
                if resp.status_code < 200 or resp.status_code >= 300:
                    raise LLMUnavailableError(
                        f"LLM 服务返回 HTTP {resp.status_code}"
                        f"（{self.base_url}/chat/completions，model={self.model}）"
                    )
                for line in resp.iter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        continue
                    try:
                        chunk = json.loads(raw)
                        choices = chunk.get("choices") or []
                        delta = choices[0].get("delta", {}) if choices else {}
                        content = delta.get("content")
                    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
                        continue  # 单块解析失败跳过，不中断整条流
                    if content:
                        yield content
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError(
                f"LLM 流式响应超时（{self.base_url}/chat/completions，model={self.model}）：{exc}"
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(
                f"无法连接 LLM 服务（{self.base_url}/chat/completions）：{exc}"
            ) from exc

    def complete_json(
        self,
        prompt: str,
        *,
        schema: dict[str, Any] | None = None,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        """要求返回 JSON：解析失败自动重试一次，仍失败抛 LLMInvalidJsonError。

        传了 schema 时做轻量结构校验，不合格视同解析失败进入重试；
        `response_format_json` 开启时请求服务端 JSON 模式（服务不支持会报
        HTTP 4xx → `LLMUnavailableError`，此时关闭 `.env` 的
        `LLM_RESPONSE_FORMAT` 即可回退，无需改代码）。
        """
        response_format = {"type": "json_object"} if self.response_format_json else None
        for _ in range(2):  # 首次 + 重试一次（需求书 :784）
            raw = self.complete(
                prompt,
                system=system,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format=response_format,
            )
            try:
                data = json_util.loads(raw)
            except json_util.JsonParseError:
                continue
            if schema is not None and not _matches_schema(data, schema):
                continue
            return data
        raise LLMInvalidJsonError("LLM 两次输出均无法解析为 JSON，已按约定丢弃")
