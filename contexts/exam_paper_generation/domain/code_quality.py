"""代码块可考性判定（domain 纯函数）。

背景：FR-015 `:432` 只说「代码块 >= 15 行就出 1 道代码填空」，
但实测课件里常有**为凑行数而堆砌**的示例代码：

```python
def demo(value):
    step_0 = value * 0
    step_1 = value * 1
    ...
    step_17 = value * 17
    return step_17
```

LLM 会原样照抄这种代码出题，挖空后题目变成「乘以 17」但答案是 `value * 0`，
完全没有考察意义。这类代码块**不该出代码题**（FR-015 允许「不满足条件时静默跳过」）。

判定规则（全部满足才算可考）：

1. 代码块 >= 15 个非空行（与 `has_long_code_block` 口径一致）；
2. 不是「同一变量名去数字后缀后重复 >= 8 次」的堆砌；
3. 存在至少一处**有考察价值**的赋值（右侧不是纯字面量）。

**依赖约束**：只允许 import 标准库与 `shared.common`。
"""

from __future__ import annotations

import re
from collections import Counter

#: 代码块内容（```lang 后到下一个 ```）
_CODE_BLOCK_RE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)

#: 赋值语句（与 blanking 口径一致，`(?!=)` 排除 `==`）
_ASSIGN_RE = re.compile(r"^\s*([A-Za-z_]\w*)\s*=(?!=)\s*(.+)$")

#: 同一基名（step_0 → step）重复多少次视为「凑行数堆砌」
_REPEAT_BASE_LIMIT = 8

#: 纯字面量（挖空无意义），与 `blanking._LITERAL_ONLY_RE` 同口径
_LITERAL_ONLY_RE = re.compile(
    r"""^(?:
        -?\d+(?:\.\d+)? | True|False|None | ''|"" | \[\s*\]|\{\s*\}|\(\s*\)
    )$""",
    re.VERBOSE,
)


def _is_meaningful(expr: str) -> bool:
    return not _LITERAL_ONLY_RE.match(expr.strip())


def is_teachable_code(code: str, *, min_lines: int = 15) -> bool:
    """一段代码是否值得出代码填空题。"""
    lines = [line for line in code.splitlines() if line.strip()]
    if len(lines) < min_lines:
        return False

    assigns: list[tuple[str, str]] = []
    for line in lines:
        if "#" in line:
            continue
        match = _ASSIGN_RE.match(line)
        if match is None:
            continue
        assigns.append((match.group(1), match.group(2).strip()))

    # 凑数堆砌：step_0 … step_17 这类同基名重复
    bases = Counter(re.sub(r"\d+$", "", name) for name, _expr in assigns)
    if any(count >= _REPEAT_BASE_LIMIT for count in bases.values()):
        return False

    # 至少要有一处可考的赋值，否则挖空只能挖字面量
    return any(_is_meaningful(expr) for _name, expr in assigns)


def has_teachable_code_block(content: str, *, min_lines: int = 15) -> bool:
    """课件里是否存在**可考**的长代码块。"""
    for block in _CODE_BLOCK_RE.findall(content or ""):
        if is_teachable_code(block, min_lines=min_lines):
            return True
    return False
