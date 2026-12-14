"""代码块可考性判定测试。

回归背景：课件里常出现为凑 15 行而堆砌的 `step_0 = value * 0 …` 示例，
LLM 照抄后挖空挖到第一行，出现「乘以 17」却答 `value * 0` 的怪题。
这种代码块应直接跳过，不出代码填空题（FR-015 允许「不满足条件时静默跳过」）。
"""

from __future__ import annotations

import pytest

from contexts.exam_paper_generation.domain.code_quality import (
    has_teachable_code_block,
    is_teachable_code,
)

#: 真实有教学意义的代码（>=15 非空行）
_GOOD_CODE = """\
def normalize_scores(raw_scores):
    if not raw_scores:
        return []
    highest = max(raw_scores)
    lowest = min(raw_scores)
    span = highest - lowest
    if span == 0:
        return [0.0 for _ in raw_scores]
    normalized = []
    for score in raw_scores:
        ratio = (score - lowest) / span
        piece = round(ratio, 4)
        normalized.append(piece)
    average = sum(normalized) / len(normalized)
    spread = max(normalized) - min(normalized)
    return normalized
"""

#: 凑行数堆砌：step_0 .. step_17
_PADDED_CODE = "def demo(value):\n" + "\n".join(
    f"    step_{index} = value * {index}" for index in range(18)
) + "\n    return step_17\n"

#: 行数够但全是纯字面量，挖空无考察价值
_LITERAL_ONLY_CODE = "def demo():\n" + "\n".join(
    f"    v{index} = {index}" for index in range(20)
) + "\n    return v19\n"


def test_teachable_good_code() -> None:
    assert is_teachable_code(_GOOD_CODE) is True


def test_padded_step_code_is_rejected() -> None:
    """凑行数堆砌的示例代码不可考。"""
    assert is_teachable_code(_PADDED_CODE) is False


def test_literal_only_code_is_rejected() -> None:
    """只有字面量赋值时，挖空挖不出有意义的东西。"""
    assert is_teachable_code(_LITERAL_ONLY_CODE) is False


def test_short_code_is_rejected() -> None:
    """不足 15 行不出代码题（与 FR-015 的 >=15 行口径一致）。"""
    assert is_teachable_code("def f(value):\n    result = value * 17\n    return result\n") is False


@pytest.mark.parametrize(
    ("doc", "expected"),
    [
        (f"讲解文字\n\n```python\n{_GOOD_CODE}```\n", True),
        (f"讲解文字\n\n```python\n{_PADDED_CODE}```\n", False),
        ("没有任何代码块", False),
    ],
)
def test_has_teachable_code_block(doc: str, expected: bool) -> None:
    assert has_teachable_code_block(doc) is expected


def test_padded_block_does_not_unlock_code_question() -> None:
    """课件里只有凑行代码时，整体判定为「无可用代码块」。"""
    doc = f"以下是一段示例：\n\n```python\n{_PADDED_CODE}```\n"
    assert has_teachable_code_block(doc) is False


#: 真实平台课件里的 Java 代码：有教学价值，但挖空引擎只支持 `name = expr`
_JAVA_CODE = """\
class Scores {
    static double average(int[] scores) {
        long sum = 0;
        int count = 0;
        for (int s : scores) {
            if (s < 0 || s > 100) continue;
            sum += s;
            count++;
        }
        if (count == 0) throw new IllegalArgumentException();
        return (double) sum / count;
    }
    public static void main(String[] args) {
        int[] scores = {80, -1, 91};
        System.out.println(average(scores));
    }
}
"""


def test_java_code_block_is_skipped() -> None:
    """方案 1：语言挖不了就 pass，不出代码题（避免手写一个怪空）。"""
    assert is_teachable_code(_JAVA_CODE) is False
    assert has_teachable_code_block(f"```java\n{_JAVA_CODE}```") is False
