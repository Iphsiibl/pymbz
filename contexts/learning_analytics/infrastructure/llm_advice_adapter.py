"""薄弱点归因建议基础 LLM 适配器（实现 AdviceGeneratorPort）。

保留轻量单轮适配器，复杂带工具与缓存的诊断由 diagnosis_agent.WeakPointDiagnosisAgent 承担。
"""

from __future__ import annotations

from typing import Any

from contexts.learning_analytics.domain.models import (
    ChapterDiagnosisEvidence,
    WeakPointCandidate,
)
from contexts.learning_analytics.domain.rules import format_accuracy_percent
from shared.infrastructure.llm.port import LLMPort

_SYSTEM_PROMPT = (
    "你是编程课程的学情分析助手。请基于给定的章节名称和客观正确率数据，"
    "用一句简洁、可执行的中文给出薄弱点归因与学习改进建议，不要编造未提供的数据。"
    '严格输出 JSON：{"advice": "一句话建议"}。'
)

_ADVICE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "advice": {"type": "string"},
    },
    "required": ["advice"],
}


class LLMAdviceAdapter:
    """基于 LLMPort 的薄弱点单轮归因适配器。"""

    def __init__(self, llm: LLMPort) -> None:
        self._llm = llm

    def generate_weak_point_advice(
        self,
        candidate: WeakPointCandidate,
        *,
        evidence: ChapterDiagnosisEvidence | None = None,
    ) -> str:
        percent = format_accuracy_percent(candidate.accuracy)
        prompt = (
            f"章节：{candidate.chapter_title}\n"
            f"已判分作答：{candidate.correct_count}/{candidate.total_count}（正确率 {percent}）\n"
            "请给出一句话薄弱点归因与改进建议。"
        )
        payload = self._llm.complete_json(
            prompt,
            schema=_ADVICE_SCHEMA,
            system=_SYSTEM_PROMPT,
        )
        advice = payload.get("advice") if isinstance(payload, dict) else None
        if isinstance(advice, str):
            return advice.strip()
        return ""


__all__ = ["LLMAdviceAdapter"]
