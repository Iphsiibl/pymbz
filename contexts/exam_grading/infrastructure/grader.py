"""批改适配器：实现 `GradingPort`（infrastructure）。

需求依据：

- FR-019 `:448`：不定项 / 代码填空走确定性判分，**不得调 LLM**；论述 / 场景题走批改 Agent。
- 端口契约 §3 关键约定 2：批改异常（LLM 不可用等）抛 `LLMUnavailableError`，
  由调用方标记该题转人工、**不阻塞其它题**（需求书 `:785`、ACC-013 `:1140`）。
- 计分口径 A（每题 1 分）：`score` 由本适配器根据 `is_correct` 确定性计算，
  LLM 只负责判断与解释，不信任模型返回的分值。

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
from contexts.self_practice.domain.ports import GradeResult, Question
from shared.common.enums import QuestionType
from shared.common.exception import (
    LLMInvalidJsonError,
    LLMUnavailableError,
    ValidationError,
)
from shared.infrastructure.llm.port import LLMPort


class LLMAnswerGrader:
    """确定性题型本地判分；主观题走 LLM，异常向上抛由调用方转人工。"""

    def __init__(self, *, llm: LLMPort) -> None:
        self._llm = llm

    def grade(self, *, question: Question, answer: Any) -> GradeResult:
        """判一道题；主观题批改异常抛 `LLMUnavailableError`。"""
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
            data = self._llm.complete_json(
                build_grading_prompt(question=question, answer=answer),
                schema=GRADING_SCHEMA,
                system=GRADING_SYSTEM_PROMPT,
            )
        except (LLMUnavailableError, LLMInvalidJsonError) as exc:
            raise LLMUnavailableError(f"主观题批改服务异常，已转人工：{exc}") from exc

        correct, feedback = self._parse(data)
        return self._result(question, correct, feedback)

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
            raise LLMUnavailableError("批改结果格式异常，已转人工")
        correct = data.get("is_correct")
        feedback = data.get("feedback")
        if (
            not isinstance(correct, bool)
            or not isinstance(feedback, str)
            or not feedback.strip()
        ):
            raise LLMUnavailableError("批改结果格式异常，已转人工")
        return correct, feedback.strip()
