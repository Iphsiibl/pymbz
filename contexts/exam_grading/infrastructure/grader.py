"""批改适配器：实现 `GradingPort`（infrastructure）。

需求依据：

- FR-019 `:448`：不定项 / 代码填空走确定性判分，**不得调 LLM**；论述 / 场景题走批改 Agent。
- 需求书 `:510` / `:682`：判分用确定性代码兜底，LLM 只做评分与解释。
- 口径：论述 / 场景题**按知识点覆盖判分**，表达与逻辑不扣分。

降级策略（2026-12-12 调整）：

- LLM 不可用 / 输出非 JSON / 结构异常时，**不再转人工**；
- 改用 `grade_by_rubric` 做确定性兜底，保证每道题都有 1/0 结果；
- LLM 调用固定 `temperature=0`，降低同一答案两次判分的抖动。

**依赖约束**：生产者 infrastructure 只允许依赖 `shared` 与
`contexts.self_practice.domain.ports`（`.importlinter` 强制）。
"""

from __future__ import annotations

from typing import Any

from contexts.exam_grading.domain.grading import grade_code, grade_indefinite
from contexts.exam_grading.domain.prompts import (
    GRADING_SCHEMA,
    GRADING_SYSTEM_PROMPT,
    build_grading_prompt,
)
from contexts.exam_grading.domain.rubric import grade_by_rubric
from contexts.self_practice.domain.ports import GradeResult, Question
from shared.common.enums import QuestionType
from shared.common.exception import (
    LLMInvalidJsonError,
    LLMUnavailableError,
    ValidationError,
)
from shared.infrastructure.llm.port import LLMPort
from shared.infrastructure.observability import get_logger

logger = get_logger(__name__)


class LLMAnswerGrader:
    """确定性题型本地判分；主观题走 LLM，失败按 rubric 确定性兜底。"""

    def __init__(self, *, llm: LLMPort) -> None:
        self._llm = llm

    def grade(self, *, question: Question, answer: Any) -> GradeResult:
        """判一道题；主观题始终返回结果，不向上抛 LLM 异常。"""
        question_type = question.question_type
        if question_type is QuestionType.INDEFINITE:
            correct = grade_indefinite(reference_answer=question.reference_answer, answer=answer)
            return self._result(question, correct, "正确" if correct else "回答错误")
        if question_type is QuestionType.CODE:
            correct = grade_code(reference_answer=question.reference_answer, answer=answer)
            return self._result(question, correct, "正确" if correct else "回答错误")
        if question_type not in (QuestionType.ESSAY, QuestionType.SCENARIO):
            raise ValidationError(f"不支持的题型：{question_type}")
        if not isinstance(answer, str) or not answer.strip():
            # 空作答直接判错，不浪费一次 LLM 调用。
            return self._result(question, False, "未作答")

        try:
            data = self._complete(build_grading_prompt(question=question, answer=answer))
            correct, feedback = self._parse(data)
        except (LLMUnavailableError, LLMInvalidJsonError) as exc:
            logger.warning(
                "主观题 LLM 批改失败，改用 rubric 兜底 question=%s err=%s",
                question.question_id,
                exc,
            )
            return self._rubric_result(question, answer)
        return self._result(question, correct, feedback)

    def _complete(self, prompt: str) -> dict[str, Any]:
        """`temperature=0` 降低抖动；服务异常再重试一次（非 JSON 由端口内部重试）。"""
        try:
            return self._llm.complete_json(
                prompt,
                schema=GRADING_SCHEMA,
                system=GRADING_SYSTEM_PROMPT,
                temperature=0.0,
            )
        except LLMUnavailableError:
            return self._llm.complete_json(
                prompt,
                schema=GRADING_SCHEMA,
                system=GRADING_SYSTEM_PROMPT,
                temperature=0.0,
            )

    def _rubric_result(self, question: Question, answer: str) -> GradeResult:
        correct, detail = grade_by_rubric(
            reference_answer=question.reference_answer,
            answer=answer,
        )
        return self._result(question, correct, f"{detail}（自动判定，批改服务暂不可用）")

    @staticmethod
    def _result(question: Question, correct: bool, feedback: str) -> GradeResult:
        """口径 A：每题 1 分，答对得 1、答错得 0。"""
        return GradeResult(
            question_id=question.question_id,
            is_correct=correct,
            score=1.0 if correct else 0.0,
            feedback=feedback,
        )

    @staticmethod
    def _parse(data: Any) -> tuple[bool, str]:
        """`shared` 的 schema 校验只到顶层粗类型，这里补字段取值校验。"""
        if not isinstance(data, dict):
            raise LLMUnavailableError("批改结果格式异常")
        correct = data.get("is_correct")
        feedback = data.get("feedback")
        if (
            not isinstance(correct, bool)
            or not isinstance(feedback, str)
            or not feedback.strip()
        ):
            raise LLMUnavailableError("批改结果格式异常")
        return correct, feedback.strip()
