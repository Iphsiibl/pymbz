"""讲解适配器（infrastructure 层）。

按决策 P-08：生成侧用 FakeLLMAdapter，不接真实 LLM。
把检索到的课件依据拼成 prompt，要求 LLM 只基于依据作答、不得编造。
异常重试一次后降级；非 JSON 由 FakeLLM 内部重试，仍失败则如实告知。
"""
from __future__ import annotations

import logging

from contexts.teaching_assistant.domain.ports import ExplanationPort
from shared.infrastructure.llm.port import LLMPort

logger = logging.getLogger(__name__)

_SYSTEM = (
    "你是课程智能助教。只能依据用户提供的课件片段回答问题，不得编造课件里没有的内容。"
    "若片段不足以回答，明确说明依据不足。回答用中文，简洁清晰。"
)


class LLMExplanation(ExplanationPort):
    def __init__(self, llm: LLMPort):
        self.llm = llm

    def explain(self, question: str, context: str) -> str:
        prompt = (
            "请依据以下课件片段回答问题。\n\n"
            f"【课件片段】\n{context}\n\n"
            f"【学员问题】\n{question}\n\n"
            "请给出回答。"
        )
        try:
            result = self.llm.complete_json(
                prompt,
                system=_SYSTEM,
                schema={"type": "object", "properties": {"answer": {"type": "string"}}}
            )
        except Exception as e:  # LLM 异常：重试一次，再失败降级
            logger.warning("LLM 讲解首次调用失败，重试一次: %s", e)
            try:
                result = self.llm.complete_json(prompt, system=_SYSTEM)
            except Exception as e2:
                logger.error("LLM 讲解重试仍失败，降级直接返回依据片段: %s", e2)
                return "智能讲解暂时不可用，以下是课件里的相关内容：\n\n" + context

        answer = result.get("answer") if isinstance(result, dict) else None
        if not isinstance(answer, str) or not answer.strip():
            # 结构不符合预期（含非 JSON 已由适配器处理）：如实告知
            logger.warning("LLM 返回缺少 answer 字段，按非 JSON 口径如实告知")
            return "智能讲解输出异常，已依据课件整理如下：\n\n" + context
        return answer.strip()
