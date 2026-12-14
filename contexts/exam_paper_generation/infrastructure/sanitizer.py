"""课件改写适配器：出题前先纠正 OCR / 转写问题。

设计要点：

- **失败不阻断**：LLM 不可用、超时、返回异常时一律回退原文并记日志，
  出题流程继续（宁可带点错字，也不能因为改写失败导致整个练习出不来）。
- **防「改没了」**：改写后内容长度不足原文一半，视为异常输出，回退原文。
- **防「改跑偏」**：要求只纠错不扩写（见 `domain/sanitize.py`）。
- 这里不是端口：改写是出题的**可选前置步骤**，不进入冻结的
  `QuestionGenerationPort` 契约，靠 `PracticeGraph` 的可选依赖注入。
"""

from __future__ import annotations

from contexts.exam_paper_generation.domain.sanitize import (
    SANITIZE_SYSTEM_PROMPT,
    build_sanitize_prompt,
)
from shared.infrastructure.llm.port import LLMPort
from shared.infrastructure.observability import get_logger

logger = get_logger(__name__)

#: 改写结果短于原文这个比例，视为异常（模型把内容总结掉了）
_MIN_KEEP_RATIO = 0.5


class LLMContentSanitizer:
    """把课件文本纠错规整后再交给出题流程。"""

    def __init__(self, *, llm: LLMPort) -> None:
        self._llm = llm

    def sanitize(self, *, text: str) -> str:
        """返回改写后的文本；任何异常都回退原文。"""
        original = text or ""
        if not original.strip():
            return original

        try:
            cleaned = self._llm.complete(
                build_sanitize_prompt(text=original),
                system=SANITIZE_SYSTEM_PROMPT,
                temperature=0.0,
            )
        except Exception as exc:  # 改写是增强项，不能让出题失败
            logger.warning("课件改写失败，使用原文：%s", exc)
            return original

        cleaned = (cleaned or "").strip()
        if not cleaned:
            logger.warning("课件改写返回空内容，使用原文")
            return original
        if len(cleaned) < len(original) * _MIN_KEEP_RATIO:
            logger.warning(
                "课件改写后过短（%d → %d 字），疑似被总结，使用原文",
                len(original),
                len(cleaned),
            )
            return original
        if cleaned != original:
            logger.info("课件已改写：%d → %d 字", len(original), len(cleaned))
        return cleaned
