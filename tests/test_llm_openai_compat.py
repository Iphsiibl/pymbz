"""OpenAI 兼容适配器测试（httpx MockTransport，不发真请求）。"""

from __future__ import annotations

import httpx
import pytest

from shared.common.exception import LLMInvalidJsonError, LLMUnavailableError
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
