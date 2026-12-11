"""出题生产者 domain 纯函数测试。

SP-01 题量映射 `plan_counts`（需求书 FR-014 :428、FR-015 :432）：

| 合并后总字数 L | 不定项 | 论述 | 代码填空 | 场景 |
|---|---|---|---|---|
| L < 1500 | 10 | 3 | 0 或 1 | 1 |
| 1500 <= L <= 4000 | 12 | 4 | 0 或 1 | 1 |
| L > 4000 | 15 | 5 | 0 或 1 | 1 |

代码填空仅当 `has_code_block` 为真（存在 >=15 行代码块）时为 1，否则为 0，
且**静默跳过、不提示**。
"""

from __future__ import annotations

import pytest

from contexts.exam_paper_generation.domain.blanking import blank_code, count_blanks
from contexts.exam_paper_generation.domain.planning import allocate_counts, plan_counts
from shared.common.exception import ValidationError


@pytest.mark.parametrize(
    ("content_length", "expected_indefinite", "expected_essay"),
    [
        (0, 10, 3),  # 空内容也落在最低档
        (1499, 10, 3),  # < 1500 的上界
        (1500, 12, 4),  # 1500~4000 的下界
        (4000, 12, 4),  # 1500~4000 的上界
        (4001, 15, 5),  # > 4000 的下界
    ],
)
def test_plan_counts_three_tiers(
    content_length: int, expected_indefinite: int, expected_essay: int
) -> None:
    """三档映射与边界（1499 / 1500 / 4000 / 4001）。"""
    plan = plan_counts(content_length=content_length, has_code_block=False)
    assert plan.indefinite == expected_indefinite
    assert plan.essay == expected_essay


@pytest.mark.parametrize("content_length", [0, 1499, 1500, 4000, 4001, 99999])
@pytest.mark.parametrize("has_code_block", [False, True])
def test_scenario_is_always_one(content_length: int, has_code_block: bool) -> None:
    """场景分析固定 1 道（FR-015 :432），与字数、代码块都无关。"""
    plan = plan_counts(content_length=content_length, has_code_block=has_code_block)
    assert plan.scenario == 1


def test_code_is_zero_without_code_block() -> None:
    """无 >=15 行代码块时代码填空为 0（静默跳过，不提示）。"""
    plan = plan_counts(content_length=5000, has_code_block=False)
    assert plan.code == 0


def test_code_is_one_with_code_block() -> None:
    """有 >=15 行代码块时代码填空为 1。"""
    plan = plan_counts(content_length=5000, has_code_block=True)
    assert plan.code == 1


def test_total_is_sum_of_four_types() -> None:
    """`QuestionPlan.total` 是四项之和（端口契约 §2）。"""
    plan = plan_counts(content_length=5000, has_code_block=True)
    assert plan.total == 15 + 5 + 1 + 1


def test_real_data_from_platform() -> None:
    """平台实测数据（2026-12-10 抓取「第五模块: Transformer热身赛」8 个视频）。

    - 全选 8 个视频：合并课件 5172 字 -> >4000 档
    - 只选最短的第 7 个视频：247 字 -> <1500 档
    - 8 个视频均无 >=15 行代码块
    """
    all_videos = plan_counts(content_length=5172, has_code_block=False)
    assert (all_videos.indefinite, all_videos.essay, all_videos.code) == (15, 5, 0)
    assert all_videos.total == 21

    shortest_only = plan_counts(content_length=247, has_code_block=False)
    assert (shortest_only.indefinite, shortest_only.essay, shortest_only.code) == (10, 3, 0)
    assert shortest_only.total == 14


# ------------------------------------------------------------------ SP-02 代码挖空

_SAMPLE_CODE = """\
def demo(arr):
    n = len(arr)
    total = 0
    for i in range(n):
        total += i
    return total
"""

_CODE_WITH_COMPARE = """\
a = 1
if a == 1:
    b = 2
"""

_CODE_WITH_COMMENT = """\
x = 1  # 初始化
y = 2
"""


def test_count_blanks_counts_placeholders() -> None:
    assert count_blanks("n = len(arr)") == 0
    assert count_blanks("n = ___(1)___") == 1
    assert count_blanks("a = ___(1)___\nb = ___(2)___") == 2


def test_blank_code_zero_returns_original() -> None:
    code, answers = blank_code(code=_SAMPLE_CODE, blanks=0)
    assert code == _SAMPLE_CODE
    assert answers == []


def test_blank_code_blanks_assignment_right_hand_side() -> None:
    """优先挖赋值语句右侧表达式，保留缩进与变量名。"""
    code, answers = blank_code(code=_SAMPLE_CODE, blanks=2)
    assert answers == ["len(arr)", "0"]
    assert "    n = ___(1)___" in code
    assert "    total = ___(2)___" in code
    assert count_blanks(code) == 2


