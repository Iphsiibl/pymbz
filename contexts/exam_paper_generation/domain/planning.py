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

from collections.abc import Collection, Mapping

from contexts.self_practice.domain.ports import QuestionPlan
from shared.common.exception import ValidationError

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


def _split_by_weight(*, total: int, weights: Mapping[str, int]) -> dict[str, int]:
    """按权重比例把 `total` 拆成非负整数，最大余数法保证总和精确等于 `total`。"""
    if total <= 0:
        return dict.fromkeys(weights, 0)
    weight_sum = sum(weights.values())
    if weight_sum <= 0:
        raise ValidationError("题量比例分配失败：所有视频字数之和必须大于 0")

    quotas = {key: total * weight / weight_sum for key, weight in weights.items()}
    result = {key: int(quota) for key, quota in quotas.items()}
    remaining = total - sum(result.values())
    # 余数大的优先；余数相同取字数大的；再相同按 video_id 字典序，保证结果可复现
    order = sorted(weights, key=lambda key: (-(quotas[key] - result[key]), -weights[key], key))
    for key in order[:remaining]:
        result[key] += 1
    return result


def allocate_counts(
    *,
    plan: QuestionPlan,
    lengths: Mapping[str, int],
    code_video_ids: Collection[str] = (),
) -> dict[str, QuestionPlan]:
    """把总题量按各视频字数比例分配到每个视频（决策 D-17）。

    - 不定项 / 论述：按字数**比例分配**，最大余数法保证总数与 `plan` 一致
    - 代码填空：全部分给「含 >=15 行代码块且字数最长」的视频
    - 场景分析：固定 1 道，分给字数最长的视频
    - **无单视频保底**：字数很短的视频可能分到 0 道

    Args:
        plan: 按**合并后总字数**算出的总题量。
        lengths: 各视频字数（`count_chars` 口径），key 为 video_id。
        code_video_ids: 含 >=15 行代码块的视频 id 集合。

    Returns:
        每个 video_id 对应的题量分配。

    Raises:
        ValidationError: 视频列表为空、字数之和为 0，
            或计划含代码填空但没有视频含长代码块。
    """
    if not lengths:
        raise ValidationError("题量比例分配失败：视频列表为空")
    if sum(lengths.values()) <= 0:
        raise ValidationError("题量比例分配失败：所有视频字数之和必须大于 0")

    indefinite = _split_by_weight(total=plan.indefinite, weights=lengths)
    essay = _split_by_weight(total=plan.essay, weights=lengths)

    # 字数最长者；并列时取 video_id 字典序最小，保证结果可复现
    longest = min(lengths, key=lambda key: (-lengths[key], key))

    code = dict.fromkeys(lengths, 0)
    if plan.code:
        candidates = [key for key in code_video_ids if key in lengths]
        if not candidates:
            raise ValidationError("计划含代码填空，但没有视频含 >=15 行代码块")
        code[min(candidates, key=lambda key: (-lengths[key], key))] = plan.code

    scenario = dict.fromkeys(lengths, 0)
    if plan.scenario:
        scenario[longest] = plan.scenario

    return {
        key: QuestionPlan(
            indefinite=indefinite[key],
            essay=essay[key],
            code=code[key],
            scenario=scenario[key],
        )
        for key in lengths
    }
