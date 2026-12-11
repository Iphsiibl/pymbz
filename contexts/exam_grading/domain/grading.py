"""确定性判分（domain 纯函数，**不调 LLM**）。

需求依据 FR-019 `:448`：不定项选择 / 代码填空走确定性判分；论述 / 场景题才调批改 Agent。

本模块只负责确定性题型，论述 / 场景由 infrastructure 的批改适配器走 LLM。
因此本模块**不 import 任何 LLM 相关模块**，天然满足「确定性判分不调 LLM」。

判分口径（与 `接口对接文档.md` §7.4 一致）：

- 不定项：选中下标**集合**与参考答案下标集合完全相等才算对，不设部分分
- 代码填空：按挖空顺序逐空比对，**去首尾空白后严格相等**（不做大小写宽容）

**依赖约束**：只允许 import `shared.common` 与 `contexts.self_practice.domain.ports`，
不得 import 任何 infrastructure（`.importlinter` 的 `producer-layers` 契约强制）。
"""

from __future__ import annotations

from typing import Any

from shared.common.exception import ValidationError


def _as_index_set(value: Any) -> set[int] | None:
    """把「下标数组」转成集合；格式非法返回 `None`。

    刻意排除 `bool`：`isinstance(True, int)` 在 Python 里是 True，
    不排除的话 `[True]` 会被悄悄当成下标 1。
    """
    if not isinstance(value, list):
        return None
    if not all(isinstance(item, int) and not isinstance(item, bool) for item in value):
        return None
    return set(value)


def grade_indefinite(*, reference_answer: dict[str, Any], answer: Any) -> bool:
    """不定项选择判分。

    Args:
        reference_answer: 参考答案，形如 `{"answer": [0, 1, 3]}`（正确选项下标）。
        answer: 学生作答，`list[int]` 选中选项下标（从 0 开始）。

    Returns:
        选中下标集合与答案集合完全相等返回 `True`，否则 `False`。

    Raises:
        ValidationError: 参考答案格式非法。这是**我们自己的数据 bug**，必须暴露，
            而不是悄悄判错——否则学生会因为系统问题丢分。
    """
    expected = _as_index_set(reference_answer.get("answer"))
    if expected is None:
        raise ValidationError("不定项参考答案格式非法，应为 int 数组")
    # 学生作答格式非法时判错、不抛异常——否则整次提交会 500
    actual = _as_index_set(answer)
    if actual is None:
        return False
    return expected == actual


def grade_code(*, reference_answer: dict[str, Any], answer: Any) -> bool:
    """代码填空判分。

    Args:
        reference_answer: 参考答案，形如 `{"answer": ["len(arr)", "-1"]}`（按挖空顺序）。
        answer: 学生作答，`list[str]` 按挖空顺序。

    Returns:
        空数一致且逐空去首尾空白后严格相等返回 `True`，否则 `False`。

    Raises:
        ValidationError: 参考答案格式非法。
    """
    expected = reference_answer.get("answer")
    if not isinstance(expected, list) or not all(isinstance(item, str) for item in expected):
        raise ValidationError("代码填空参考答案格式非法，应为字符串数组")
    if not isinstance(answer, list) or len(answer) != len(expected):
        return False
    return all(
        isinstance(actual, str) and want.strip() == actual.strip()
        for want, actual in zip(expected, answer, strict=True)
    )