def test_blank_code_numbering_follows_answer_order() -> None:
    code, answers = blank_code(code=_SAMPLE_CODE, blanks=1)
    assert answers == ["len(arr)"]
    assert "___(1)___" in code
    assert "___(2)___" not in code


def test_blank_code_ignores_comparison() -> None:
    """`==` 不是赋值，不能被挖。"""
    code, answers = blank_code(code=_CODE_WITH_COMPARE, blanks=2)
    assert answers == ["1", "2"]
    assert "if a == 1:" in code


def test_blank_code_skips_lines_with_inline_comment() -> None:
    """含行内注释的行整行跳过，避免把注释挖进答案。"""
    code, answers = blank_code(code=_CODE_WITH_COMMENT, blanks=1)
    assert answers == ["2"]
    assert "x = 1  # 初始化" in code


def test_blank_code_raises_when_not_enough_candidates() -> None:
    """挖不出指定数量时抛错，由调用方按「丢弃该题并记日志」处理。"""
    with pytest.raises(ValidationError):
        blank_code(code=_CODE_WITH_COMMENT, blanks=2)


# ------------------------------------------------------------------ 题量比例分配

#: 平台实测 8 个视频的课件字数（2026-12-10 抓取）
_REAL_LENGTHS = {
    "vid_01": 618,
    "vid_02": 608,
    "vid_03": 353,
    "vid_04": 708,
    "vid_05": 612,
    "vid_06": 1192,
    "vid_07": 247,
    "vid_08": 834,
}


def _sum_by_type(shares: dict[str, object], attr: str) -> int:
    return sum(getattr(plan, attr) for plan in shares.values())  # type: ignore[attr-defined]


def test_allocate_counts_preserves_totals() -> None:
    """分配后各题型总数必须与 plan 完全一致（最大余数法）。"""
    plan = plan_counts(content_length=5172, has_code_block=False)
    shares = allocate_counts(plan=plan, lengths=_REAL_LENGTHS)
    assert set(shares) == set(_REAL_LENGTHS)
    assert _sum_by_type(shares, "indefinite") == plan.indefinite == 15
    assert _sum_by_type(shares, "essay") == plan.essay == 5
    assert _sum_by_type(shares, "code") == plan.code == 0
    assert _sum_by_type(shares, "scenario") == plan.scenario == 1


def test_allocate_counts_has_no_per_video_floor() -> None:
    """无单视频保底：字数很短的视频可能分到 0 道。"""
    plan = plan_counts(content_length=5172, has_code_block=False)
    shares = allocate_counts(plan=plan, lengths=_REAL_LENGTHS)
    assert shares["vid_07"].essay == 0  # 247 字，8 个里最短


def test_allocate_counts_gives_more_to_longer_video() -> None:
    plan = plan_counts(content_length=5172, has_code_block=False)
    shares = allocate_counts(plan=plan, lengths=_REAL_LENGTHS)
    assert shares["vid_06"].indefinite > shares["vid_07"].indefinite  # 1192 字 vs 247 字


def test_allocate_counts_scenario_goes_to_longest_video() -> None:
    plan = plan_counts(content_length=5172, has_code_block=False)
    shares = allocate_counts(plan=plan, lengths=_REAL_LENGTHS)
    assert shares["vid_06"].scenario == 1
    assert _sum_by_type(shares, "scenario") == 1


def test_allocate_counts_code_goes_to_code_video() -> None:
    """代码填空只给含 >=15 行代码块的视频里字数最长的那个。"""
    plan = plan_counts(content_length=5172, has_code_block=True)
    shares = allocate_counts(
        plan=plan, lengths=_REAL_LENGTHS, code_video_ids=["vid_02", "vid_04"]
    )
    assert shares["vid_04"].code == 1  # 708 字 > 608 字
    assert shares["vid_02"].code == 0
    assert _sum_by_type(shares, "code") == 1


def test_allocate_counts_raises_when_code_planned_but_no_code_video() -> None:
    plan = plan_counts(content_length=5172, has_code_block=True)
    with pytest.raises(ValidationError):
        allocate_counts(plan=plan, lengths=_REAL_LENGTHS)


def test_allocate_counts_raises_on_empty_or_zero_lengths() -> None:
    plan = plan_counts(content_length=5172, has_code_block=False)
    with pytest.raises(ValidationError):
        allocate_counts(plan=plan, lengths={})
    with pytest.raises(ValidationError):
        allocate_counts(plan=plan, lengths={"vid_01": 0, "vid_02": 0})


def test_allocate_counts_is_deterministic_on_ties() -> None:
    """字数相同时按 video_id 字典序取，保证结果可复现。"""
    plan = plan_counts(content_length=100, has_code_block=False)
    lengths = {"vid_b": 50, "vid_a": 50}
    first = allocate_counts(plan=plan, lengths=lengths)
    second = allocate_counts(plan=plan, lengths=lengths)
    assert first == second
    assert first["vid_a"].scenario == 1  # 字典序最小者拿场景题
