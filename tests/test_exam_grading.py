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
from shared.common.exception import ValidationError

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
