"""讲解适配器（infrastructure 层）。

检索负责找依据（确定性），LLM 只把依据"讲成人话"——总结改写，不照抄原文。
按 P-08 二次修订，Provider 可切换：测试/CI 注入 FakeLLMAdapter，
联调/演示通过 TA_LLM_PROVIDER=real 接真实 OpenAI 兼容模型（qwen-plus）。
异常重试一次后降级为"依据要点"，绝不退回逐字拼接原始切片。
"""
from __future__ import annotations

import logging
import re
import unicodedata

from contexts.teaching_assistant.domain.ports import ExplanationPort
from shared.infrastructure.llm.port import LLMPort

logger = logging.getLogger(__name__)

_SYSTEM = (
    "你是课程智能助教。学员问的是课件里的内容。\n"
    "严格要求：\n"
    "1. 只能依据下面提供的【课件片段】作答，不得编造片段里没有的事实；\n"
    "2. 必须用自己的话总结、提炼、改写，把分散在多个片段里的要点串成通顺的回答；"
    "严禁整段照抄片段原文，严禁输出编号、来源标注、位置、标题行；\n"
    "3. 片段里若含 PDF 转换遗留的特殊符号、项目符、框线字符，一律忽略，不要写进回答；\n"
    "4. 用中文、纯文本作答：不要输出 Markdown 标题符号（#）、列表符号（-、*、数字编号）"
    "或来源标注，用自然段和短句把要点讲清楚；片段不足以回答时明确说明依据不足。"
)

# 喂给 LLM 前的片段清洗：私有区项目符/框线/异常控制字符，避免脏数据进入提示词与回答
_PUA_BULLETS = {"\uf0b7": "•", "\uf0d8": "•", "\uf0a7": "•"}
_BOX_CHARS = set("─│┌┐└┘├┤┬┴┼═║╔╗╚╝╠╣╦╩╬")


def _sanitize_context(context: str) -> str:
    out: list[str] = []
    for ch in context:
        ch = _PUA_BULLETS.get(ch, ch)
        cat = unicodedata.category(ch)
        if ch in _BOX_CHARS or cat in ("Co", "Cc") and ch not in "\n\t":
            continue
        out.append(ch)
    text = "".join(out)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _fallback(context: str) -> str:
    """降级：不照抄原文，只提炼每个片段的首句作为依据要点。"""
    lines: list[str] = []
    for raw in context.split("\n"):
        line = raw.strip()
        if not line or line.startswith(("[", "【")):
            continue
        if line.endswith(("。", "！", "？", "；")):
            lines.append(line)
        if len(lines) >= 5:
            break
    if not lines:
        # 片段没有句末标点时，取首段前 200 字作为依据，避免降级为空
        head = re.split(r"[\n。！？；]", context.strip())[0].strip()[:200]
        lines = [head] if head else []
    if not lines:
        return "智能讲解暂时不可用，请稍后重试。"
    return "智能讲解暂时不可用，以下为课件里的相关内容：\n\n" + "\n".join(
        f"{i}. {line}" for i, line in enumerate(lines, 1)
    )


class LLMExplanation(ExplanationPort):
    def __init__(self, llm: LLMPort):
        self.llm = llm

    def _call(self, prompt: str) -> str:
        """优先纯文本 complete（真实网关 JSON 模式不稳）；
        替身/旧适配器只有 complete_json 时回退，保持端口契约兼容。"""
        schema = {
            "type": "object",
            "properties": {"answer": {"type": "string"}},
            "required": ["answer"],
        }
        complete = getattr(self.llm, "complete", None)
        if callable(complete):
            try:
                text = complete(prompt, system=_SYSTEM, temperature=0.3)
                if isinstance(text, str) and text.strip():
                    return text.strip()
            except Exception as e:  # noqa: BLE001
                logger.warning("LLM complete 失败，尝试 complete_json: %s", e)
        result = self.llm.complete_json(prompt, system=_SYSTEM, schema=schema)
        answer = result.get("answer") if isinstance(result, dict) else None
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("LLM 返回缺少有效 answer 字段")
        return answer.strip()

    def explain(self, question: str, context: str) -> str:
        clean_context = _sanitize_context(context)
        prompt = (
            "请依据以下课件片段回答问题。这是课件原文，只作为事实依据，"
            "不要复制其中的来源编号、标题或整段文字。\n\n"
            f"【课件片段】\n{clean_context}\n\n"
            f"【学员问题】\n{question}\n\n"
            "请总结改写后给出回答。"
        )
        answer = None
        for attempt in range(2):  # 首次失败重试一次
            try:
                answer = self._call(prompt)
                break
            except Exception as e:  # noqa: BLE001 - 任何 LLM 异常都走重试/降级
                logger.warning("LLM 讲解第 %s 次调用失败: %s", attempt + 1, e)
        if answer is None:
            return _fallback(clean_context)
        # 兜底：万一模型仍把"来源《...》位置："带出来，做一次清洗
        answer = _sanitize_context(answer)
        answer = re.sub(r"^(?:来源|位置|【课件片段】)[：:].*\n?", "", answer, flags=re.M)
        return answer.strip()
