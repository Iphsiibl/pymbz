"""OpenAI 兼容适配器测试（httpx MockTransport，不发真请求）。"""

from __future__ import annotations

import json

import httpx
import pytest

from shared.common.exception import (
    ErrorCode,
    LLMInvalidJsonError,
    LLMRateLimitedError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from shared.infrastructure.llm.factory import get_llm
from shared.infrastructure.llm.openai_compat_adapter import OpenAICompatAdapter

_BASE = "https://api.test.com"


def _make(handler) -> OpenAICompatAdapter:
    return OpenAICompatAdapter(
        base_url=_BASE, api_key="sk-test", model="test-model", transport=httpx.MockTransport(handler)
    )


def _ok(content: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_complete_returns_text() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("Authorization")
        seen["url"] = str(request.url)
        seen["model"] = request.read()
        return _ok("你好，世界")

    adapter = _make(handler)
    assert adapter.complete("问题") == "你好，世界"
    assert seen["auth"] == "Bearer sk-test"
    assert seen["url"] == f"{_BASE}/chat/completions"
    assert b"test-model" in seen["model"]


def test_complete_json_parses_valid_json() -> None:
    adapter = _make(lambda req: _ok('{"a": 1}'))
    assert adapter.complete_json("p") == {"a": 1}


def test_complete_json_strips_code_fence() -> None:
    adapter = _make(lambda req: _ok('```json\n{"a": 1}\n```'))
    assert adapter.complete_json("p") == {"a": 1}


def test_complete_json_retries_once_then_succeeds() -> None:
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return _ok("不是 JSON" if calls["n"] == 1 else '{"ok": true}')

    adapter = _make(handler)
    assert adapter.complete_json("p") == {"ok": True}
    assert calls["n"] == 2  # 首次失败 + 重试一次（需求书 :784）


def test_complete_json_two_failures_raises_invalid_json() -> None:
    adapter = _make(lambda req: _ok("不是 JSON"))
    with pytest.raises(LLMInvalidJsonError):
        adapter.complete_json("p")
    assert adapter.call_count == 2  # 只重试一次，不会无限调用


def test_http_500_raises_unavailable() -> None:
    adapter = _make(lambda req: httpx.Response(500, text="boom"))
    with pytest.raises(LLMUnavailableError):
        adapter.complete("p")


def test_network_error_raises_unavailable() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("连接被重置")

    adapter = _make(handler)
    with pytest.raises(LLMUnavailableError):
        adapter.complete("p")


def test_http_429_raises_rate_limited() -> None:
    """上游限流单独成类（30004），与练习每日限额（20001）区分。"""
    adapter = _make(lambda req: httpx.Response(429, text="slow down"))
    with pytest.raises(LLMRateLimitedError) as exc_info:
        adapter.complete("p")
    assert exc_info.value.code == ErrorCode.LLM_RATE_LIMITED
    assert exc_info.value.http_status == 429


def test_timeout_raises_timeout_error() -> None:
    """超时单独成类（30003），前端可提示「响应超时」而非笼统的「服务不可用」。"""

    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("读超时")

    adapter = _make(handler)
    with pytest.raises(LLMTimeoutError) as exc_info:
        adapter.complete("p")
    assert exc_info.value.code == ErrorCode.LLM_TIMEOUT
    assert exc_info.value.http_status == 504


def test_refined_llm_errors_stay_backward_compatible() -> None:
    """细分异常继承 LLMUnavailableError，现有 except 分支不受影响。"""
    assert issubclass(LLMTimeoutError, LLMUnavailableError)
    assert issubclass(LLMRateLimitedError, LLMUnavailableError)


def test_malformed_success_payload_raises_unavailable() -> None:
    adapter = _make(lambda req: httpx.Response(200, json={"unexpected": True}))
    with pytest.raises(LLMUnavailableError):
        adapter.complete("p")


# ------------------------------------------------------------------ 工厂


def test_factory_real_provider_with_full_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "real")
    monkeypatch.setenv("LLM_BASE_URL", "https://api.deepseek.com")
    monkeypatch.setenv("LLM_API_KEY", "sk-x")
    monkeypatch.setenv("LLM_MODEL", "deepseek-chat")
    llm = get_llm()
    assert isinstance(llm, OpenAICompatAdapter)
    assert llm.model == "deepseek-chat"


def test_factory_real_provider_missing_config_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "real")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    with pytest.raises(LLMUnavailableError):
        get_llm()


def test_factory_fake_provider_still_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    from shared.infrastructure.llm import FakeLLMAdapter

    assert isinstance(get_llm(), FakeLLMAdapter)


def test_factory_unknown_provider_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "nope")
    with pytest.raises(NotImplementedError):
        get_llm()


# ------------------------------------------------------------------ 审查加固（2026-12-11，组员 1 审查报告 R1/R3/R4/R5/S3）


def test_call_count_matches_calls_list() -> None:
    """R1：calls 记录与 call_count property 同源，按调用次序可断言。"""
    adapter = _make(lambda req: _ok("ok"))
    adapter.complete("一")
    adapter.complete("二")
    assert adapter.call_count == len(adapter.calls) == 2
    assert adapter.calls[0].prompt == "一"
    assert adapter.calls[1].prompt == "二"


