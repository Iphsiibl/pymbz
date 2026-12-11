"""题量规划（domain 纯函数，不依赖数据库 / 网络 / 框架）。

需求依据：

- FR-014 `:428` 题量按内容总长度映射：`<1500` → 10+3；`1500–4000` → 12+4；`>4000` → 15+5
- FR-015 `:432` 场景分析固定 1 道；代码填空固定 1 道，仅当存在 >=15 行代码块

**字数口径**：本模块不自己算字数。调用方必须先用
`shared.common.util.string_util.count_chars` 算好「合并后总字数」再传进来，
保证与组长、组员 4 的口径一致（分工文档「常见坑」第 4 条）。

**依赖约束**：本模块只允许 import `shared.common` 与
`contexts.self_practice.domain.ports`，不得 import 任何 infrastructure
（`.importlinter` 的 `producer-layers` 契约强制）。
"""

from __future__ import annotations

from contexts.self_practice.domain.ports import QuestionPlan

#: 场景分析固定 1 道（FR-015 :432），与字数、代码块都无关
_SCENARIO_COUNT = 1


def plan_counts(*, content_length: int, has_code_block: bool) -> QuestionPlan:
    """按内容总长度与是否含长代码块给出题量分配。

    Args:
        content_length: 合并后总字数，用 `count_chars` 口径（去掉代码块与 Markdown 标记）。
        has_code_block: 是否存在 >=15 行的 ``` 代码块（`has_long_code_block` 口径）。

    Returns:
        QuestionPlan: 四种题型的题量分配，`total` 为四项之和。
    """
    if content_length < 1500:
        indefinite, essay = 10, 3
    elif content_length <= 4000:
        indefinite, essay = 12, 4
    else:
        indefinite, essay = 15, 5

    return QuestionPlan(
        indefinite=indefinite,
        essay=essay,
        # 代码填空：无长代码块时静默跳过，题量为 0（不提示、不报错）
        code=1 if has_code_block else 0,
        scenario=_SCENARIO_COUNT,
    )
