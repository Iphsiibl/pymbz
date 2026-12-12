"""批改生产者 domain 纯函数测试（SP-03 确定性判分）。

需求依据 FR-019 `:448`：不定项选择 / 代码填空走**确定性判分**，不调 LLM；
论述 / 场景题才调批改 Agent。

判分口径（与 `接口对接文档.md` §7.4 一致）：

- 不定项：选中下标**集合**与参考答案下标集合完全相等才算对，不设部分分
- 代码填空：按挖空顺序逐空比对，**去首尾空白后严格相等**（不做大小写宽容）
"""

from __future__ import annotations

from typing import Any

import pytest

from contexts.exam_grading.domain.grading import grade_code, grade_indefinite
from contexts.exam_grading.domain.rubric import grade_by_rubric
from contexts.exam_grading.infrastructure.grader import LLMAnswerGrader
from contexts.self_practice.domain.ports import GradingPort, Question
from shared.common.enums import QuestionType
from shared.common.exception import (
    LLMInvalidJsonError,
    LLMUnavailableError,
    ValidationError,
)
from shared.infrastructure.llm.fake_adapter import FakeLLMAdapter

# ------------------------------------------------------------------ 不定项


@pytest.mark.parametrize("answer", [[0, 1, 3], [3, 1, 0], [0, 1, 3, 0]])
def test_indefinite_correct_when_index_sets_equal(answer: list[int]) -> None:
    """顺序无关、重复不影响（集合语义）。"""
    assert grade_indefinite(reference_answer={"answer": [0, 1, 3]}, answer=answer) is True


@pytest.mark.parametrize("answer", [[0, 1], [0, 1, 2], [0, 1, 2, 3], []])
def test_indefinite_wrong_when_sets_differ(answer: list[int]) -> None:
    """少选 / 多选 / 选错都算错，不设部分分。"""
    assert grade_indefinite(reference_answer={"answer": [0, 1, 3]}, answer=answer) is False


@pytest.mark.parametrize(
    "answer",
    [None, "0,1,3", {"0": 1}, 3, [[0], [1]], [0, "1"], [True, False], [0.0, 1.0]],
)
def test_indefinite_malformed_answer_counts_as_wrong(answer: Any) -> None:
    """学生作答格式非法时判错，**不能抛异常**——否则整次提交 500。"""
    assert grade_indefinite(reference_answer={"answer": [0, 1, 3]}, answer=answer) is False


@pytest.mark.parametrize(
    "reference",
    [{}, {"answer": None}, {"answer": "0,1"}, {"answer": [0, "1"]}],
)
def test_indefinite_malformed_reference_raises(reference: dict[str, Any]) -> None:
    """参考答案非法是**我们自己的数据 bug**，必须暴露出来而不是悄悄判错。"""
    with pytest.raises(ValidationError):
        grade_indefinite(reference_answer=reference, answer=[0, 1, 3])


# ------------------------------------------------------------------ 代码填空


def test_code_correct_when_all_blanks_match() -> None:
    reference = {"answer": ["len(arr)", "-1"]}
    assert grade_code(reference_answer=reference, answer=["len(arr)", "-1"]) is True


def test_code_ignores_surrounding_whitespace() -> None:
    """逐空去首尾空白后比较。"""
    reference = {"answer": ["len(arr)", "-1"]}
    assert grade_code(reference_answer=reference, answer=["  len(arr) ", "\t-1\n"]) is True


@pytest.mark.parametrize(
    "answer",
    [
        ["len(arr)"],  # 少答一空
        ["len(arr)", "-1", "0"],  # 多答一空
        ["Len(arr)", "-1"],  # 大小写不同：不做宽容
        ["len(arr) ", -1],  # 非字符串
        [None, "-1"],
        "len(arr)",
        None,
    ],
)
def test_code_wrong_when_any_blank_differs(answer: Any) -> None:
    """任一空不符即判错，不设部分分。"""
    assert grade_code(reference_answer={"answer": ["len(arr)", "-1"]}, answer=answer) is False