def test_content_null_raises_unavailable() -> None:
    """S3：安全过滤时部分服务返回 content=null，按结构异常处理而非静默返回 None。"""
    adapter = _make(
        lambda req: httpx.Response(200, json={"choices": [{"message": {"content": None}}]})
    )
    with pytest.raises(LLMUnavailableError):
        adapter.complete("p")


def test_http_error_message_contains_endpoint() -> None:
    """R5：base_url 配错时错误信息要能一眼定位到实际端点。"""
    adapter = _make(lambda req: httpx.Response(404, text="nope"))
    with pytest.raises(LLMUnavailableError) as exc_info:
        adapter.complete("p")
    assert f"{_BASE}/chat/completions" in str(exc_info.value)
    assert "test-model" in str(exc_info.value)


def test_sampling_params_passed_through() -> None:
    """R4：temperature / max_tokens 透传服务端。"""
    seen: dict = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen.update(json.loads(req.read()))
        return _ok("ok")

    adapter = _make(handler)
    adapter.complete("p", temperature=0.2, max_tokens=512)
    assert seen["temperature"] == 0.2
    assert seen["max_tokens"] == 512


def test_payload_clean_by_default() -> None:
    """默认（开关全关）payload 不携带采样与 response_format 字段，行为与旧版一致。"""
    seen: dict = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen.update(json.loads(req.read()))
        return _ok("ok")

    adapter = _make(handler)
    adapter.complete("p")
    assert "temperature" not in seen
    assert "max_tokens" not in seen
    assert "response_format" not in seen


def test_response_format_switch_on() -> None:
    """R3：开关打开时请求带 response_format=json_object。"""
    seen: dict = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen.update(json.loads(req.read()))
        return _ok('{"a": 1}')

    adapter = OpenAICompatAdapter(
        base_url=_BASE,
        api_key="sk-test",
        model="test-model",
        transport=httpx.MockTransport(handler),
        response_format_json=True,
    )
    assert adapter.complete_json("p") == {"a": 1}
    assert seen["response_format"] == {"type": "json_object"}


_ADVICE_SCHEMA = {
    "type": "object",
    "properties": {"advice": {"type": "string"}},
    "required": ["advice"],
}


def test_schema_match_returns_on_first_call() -> None:
    """R3：结构合格一次通过，不触发重试。"""
    adapter = _make(lambda req: _ok('{"advice": "多练列表切片"}'))
    assert adapter.complete_json("p", schema=_ADVICE_SCHEMA) == {"advice": "多练列表切片"}
    assert adapter.call_count == 1


def test_schema_mismatch_retries_then_raises() -> None:
    """R3：结构不合格视同解析失败，重试一次后按约定丢弃。"""
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return _ok('{"wrong": "shape"}')

    adapter = _make(handler)
    with pytest.raises(LLMInvalidJsonError):
        adapter.complete_json("p", schema=_ADVICE_SCHEMA)
    assert calls["n"] == 2  # 只重试一次，不会无限调用


def test_factory_wires_response_format_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    """R3：LLM_RESPONSE_FORMAT 环境变量控制 JSON 模式开关，默认关。"""
    monkeypatch.setenv("LLM_PROVIDER", "real")
    monkeypatch.setenv("LLM_BASE_URL", "https://api.test.com")
    monkeypatch.setenv("LLM_API_KEY", "sk-x")
    monkeypatch.setenv("LLM_MODEL", "m")
    monkeypatch.setenv("LLM_RESPONSE_FORMAT", "json_object")
    assert get_llm().response_format_json is True

    monkeypatch.delenv("LLM_RESPONSE_FORMAT", raising=False)
    assert get_llm().response_format_json is False


# ------------------------------------------------------------------ 厂商扩展参数（R6）


def test_complete_sends_extra_body() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.read())
        return _ok("ok")

    adapter = OpenAICompatAdapter(
        base_url=_BASE,
        api_key="sk-test",
        model="test-model",
        transport=httpx.MockTransport(handler),
        extra_body={"enable_thinking": False},
    )
    assert adapter.complete("问题") == "ok"
    assert seen["body"]["enable_thinking"] is False
    assert seen["body"]["model"] == "test-model"


def test_complete_without_extra_body_leaves_payload_untouched() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.read())
        return _ok("ok")

    adapter = _make(handler)
    adapter.complete("问题")
    assert "enable_thinking" not in seen["body"]


def test_factory_reads_extra_body_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "real")
    monkeypatch.setenv("LLM_BASE_URL", "https://api.deepseek.com")
    monkeypatch.setenv("LLM_API_KEY", "sk-x")
    monkeypatch.setenv("LLM_MODEL", "deepseek-chat")
    monkeypatch.setenv("LLM_EXTRA_BODY", '{"enable_thinking": false}')
    llm = get_llm()
    assert isinstance(llm, OpenAICompatAdapter)
    assert llm.extra_body == {"enable_thinking": False}


def test_factory_ignores_invalid_extra_body(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "real")
    monkeypatch.setenv("LLM_BASE_URL", "https://api.deepseek.com")
    monkeypatch.setenv("LLM_API_KEY", "sk-x")
    monkeypatch.setenv("LLM_MODEL", "deepseek-chat")
    monkeypatch.setenv("LLM_EXTRA_BODY", "不是 JSON")
    llm = get_llm()
    assert isinstance(llm, OpenAICompatAdapter)
    assert llm.extra_body == {}
