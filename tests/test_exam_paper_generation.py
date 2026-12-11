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

from contexts.exam_paper_generation.domain.planning import plan_counts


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
