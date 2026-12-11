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
    picks: list[tuple[int, int, int, str]] = []  # (行号, 起, 止, 答案)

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
        picks.append((index, start, start + len(expr), expr))

    if len(picks) < blanks:
        raise ValidationError(
            f"代码里可挖空的赋值语句不足：需要 {blanks} 个，实际 {len(picks)} 个"
        )

    chosen = picks[:blanks]
    for order, (index, start, end, _answer) in enumerate(chosen, start=1):
        lines[index] = f"{lines[index][:start]}___({order})___{lines[index][end:]}"

    return "\n".join(lines), [answer for (_index, _start, _end, answer) in chosen]
