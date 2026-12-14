"""代码挖空（domain 纯函数）。

需求依据：端口契约 §2——代码填空题的 `content` 为
`{"stem": str, "code": str, "blanks": int}`，`code` 里用 `___(N)___` 挖空，
`reference_answer` 为 `{"answer": [str, ...]}` 按挖空顺序。

本模块提供两个能力：

- `count_blanks`：统计代码里已有多少个挖空占位符（校验 LLM 产出的 `blanks` 是否自洽）
- `blank_code`：从完整代码里按编号挖出指定数量的空（LLM 没挖时由我们自己挖）

**只挖赋值语句右侧的表达式**，保留缩进与变量名，答案就是被挖掉的表达式。
挖不出指定数量时抛 `ValidationError`，由调用方按「丢弃该题并记日志」处理。

**依赖约束**：只允许 import `shared.common` 与 `contexts.self_practice.domain.ports`，
不得 import 任何 infrastructure（`.importlinter` 的 `producer-layers` 契约强制）。
"""

from __future__ import annotations

import re

from shared.common.exception import ValidationError

#: 挖空占位符，形如 ___(1)___、___(2)___
_BLANK_RE = re.compile(r"___\(\d+\)___")

#: 赋值语句：左侧是标识符 / 下标，右侧是要挖掉的表达式。
#: `(?!=)` 排除 `==`——比较不是赋值，挖掉会让题目失去意义。
_ASSIGN_RE = re.compile(r"^(\s*)([A-Za-z_][\w.\[\]'\"]*\s*=(?!=)\s*)(.+)$")

#: 纯字面量初始化：挖掉这些没有考察价值（如 `result = 0`），
#: 真正要考的是后续带运算的赋值（如 `result = value * 17`）。
_LITERAL_ONLY_RE = re.compile(
    r"""^(?:
        -?\d+(?:\.\d+)?            # 数字：0 / 1 / 3.14
        | True|False|None          # 布尔与空值
        | ''|""                    # 空字符串
        | \[\s*\]|\{\s*\}|\(\s*\)  # 空容器
    )$""",
    re.VERBOSE,
)


def _is_meaningful(expr: str) -> bool:
    """该赋值右侧是否值得挖空：过滤纯字面量初始化。"""
    return not _LITERAL_ONLY_RE.match(expr.strip())


def count_blanks(code: str) -> int:
    """统计代码里已有多少个挖空占位符。"""
    return len(_BLANK_RE.findall(code))


def blank_code(*, code: str, blanks: int) -> tuple[str, list[str]]:
    """从代码里按编号挖出 `blanks` 个空。

    Args:
        code: 完整代码（不含挖空占位符）。
        blanks: 要挖的空数，与 `Question.content["blanks"]` 一致。

    Returns:
        `(挖空后的代码, 按挖空顺序的答案列表)`；`blanks <= 0` 时原样返回。

    Raises:
        ValidationError: 可挖的赋值语句不足 `blanks` 个。
    """
    if blanks <= 0:
        return code, []

    lines = code.splitlines()
    # (行号, 起, 止, 答案, 是否值得挖)；值得挖的排在前面，同组内保持原文顺序
    picks: list[tuple[int, int, int, str, bool]] = []

    for index, line in enumerate(lines):
        if "#" in line:
            # 含行内注释的行整行跳过，避免把注释挖进答案
            continue
        match = _ASSIGN_RE.match(line)
        if match is None:
            continue
        expr = match.group(3).rstrip()
        if not expr:
            continue
        start = match.start(3)
        # `result = 0` 这类没有考察价值，只在候选不足时才兜底
        picks.append((index, start, start + len(expr), expr, _is_meaningful(expr)))

    if len(picks) < blanks:
        raise ValidationError(
            f"代码里可挖空的赋值语句不足：需要 {blanks} 个，实际 {len(picks)} 个"
        )

    chosen = _select_blanks(picks, blanks)
    # 按行号顺序编号，保证 `___(1)___` 从上到下出现，答案顺序与之一致
    chosen.sort(key=lambda item: item[0])
    for order, (index, start, end, _answer, _meaningful) in enumerate(chosen, start=1):
        lines[index] = f"{lines[index][:start]}___({order})___{lines[index][end:]}"

    return "\n".join(lines), [answer for (_i, _s, _e, answer, _m) in chosen]


def _select_blanks(
    picks: list[tuple[int, int, int, str, bool]], blanks: int
) -> list[tuple[int, int, int, str, bool]]:
    """选择要挖的赋值语句。

    优先级（关键：结果通常在代码末尾算出）：

    1. 只挖**有考察价值**的赋值，并且**从后往前**取——
       例如 `step_0 = value * 0 ... step_17 = value * 17`，
       考点是最后的 `value * 17`，不是第一行；
    2. 有意义的赋值不够时，才用纯字面量初始化兜底。
    """
    meaningful = [item for item in picks if item[4]]
    literals = [item for item in picks if not item[4]]
    if len(meaningful) >= blanks:
        return meaningful[-blanks:]
    return meaningful + literals[: blanks - len(meaningful)]