@pytest.mark.parametrize(
    "reference",
    [{}, {"answer": None}, {"answer": "len(arr)"}, {"answer": [1, 2]}],
)
def test_code_malformed_reference_raises(reference: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        grade_code(reference_answer=reference, answer=["len(arr)", "-1"])


# ------------------------------------------------------------------ SP-11 批改适配器


def _indefinite_question() -> Question:
    return Question(
        question_id="q_indef",
        video_id="vid_01",
        question_type=QuestionType.INDEFINITE,
        content={"stem": "哪些属于监督学习？", "options": []},
        reference_answer={"answer": [0, 2]},
    )


def _code_question() -> Question:
    return Question(
        question_id="q_code",
        video_id="vid_01",
        question_type=QuestionType.CODE,
        content={"stem": "补全代码", "code": "n = ___(1)___", "blanks": 1},
        reference_answer={"answer": ["len(arr)"]},
    )


def _essay_question() -> Question:
    return Question(
        question_id="q_essay",
        video_id="vid_01",
        question_type=QuestionType.ESSAY,
        content={"stem": "简述过拟合的成因"},
        reference_answer={"points": ["模型容量过大", "训练数据不足", "缺少正则化"]},
    )


def _scenario_question() -> Question:
    return Question(
        question_id="q_scenario",
        video_id="vid_01",
        question_type=QuestionType.SCENARIO,
        content={"scenario": "训练集准确率 99%、测试集 62%", "stem": "判断并处理"},
        reference_answer={"points": ["先判断过拟合", "再考虑正则化"]},
    )


class _RaisingLLM:
    """模拟 LLM 异常，验证转人工路径。"""

    def __init__(self, error: Exception) -> None:
        self._error: Exception = error
        self.calls: list[str] = []

    def complete(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        raise self._error

    def complete_json(
        self,
        prompt: str,
        *,
        schema: dict[str, Any] | None = None,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        self.calls.append(prompt)
        raise self._error


def test_indefinite_grade_does_not_call_llm() -> None:
    """Day 2 欠下的断言：确定性判分必须零 LLM 调用。"""
    llm = FakeLLMAdapter()
    result = LLMAnswerGrader(llm=llm).grade(question=_indefinite_question(), answer=[0, 2])
    assert result.question_id == "q_indef"
    assert result.is_correct is True
    assert result.score == 1.0
    assert result.feedback
    assert llm.call_count == 0


def test_indefinite_wrong_answer_is_scored_zero() -> None:
    llm = FakeLLMAdapter()
    result = LLMAnswerGrader(llm=llm).grade(question=_indefinite_question(), answer=[0])
    assert result.is_correct is False
    assert result.score == 0.0
    assert llm.call_count == 0


def test_code_grade_does_not_call_llm() -> None:
    llm = FakeLLMAdapter()
    result = LLMAnswerGrader(llm=llm).grade(
        question=_code_question(), answer=["  len(arr) "]
    )
    assert result.is_correct is True
    assert result.score == 1.0
    assert llm.call_count == 0


def test_essay_grade_uses_llm() -> None:
    llm = FakeLLMAdapter(default_json={"is_correct": True, "feedback": "要点齐全"})
    result = LLMAnswerGrader(llm=llm).grade(
        question=_essay_question(), answer="因为模型太复杂且数据少"
    )
    assert result.question_id == "q_essay"
    assert result.is_correct is True
    assert result.score == 1.0
    assert result.feedback == "要点齐全"
    assert llm.call_count == 1


def test_grading_prompt_contains_question_rubric_and_answer() -> None:
    llm = FakeLLMAdapter(default_json={"is_correct": True, "feedback": "要点齐全"})
    LLMAnswerGrader(llm=llm).grade(question=_essay_question(), answer="我的回答很特别")
    prompt = llm.calls[0].prompt
    assert "简述过拟合的成因" in prompt
    assert "模型容量过大" in prompt  # 参考要点
    assert "我的回答很特别" in prompt  # 学生作答


def test_grading_schema_is_passed_to_llm() -> None:
    llm = FakeLLMAdapter(default_json={"is_correct": True, "feedback": "可以"})
    LLMAnswerGrader(llm=llm).grade(question=_essay_question(), answer="回答")
    schema = llm.calls[0].schema
    assert schema is not None
    assert "is_correct" in schema["required"]


def test_scenario_grade_uses_llm() -> None:
    llm = FakeLLMAdapter(default_json={"is_correct": False, "feedback": "未提正则化"})
    result = LLMAnswerGrader(llm=llm).grade(
        question=_scenario_question(), answer="这是欠拟合"
    )
    assert result.is_correct is False
    assert result.score == 0.0
    assert result.feedback == "未提正则化"
    assert "训练集准确率 99%" in llm.calls[0].prompt


def test_empty_answer_is_wrong_without_llm() -> None:
    llm = FakeLLMAdapter(default_json={"is_correct": True, "feedback": "不应被调用"})
    result = LLMAnswerGrader(llm=llm).grade(question=_essay_question(), answer="   ")
    assert result.is_correct is False
    assert result.score == 0.0
    assert llm.call_count == 0


@pytest.mark.parametrize("error", [LLMUnavailableError(), LLMInvalidJsonError()])
def test_llm_failure_falls_back_to_rubric(error: Exception) -> None:
    """LLM 不可用或输出非 JSON：不再抛异常，改为 rubric 确定性兜底。"""
    result = LLMAnswerGrader(llm=_RaisingLLM(error)).grade(
        question=_essay_question(), answer="模型容量过大，训练数据不足，缺少正则化"
    )
    assert result.is_correct is True
    assert result.score == 1.0
    assert "自动判定" in result.feedback


@pytest.mark.parametrize(
    "payload",
    [
        {"is_correct": "yes", "feedback": "可以"},
        {"is_correct": True, "feedback": "   "},
        {"is_correct": True},
        {"feedback": "可以"},
        "不是对象",
    ],
)
def test_malformed_grading_result_falls_back_to_rubric(payload: Any) -> None:
    """LLM 返回结构异常：同样走 rubric 兜底，不抛异常。"""
    llm = FakeLLMAdapter(default_json=payload)
    result = LLMAnswerGrader(llm=llm).grade(
        question=_essay_question(), answer="模型容量过大"
    )
    assert result.is_correct is False  # 只命中 1/3，低于阈值
    assert "自动判定" in result.feedback


def test_llm_temperature_is_zero() -> None:
    """批改固定 temperature=0，降低同一答案两次判分的抖动。"""
    llm = FakeLLMAdapter(default_json={"is_correct": True, "feedback": "可以"})
    LLMAnswerGrader(llm=llm).grade(question=_essay_question(), answer="回答")
    assert llm.calls[0].temperature == 0.0


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("模型容量过大；训练数据不足；缺少正则化", True),  # 3/3
        ("容量过大，数据不足", True),  # 2/3，达到 0.6
        ("模型容量过大", False),  # 1/3，低于 0.6
    ],
)
def test_rubric_matches_by_point_coverage(answer: str, expected: bool) -> None:
    correct, feedback = grade_by_rubric(
        reference_answer={"points": ["模型容量过大", "训练数据不足", "缺少正则化"]},
        answer=answer,
    )
    assert correct is expected
    assert feedback.startswith("要点命中")


def test_rubric_keyword_pile_is_correct() -> None:
    """口径：堆砌要点也算覆盖，表达与逻辑不扣分。"""
    correct, _ = grade_by_rubric(
        reference_answer={"points": ["正则化", "早停", "数据增强"]},
        answer="正则化 早停 数据增强",
    )
    assert correct is True


def test_rubric_without_points_is_wrong() -> None:
    correct, feedback = grade_by_rubric(reference_answer={}, answer="任意作答")
    assert correct is False
    assert "无参考要点" in feedback


def test_grader_satisfies_port() -> None:
    assert isinstance(LLMAnswerGrader(llm=FakeLLMAdapter()), GradingPort)
