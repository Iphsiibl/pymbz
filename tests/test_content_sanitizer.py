"""课件改写适配器测试。

改写是出题的**可选前置步骤**：失败必须回退原文，不能因为纠错失败让整个练习出不来。
"""

from __future__ import annotations

from typing import Any

import pytest

from contexts.exam_paper_generation.infrastructure.sanitizer import LLMContentSanitizer
from shared.common.exception import LLMUnavailableError
from shared.infrastructure.llm.fake_adapter import FakeLLMAdapter


class _RaisingLLM:
    """调用即抛错的替身。"""

    def __init__(self, error: Exception) -> None:
        self._error = error

    def complete(self, prompt: str, **kwargs: Any) -> str:
        raise self._error

    def complete_json(self, prompt: str, **kwargs: Any) -> dict[str, Any]:
        raise self._error


def test_sanitize_returns_cleaned_text() -> None:
    original = "过拟合指模型在训练集上表现很好，在测试集上表现很差。" * 3
    cleaned = "过拟合指模型在训练集上表现很好，在测试集上表现很差。" * 3 + "（已校对）"
    llm = FakeLLMAdapter(responses=[cleaned])
    result = LLMContentSanitizer(llm=llm).sanitize(text=original)
    assert result == cleaned


def test_sanitize_passes_system_and_zero_temperature() -> None:
    """改写用 temperature=0，保证同一课件多次改写结果稳定。"""
    original = "课件内容。" * 50
    llm = FakeLLMAdapter(responses=[original])
    LLMContentSanitizer(llm=llm).sanitize(text=original)
    assert llm.calls[0].temperature == 0.0
    assert llm.calls[0].system


def test_sanitize_falls_back_on_llm_error() -> None:
    """LLM 不可用：回退原文，不抛异常。"""
    original = "课件内容。" * 50
    result = LLMContentSanitizer(llm=_RaisingLLM(LLMUnavailableError())).sanitize(text=original)
    assert result == original


def test_sanitize_falls_back_when_result_too_short() -> None:
    """改写结果被「总结」到不足一半：判为异常输出，回退原文。"""
    original = "这是一段很长的课件内容。" * 50
    llm = FakeLLMAdapter(responses=["太短了"])
    result = LLMContentSanitizer(llm=llm).sanitize(text=original)
    assert result == original


def test_sanitize_falls_back_on_empty_result() -> None:
    original = "课件内容。" * 50
    llm = FakeLLMAdapter(responses=["   "])
    result = LLMContentSanitizer(llm=llm).sanitize(text=original)
    assert result == original


@pytest.mark.parametrize("text", ["", "   ", "\n\n"])
def test_sanitize_skips_blank_text(text: str) -> None:
    """空白内容不触发 LLM 调用。"""
    llm = FakeLLMAdapter()
    assert LLMContentSanitizer(llm=llm).sanitize(text=text) == text
    assert llm.call_count == 0


def test_sanitizer_prompt_mentions_no_expansion() -> None:
    """Prompt 必须写明「不扩写、不删减」，防止引入课件外知识。"""
    from contexts.exam_paper_generation.domain.sanitize import SANITIZE_SYSTEM_PROMPT

    assert "不得新增" in SANITIZE_SYSTEM_PROMPT
    assert "不得删" in SANITIZE_SYSTEM_PROMPT
