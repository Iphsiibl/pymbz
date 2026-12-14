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

import json
import logging
import re
import time
from collections import Counter
from threading import Event
from typing import Any

import pytest

from contexts.exam_paper_generation.domain.blanking import blank_code, count_blanks
from contexts.exam_paper_generation.domain.planning import allocate_counts, plan_counts
from contexts.exam_paper_generation.infrastructure.generator import LLMQuestionGenerator
from contexts.self_practice.domain.ports import CHAPTER_EXAM_PLAN, QuestionPlan, VideoContent
from shared.common.enums import QuestionType
from shared.common.exception import LLMInvalidJsonError, LLMUnavailableError, ValidationError
from shared.infrastructure.llm.factory import get_llm
from shared.infrastructure.llm.fake_adapter import FakeLLMAdapter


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


def test_blank_code_skips_literal_initialization_first() -> None:
    """优先挖带运算的赋值，不挖 `result = 0` 这类字面量初始化。

    回归：曾出现「乘以 17」的题参考答案变成 `0`，因为挖到了初始化的 `result = 0`。
    """
    code = "def multiply(value):\n    result = 0\n    result = value * 17\n    return result\n"
    blanked, answers = blank_code(code=code, blanks=1)
    assert answers == ["value * 17"]
    assert "    result = ___(1)___" in blanked
    assert "result = 0" in blanked


def test_blank_code_prefers_last_meaningful_assignment() -> None:
    """递增命名的示例代码（step_0..step_17）应挖最后的计算行。

    回归：曾出现「乘以 17」的题挖了 `step_0 = value * 0`，答案变成 `value * 0`。
    """
    lines = "\n".join(f"    step_{i} = value * {i}" for i in range(18))
    code = f"def demo(value):\n{lines}\n    return step_17\n"
    _blanked, answers = blank_code(code=code, blanks=1)
    assert answers == ["value * 17"]


def test_blank_code_multiple_blanks_take_last_ones() -> None:
    """多个空时也优先取靠后的计算行，且编号按行号从前往后。"""
    code = "a = value * 1\nb = value * 2\nc = value * 3\n"
    blanked, answers = blank_code(code=code, blanks=2)
    assert answers == ["value * 2", "value * 3"]
    assert "a = value * 1" in blanked
    assert "b = ___(1)___" in blanked
    assert "c = ___(2)___" in blanked


def test_blank_code_falls_back_to_literal_when_needed() -> None:
    """全代码只有字面量赋值时，仍能挖出空，不至于直接丢弃该题。"""
    code = "a = 1\nb = 2\n"
    _blanked, answers = blank_code(code=code, blanks=2)
    assert answers == ["1", "2"]


def test_blank_code_mixed_prefers_meaningful_without_reordering() -> None:
    """有价值的优先，数量够时不碰字面量；答案顺序按挖空顺序。"""
    code = "n = 0\nm = len(arr)\nk = n + m\n"
    _blanked, answers = blank_code(code=code, blanks=2)
    assert answers == ["len(arr)", "n + m"]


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


# ------------------------------------------------------------------ SP-10 出题适配器

_VIDEO_MARK = re.compile(r"\[(vid_[a-z0-9]+)\]")


def _video_of(prompt: str) -> str:
    match = _VIDEO_MARK.search(prompt)
    return match.group(1) if match else ""


def _video_index(video_id: str) -> int:
    """从 `vid_xx` 里取编号，用于给不同视频分配不同考点（去重友好）。"""
    digits = "".join(char for char in video_id if char.isdigit())
    return int(digits) if digits else 0


#: 可考的示例代码：>=15 行、非凑行堆砌、有明确计算
_TEACHABLE_CODE = """\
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


def _video(video_id: str, *, with_code: bool = False) -> VideoContent:
    """构造带 video_id 标记的课件；`with_code` 时附带 >=15 行可考代码块。"""
    body = f"[{video_id}] " + "机器学习是让程序从数据中学习规律的方法。" * 20
    if with_code:
        body += f"\n\n```python\n{_TEACHABLE_CODE}```"
    return VideoContent(video_id=video_id, content=body)


def _indefinite_item(stem: str = "下列哪些属于监督学习？") -> dict[str, Any]:
    """构造不定项题；`stem` 可变，用于生成**不同**考点（去重会保留先出现的）。"""
    return {
        "type": "indefinite",
        "stem": stem,
        "options": [
            {"label": "A", "text": "分类"},
            {"label": "B", "text": "聚类"},
            {"label": "C", "text": "回归"},
            {"label": "D", "text": "降维"},
        ],
        "answer": [0, 2],
        "explanation": "分类与回归都有标签",
    }


#: 符合「同一份课件出多道不同考点」的题干，避免被去重合并
_DISTINCT_STEMS = (
    "下列哪些属于监督学习？",
    "下列哪些属于无监督学习？",
    "训练集的主要作用是什么？",
    "下列哪些属于缓解过拟合的常见手段？",
    "欠拟合的典型表现是什么？",
)


def _distinct_items(count: int) -> list[dict[str, Any]]:
    """生成 `count` 道不同考点的题，供多题场景使用。"""
    if count > len(_DISTINCT_STEMS):
        raise ValueError("题干池不足")
    return [_indefinite_item(stem) for stem in _DISTINCT_STEMS[:count]]


def _essay_item(stem: str = "简述过拟合的成因") -> dict[str, Any]:
    return {"type": "essay", "stem": stem, "points": ["容量过大", "数据不足"]}


def _code_item() -> dict[str, Any]:
    return {
        "type": "code",
        "stem": "补全下列代码",
        "code": "n = len(arr)\ntotal = 0\nprint(total)\n",
        "blanks": 1,
    }


def _scenario_item() -> dict[str, Any]:
    return {
        "type": "scenario",
        "scenario": "训练集准确率 99%、测试集 62%",
        "stem": "请给出判断与处理思路",
        "points": ["先判断过拟合", "再考虑正则化"],
    }


class _StubLLM:
    """按 prompt 里的 video_id 标记决定行为，**不依赖调用顺序**（并行安全）。

    `FakeLLMAdapter` 的 `responses` 按调用次数取，并行下会乱序，
    所以并行与失败隔离测试用这个替身。
    """

    def __init__(
        self,
        *,
        fail_videos: frozenset[str] = frozenset(),
        items: list[dict[str, Any]] | None = None,
        payload_by_video: dict[str, Any] | None = None,
        slow_videos: frozenset[str] = frozenset(),
        slow_seconds: float = 0.3,
        items_by_call: dict[str, list[list[dict[str, Any]]]] | None = None,
        invalid_json_videos: frozenset[str] = frozenset(),
        fail_on_call: dict[str, frozenset[int]] | None = None,
    ) -> None:
        self._fail = set(fail_videos)
        # None 表示「按视频 / 调用自动给不同考点」，避免题干相同被去重合并
        self._items = items
        self._payload_by_video = payload_by_video or {}
        self._slow = set(slow_videos)
        self._slow_seconds = slow_seconds
        self._items_by_call = items_by_call or {}
        self._invalid_json = set(invalid_json_videos)
        self._fail_on_call = fail_on_call or {}
        self._calls_by_video: dict[str, int] = {}
        self.prompts: list[str] = []

    def complete_json(
        self,
        prompt: str,
        *,
        schema: dict[str, Any] | None = None,
        system: str | None = None,
    ) -> dict[str, Any]:
        video_id = _video_of(prompt)
        self.prompts.append(prompt)
        call_index = self._calls_by_video.get(video_id, 0)
        self._calls_by_video[video_id] = call_index + 1
        if video_id in self._slow:
            time.sleep(self._slow_seconds)
        if video_id in self._fail or call_index in self._fail_on_call.get(video_id, frozenset()):
            raise LLMUnavailableError("模拟该视频 LLM 不可用")
        if video_id in self._invalid_json:
            raise LLMInvalidJsonError("模拟重试后仍非 JSON")
        if video_id in self._payload_by_video:
            return self._payload_by_video[video_id]
        if video_id in self._items_by_call:
            sequence = self._items_by_call[video_id]
            items = sequence[min(call_index, len(sequence) - 1)]
            return {"questions": list(items)}
        if self._items is None:
            # 按「视频编号 + 调用序号」轮换不同考点，避免同类题干被去重合并
            index = (_video_index(video_id) + call_index) % len(_DISTINCT_STEMS)
            return {"questions": [_indefinite_item(_DISTINCT_STEMS[index])]}
        return {"questions": list(self._items)}


def _generator(llm: _StubLLM, **kwargs: Any) -> LLMQuestionGenerator:
    return LLMQuestionGenerator(llm=llm, **kwargs)  # type: ignore[arg-type]


def test_plan_counts_delegates_to_domain() -> None:
    plan = _generator(_StubLLM()).plan_counts(content_length=5172, has_code_block=False)
    assert (plan.indefinite, plan.essay, plan.code, plan.scenario) == (15, 5, 0, 1)


def test_generate_by_video_returns_empty_for_no_videos() -> None:
    generator = _generator(_StubLLM())
    assert generator.generate_by_video(video_contents=[], plan=QuestionPlan(1, 0, 0, 0)) == []


@pytest.mark.parametrize("ids", [["vid_01", "vid_01"], [" "]])
def test_ambiguous_video_ids_are_rejected_before_calling_llm(ids: list[str]) -> None:
    llm = _StubLLM()
    with pytest.raises(ValidationError):
        _generator(llm).generate_by_video(
            video_contents=[_video(video_id) for video_id in ids],
            plan=QuestionPlan(2, 0, 0, 0),
        )
    assert not llm.prompts


def test_video_timeout_covers_configured_llm_timeout_and_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 只装配适配器，不发出网络请求。
    monkeypatch.setenv("LLM_PROVIDER", "real")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid")
    monkeypatch.setenv("LLM_MODEL", "test")
    monkeypatch.setenv("LLM_API_KEY", "test")
    monkeypatch.setenv("LLM_TIMEOUT", "90")
    llm = get_llm()
    assert LLMQuestionGenerator(llm=llm)._timeout == 180
    assert LLMQuestionGenerator(llm=llm, timeout=15)._timeout == 15


def test_single_video_timeout_returns_before_worker_finishes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release = Event()
    finished = Event()

    def blocked(*args: Any, **kwargs: Any) -> dict[str, Any]:
        release.wait(timeout=2)
        finished.set()
        return {"questions": [_indefinite_item()]}

    llm = _StubLLM()
    monkeypatch.setattr(llm, "complete_json", blocked)
    try:
        result = _generator(llm, timeout=0.05).generate_by_video(
            video_contents=[_video("vid_01")], plan=QuestionPlan(1, 0, 0, 0)
        )
        assert not finished.is_set()
        assert result == []
    finally:
        release.set()
    assert finished.wait(timeout=2)
    assert result == []


def test_batch_deadline_skips_backfill_after_slow_video(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 一条视频已出题，另一条请求仍在等待。整批到期后不再发起补题请求。
    from contexts.exam_paper_generation.infrastructure import generator

    monkeypatch.setattr(generator, "_BATCH_TIMEOUT", 0.2)
    llm = _StubLLM(slow_videos=frozenset({"vid_02"}), slow_seconds=1.0)
    questions = _generator(llm, timeout=5).generate_by_video(
        video_contents=[_video("vid_01"), _video("vid_02")],
        plan=QuestionPlan(indefinite=2, essay=0, code=0, scenario=0),
    )
    assert {q.video_id for q in questions} == {"vid_01"}
    assert len(llm.prompts) == 2


def test_generate_by_video_sets_source_video_id() -> None:
    llm = _StubLLM()
    generator = _generator(llm)
    contents = [_video("vid_01"), _video("vid_02")]
    questions = generator.generate_by_video(
        video_contents=contents, plan=QuestionPlan(indefinite=2, essay=0, code=0, scenario=0)
    )
    assert len(llm.prompts) == 2
    assert {question.video_id for question in questions} == {"vid_01", "vid_02"}


def test_single_video_failure_does_not_block_others() -> None:
    llm = _StubLLM(fail_videos=frozenset({"vid_02"}))
    contents = [_video("vid_01"), _video("vid_02")]
    questions = _generator(llm).generate_by_video(
        video_contents=contents, plan=QuestionPlan(indefinite=2, essay=0, code=0, scenario=0)
    )
    assert questions
    assert {question.video_id for question in questions} == {"vid_01"}


def test_slow_video_times_out_without_blocking_others() -> None:
    llm = _StubLLM(slow_videos=frozenset({"vid_02"}), slow_seconds=0.3)
    contents = [_video("vid_01"), _video("vid_02")]
    questions = _generator(llm, timeout=0.05).generate_by_video(
        video_contents=contents, plan=QuestionPlan(indefinite=2, essay=0, code=0, scenario=0)
    )
    assert {question.video_id for question in questions} == {"vid_01"}


def test_malformed_payload_fails_only_that_video() -> None:
    llm = _StubLLM(payload_by_video={"vid_02": {"unexpected": True}})
    contents = [_video("vid_01"), _video("vid_02")]
    questions = _generator(llm).generate_by_video(
        video_contents=contents, plan=QuestionPlan(indefinite=2, essay=0, code=0, scenario=0)
    )
    assert {question.video_id for question in questions} == {"vid_01"}


def test_invalid_question_is_dropped_not_fatal() -> None:
    llm = _StubLLM(items=[_indefinite_item(), {"type": "indefinite", "stem": "缺选项"}])
    questions = _generator(llm).generate_by_video(
        video_contents=[_video("vid_01")],
        plan=QuestionPlan(indefinite=1, essay=0, code=0, scenario=0),
    )
    assert len(questions) == 1
    assert questions[0].content["stem"] == "下列哪些属于监督学习？"


@pytest.mark.parametrize(
    "bad_item",
    [
        {"type": "unknown", "stem": "未知题型"},
        {"stem": "缺 type"},
        "不是对象",
        {"type": "essay", "stem": "缺 points"},
        {"type": "indefinite", "stem": "选项数不对", "options": [], "answer": [0]},
        {
            "type": "indefinite",
            "stem": "下标越界",
            "options": _indefinite_item()["options"],
            "answer": [9],
        },
        {"type": "code", "stem": "已含占位符", "code": "n = ___(1)___"},
        {"type": "code", "stem": "挖空数越界", "code": "n = len(arr)", "blanks": 9},
    ],
)
def test_invalid_items_are_dropped(bad_item: Any) -> None:
    llm = _StubLLM(items=[_indefinite_item(), bad_item])
    questions = _generator(llm).generate_by_video(
        video_contents=[_video("vid_01")],
        plan=QuestionPlan(indefinite=1, essay=0, code=0, scenario=0),
    )
    assert len(questions) == 1


def test_indefinite_shape_matches_contract() -> None:
    llm = _StubLLM(items=[_indefinite_item()])
    question = _generator(llm).generate_by_video(
        video_contents=[_video("vid_01")],
        plan=QuestionPlan(indefinite=1, essay=0, code=0, scenario=0),
    )[0]
    assert question.question_type is QuestionType.INDEFINITE
    assert [option["label"] for option in question.content["options"]] == ["A", "B", "C", "D"]
    assert question.reference_answer == {"answer": [0, 2]}
    assert question.explanation == "分类与回归都有标签"


def test_essay_and_scenario_shapes() -> None:
    llm = _StubLLM(items=[_essay_item(), _scenario_item()])
    questions = _generator(llm).generate_by_video(
        video_contents=[_video("vid_01")],
        plan=QuestionPlan(indefinite=0, essay=2, code=0, scenario=0),
    )
    by_type = {question.question_type: question for question in questions}
    assert by_type[QuestionType.ESSAY].content == {"stem": "简述过拟合的成因"}
    assert by_type[QuestionType.ESSAY].reference_answer == {"points": ["容量过大", "数据不足"]}
    assert by_type[QuestionType.SCENARIO].content == {
        "scenario": "训练集准确率 99%、测试集 62%",
        "stem": "请给出判断与处理思路",
    }


def test_code_question_is_blanked_by_domain() -> None:
    llm = _StubLLM(items=[_code_item()])
    question = _generator(llm).generate_by_video(
        video_contents=[_video("vid_01", with_code=True)],
        plan=QuestionPlan(indefinite=0, essay=0, code=1, scenario=0),
    )[0]
    assert question.question_type is QuestionType.CODE
    assert question.content["blanks"] == 1
    assert count_blanks(question.content["code"]) == 1
    assert question.reference_answer == {"answer": ["len(arr)"]}


def test_question_ids_are_unique(monkeypatch: pytest.MonkeyPatch) -> None:
    # 曾截断到 8 位，前缀相同的题目落库时会发生主键冲突。
    import uuid

    ids = iter([uuid.UUID(int=1), uuid.UUID(int=2)])
    monkeypatch.setattr(uuid, "uuid4", lambda: next(ids))
    llm = _StubLLM(items=_distinct_items(2))
    questions = _generator(llm).generate_by_video(
        video_contents=[_video("vid_01")],
        plan=QuestionPlan(indefinite=2, essay=0, code=0, scenario=0),
    )
    assert len(questions) == 2
    assert len({question.question_id for question in questions}) == 2


def test_video_with_zero_share_is_not_called() -> None:
    llm = _StubLLM()
    long_video = VideoContent(video_id="vid_long", content="[vid_long] " + "讲解内容。" * 500)
    short_video = VideoContent(video_id="vid_short", content="[vid_short] 短")
    questions = _generator(llm).generate_by_video(
        video_contents=[long_video, short_video],
        plan=QuestionPlan(indefinite=1, essay=0, code=0, scenario=0),
    )
    assert len(llm.prompts) == 1
    assert _video_of(llm.prompts[0]) == "vid_long"
    assert {question.video_id for question in questions} == {"vid_long"}


def test_generate_chapter_exam_uses_summaries() -> None:
    from contexts.self_practice.domain.ports import VideoSummary

    llm = _StubLLM()
    questions = _generator(llm).generate_chapter_exam(
        summaries=[
            VideoSummary(video_id="vid_s1", title="1.1 概述", summary="监督学习介绍。" * 10),
            VideoSummary(video_id="vid_s2", title="1.2 进阶", summary="过拟合与正则化。" * 10),
        ],
        plan=CHAPTER_EXAM_PLAN,
    )
    assert questions
    # 接口对接文档 §2.2：章节考试题不按视频分组，video_id 为 None
    assert {question.video_id for question in questions} == {None}
    assert all("1.1 概述" in prompt or "1.2 进阶" in prompt for prompt in llm.prompts)


def test_generate_chapter_exam_raises_on_all_empty_summaries() -> None:
    from contexts.self_practice.domain.ports import VideoSummary

    with pytest.raises(ValidationError):
        _generator(_StubLLM()).generate_chapter_exam(
            summaries=[VideoSummary(video_id="vid_s1", title="空", summary="")],
            plan=CHAPTER_EXAM_PLAN,
        )


# ------------------------------------------------------- Day 4 · 缺额补题与非 JSON 丢弃


def _video_sized(video_id: str, units: int, *, with_code: bool = False) -> VideoContent:
    """构造指定相对字数的视频；`with_code` 附带 >=15 行可考代码块。"""
    body = f"[{video_id}] " + "机器学习讲解内容。" * units
    if with_code:
        body += f"\n\n```python\n{_TEACHABLE_CODE}```"
    return VideoContent(video_id=video_id, content=body)


def _prompts_of(prompts: list[str], video_id: str) -> list[str]:
    return [prompt for prompt in prompts if _video_of(prompt) == video_id]


def test_failed_video_shortfall_is_backfilled() -> None:
    """失败视频的缺额从其他视频补上，且补题仍标注来源视频。"""
    llm = _StubLLM(
        fail_videos=frozenset({"vid_02"}),
        items_by_call={
            "vid_01": [
                [_indefinite_item(_DISTINCT_STEMS[0])],
                [_indefinite_item(_DISTINCT_STEMS[1])],
            ]
        },
    )
    questions = _generator(llm).generate_by_video(
        video_contents=[_video("vid_01"), _video("vid_02")],
        plan=QuestionPlan(indefinite=2, essay=0, code=0, scenario=0),
    )
    assert len(questions) == 2
    assert {question.video_id for question in questions} == {"vid_01"}
    assert len(_prompts_of(llm.prompts, "vid_02")) == 1  # 失败视频不参与补题


def test_backfill_asks_only_for_missing_type() -> None:
    """补题 Prompt 只要求缺的题型，不重复生成已满足的题型。"""
    llm = _StubLLM(
        fail_videos=frozenset({"vid_long"}),
        items_by_call={"vid_short": [_distinct_items(2), [_essay_item()]]},
    )
    contents = [_video_sized("vid_short", 20), _video_sized("vid_long", 30)]
    questions = _generator(llm).generate_by_video(
        video_contents=contents,
        plan=QuestionPlan(indefinite=2, essay=1, code=0, scenario=0),
    )
    assert Counter(question.question_type for question in questions) == Counter(
        {QuestionType.INDEFINITE: 2, QuestionType.ESSAY: 1}
    )
    backup_prompt = _prompts_of(llm.prompts, "vid_short")[-1]
    assert "论述题 1 道" in backup_prompt
    assert "不定项选择 0 道" in backup_prompt


def test_backfill_failure_keeps_existing_questions() -> None:
    """补题本身失败时，首轮已生成的题目仍要返回。"""
    llm = _StubLLM(
        fail_videos=frozenset({"vid_02"}),
        fail_on_call={"vid_01": frozenset({1})},
        items_by_call={"vid_01": [[_indefinite_item()], []]},
    )
    questions = _generator(llm).generate_by_video(
        video_contents=[_video("vid_01"), _video("vid_02")],
        plan=QuestionPlan(indefinite=2, essay=0, code=0, scenario=0),
    )
    assert len(questions) == 1
    assert questions[0].video_id == "vid_01"


def test_no_backfill_when_plan_is_satisfied() -> None:
    llm = _StubLLM(items=[_indefinite_item()])
    _generator(llm).generate_by_video(
        video_contents=[_video("vid_01")],
        plan=QuestionPlan(indefinite=1, essay=0, code=0, scenario=0),
    )
    assert len(llm.prompts) == 1


def test_no_backfill_when_all_videos_fail() -> None:
    llm = _StubLLM(fail_videos=frozenset({"vid_01", "vid_02"}))
    questions = _generator(llm).generate_by_video(
        video_contents=[_video("vid_01"), _video("vid_02")],
        plan=QuestionPlan(indefinite=2, essay=0, code=0, scenario=0),
    )
    assert questions == []
    assert len(llm.prompts) == 2


def test_code_shortfall_uses_healthy_code_video() -> None:
    """代码填空缺额只能由含长代码块的健康视频补。"""
    llm = _StubLLM(
        fail_videos=frozenset({"vid_long"}),
        items_by_call={"vid_short": [[_indefinite_item()], [_code_item()]]},
    )
    contents = [
        _video_sized("vid_short", 30, with_code=True),
        _video_sized("vid_long", 40, with_code=True),
    ]
    questions = _generator(llm).generate_by_video(
        video_contents=contents,
        plan=QuestionPlan(indefinite=2, essay=0, code=1, scenario=0),
    )
    code_questions = [q for q in questions if q.question_type is QuestionType.CODE]
    assert len(code_questions) == 1
    assert code_questions[0].video_id == "vid_short"
    # 补题可能多轮，只要有某一轮把代码填空缺额交给含码视频即可
    assert any("代码填空 1 道" in prompt for prompt in _prompts_of(llm.prompts, "vid_short"))


def test_code_shortfall_is_dropped_without_healthy_code_video() -> None:
    """健康视频都不含代码块时放弃代码缺额，不要求它出不可能的代码题。"""
    llm = _StubLLM(
        fail_videos=frozenset({"vid_long"}),
        items_by_call={"vid_short": [[_indefinite_item()]]},
    )
    contents = [
        _video_sized("vid_short", 30),
        _video_sized("vid_long", 40, with_code=True),
    ]
    questions = _generator(llm).generate_by_video(
        video_contents=contents,
        plan=QuestionPlan(indefinite=2, essay=0, code=1, scenario=0),
    )
    assert all(question.question_type is QuestionType.INDEFINITE for question in questions)
    backup_prompt = _prompts_of(llm.prompts, "vid_short")[1]
    assert "不定项选择 1 道" in backup_prompt
    assert "代码填空 0 道" in backup_prompt


def test_non_json_video_does_not_block_others() -> None:
    """非 JSON 重试后仍失败：丢弃该视频的题，其他视频与补题照常。"""
    llm = _StubLLM(invalid_json_videos=frozenset({"vid_02"}))
    questions = _generator(llm).generate_by_video(
        video_contents=[_video("vid_01"), _video("vid_02")],
        plan=QuestionPlan(indefinite=2, essay=0, code=0, scenario=0),
    )
    assert questions
    assert {question.video_id for question in questions} == {"vid_01"}


def test_non_json_is_retried_once_by_llm_port() -> None:
    """重试由 `complete_json` 内部完成；适配器只负责丢弃与记日志。"""
    llm = FakeLLMAdapter(responses=["not json", json.dumps({"questions": [_indefinite_item()]})])
    questions = LLMQuestionGenerator(llm=llm).generate_by_video(
        video_contents=[_video("vid_01")],
        plan=QuestionPlan(indefinite=1, essay=0, code=0, scenario=0),
    )
    assert len(questions) == 1
    assert llm.call_count == 2


def test_non_json_twice_is_dropped_without_raising() -> None:
    llm = FakeLLMAdapter(responses=["not json", "still not json"])
    questions = LLMQuestionGenerator(llm=llm).generate_by_video(
        video_contents=[_video("vid_01")],
        plan=QuestionPlan(indefinite=1, essay=0, code=0, scenario=0),
    )
    assert questions == []
    assert llm.call_count == 2


def test_non_json_logs_warning(caplog: pytest.LogCaptureFixture) -> None:
    """需求书 :784 要求丢弃时记录日志。"""
    llm = _StubLLM(invalid_json_videos=frozenset({"vid_02"}))
    with caplog.at_level(
        logging.WARNING, logger="contexts.exam_paper_generation.infrastructure.generator"
    ):
        _generator(llm).generate_by_video(
            video_contents=[_video("vid_01"), _video("vid_02")],
            plan=QuestionPlan(indefinite=2, essay=0, code=0, scenario=0),
        )
    assert "非 JSON" in caplog.text


def test_strict_quota_returns_fewer_questions(monkeypatch: pytest.MonkeyPatch) -> None:
    """严格模式：题量不足时不回填重复题，如实返回少题并记录缺口。"""
    monkeypatch.setenv("MBZ_STRICT_QUOTA", "1")
    llm = _StubLLM(items=[_indefinite_item()] * 3)  # 每次 3 道同一考点
    generator = _generator(llm)
    questions = generator.generate_by_video(
        video_contents=[_video_sized("vid_01", 10)],
        plan=QuestionPlan(indefinite=6, essay=0, code=0, scenario=0),
    )
    assert len(questions) < 6  # 不回填
    assert generator.last_shortfall == 6 - len(questions)
    assert generator.last_shortfall > 0


def test_default_quota_backfills_and_records_zero_shortfall(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """默认模式：回填到契约题量，缺口归零（保持现有验收口径）。"""
    monkeypatch.delenv("MBZ_STRICT_QUOTA", raising=False)
    llm = _StubLLM(items=[_indefinite_item()] * 3)
    generator = _generator(llm)
    questions = generator.generate_by_video(
        video_contents=[_video_sized("vid_01", 10)],
        plan=QuestionPlan(indefinite=6, essay=0, code=0, scenario=0),
    )
    assert len(questions) == 6
    assert generator.last_shortfall == 0


def test_strict_quota_logs_warning(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """严格模式必须记 WARNING，让题量缺口成为可见信号。"""
    monkeypatch.setenv("MBZ_STRICT_QUOTA", "1")
    llm = _StubLLM(items=[_indefinite_item()] * 3)
    with caplog.at_level(
        logging.WARNING, logger="contexts.exam_paper_generation.infrastructure.generator"
    ):
        _generator(llm).generate_by_video(
            video_contents=[_video_sized("vid_01", 10)],
            plan=QuestionPlan(indefinite=6, essay=0, code=0, scenario=0),
        )
    assert "题量不足" in caplog.text


def test_shortfall_is_reset_between_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    """每次出题重置缺口，避免上一次的结果串到下一次。"""
    monkeypatch.setenv("MBZ_STRICT_QUOTA", "1")
    generator = _generator(_StubLLM(items=[_indefinite_item()] * 3))
    generator.generate_by_video(
        video_contents=[_video_sized("vid_01", 10)],
        plan=QuestionPlan(indefinite=6, essay=0, code=0, scenario=0),
    )
    assert generator.last_shortfall > 0
    generator.generate_by_video(
        video_contents=[_video_sized("vid_01", 10)],
        plan=QuestionPlan(indefinite=1, essay=0, code=0, scenario=0),
    )
    assert generator.last_shortfall == 0


def test_failures_are_collected_for_empty_paper() -> None:
    """失败原因汇总到 last_failures，供上层空卷时给出可读提示。"""
    llm = _StubLLM(fail_videos=frozenset({"vid_01", "vid_02"}))
    generator = _generator(llm)
    questions = generator.generate_by_video(
        video_contents=[_video("vid_01"), _video("vid_02")],
        plan=QuestionPlan(indefinite=2, essay=0, code=0, scenario=0),
    )
    assert questions == []
    assert sorted(reason for _, reason in generator.last_failures) == ["服务异常", "服务异常"]


def test_non_json_failure_reason_is_recorded() -> None:
    llm = _StubLLM(invalid_json_videos=frozenset({"vid_01", "vid_02"}))
    generator = _generator(llm)
    generator.generate_by_video(
        video_contents=[_video("vid_01"), _video("vid_02")],
        plan=QuestionPlan(indefinite=2, essay=0, code=0, scenario=0),
    )
    assert {reason for _, reason in generator.last_failures} == {"输出异常"}


def test_timeout_failure_reason_is_recorded() -> None:
    llm = _StubLLM(slow_videos=frozenset({"vid_01"}), slow_seconds=0.3)
    generator = _generator(llm, timeout=0.05)
    generator.generate_by_video(
        video_contents=[_video("vid_01")],
        plan=QuestionPlan(indefinite=1, essay=0, code=0, scenario=0),
    )
    assert [reason for _, reason in generator.last_failures] == ["超时"]


def test_backfill_rounds_are_capped_at_three() -> None:
    """补题最多 3 轮：模型持续给新考点时，也不会无限调用 LLM。"""
    llm = _StubLLM()  # 默认按视频 / 调用轮换不同考点，补题能持续产出新题
    _generator(llm).generate_by_video(
        video_contents=[_video_sized("vid_01", 10)],
        plan=QuestionPlan(indefinite=5, essay=0, code=0, scenario=0),
    )
    # 1 次首轮 + 最多 3 次补题
    assert len(llm.prompts) <= 4


def test_backfill_prompt_lists_existing_stems() -> None:
    """补题 Prompt 必须列出已考过的题干，让模型换维度。"""
    llm = _StubLLM()
    _generator(llm).generate_by_video(
        video_contents=[_video_sized("vid_01", 10)],
        plan=QuestionPlan(indefinite=2, essay=0, code=0, scenario=0),
    )
    assert len(llm.prompts) >= 2
    assert "已经考过" in llm.prompts[-1]


def test_quota_is_met_when_llm_keeps_returning_same_stem() -> None:
    """模型反复只给同一道题时，用补题 + 回填把题量补足（宁可略重复，不能少题）。"""
    llm = _StubLLM(items=[_indefinite_item()] * 3)  # 每次给 3 道同一考点
    questions = _generator(llm).generate_by_video(
        video_contents=[_video_sized("vid_01", 10)],
        plan=QuestionPlan(indefinite=6, essay=0, code=0, scenario=0),
    )
    assert len(questions) == 6  # 首轮 3 道去重剩 1 道，补题后再回填到 6 道
    assert all(question.question_type is QuestionType.INDEFINITE for question in questions)


def test_quota_is_met_for_mixed_types_when_duplicates_exist() -> None:
    """按题型回填：缺什么补什么，最终四种题型数量与 plan 一致。"""
    llm = _StubLLM(items=[_indefinite_item(), _essay_item()])
    questions = _generator(llm).generate_by_video(
        video_contents=[_video_sized("vid_01", 10)],
        plan=QuestionPlan(indefinite=2, essay=1, code=0, scenario=0),
    )
    assert Counter(question.question_type for question in questions) == Counter(
        {QuestionType.INDEFINITE: 2, QuestionType.ESSAY: 1}
    )


def test_duplicate_stems_are_backfilled_to_quota() -> None:
    """去重后若题量不足，会补题或回填，最终必须满足契约题量（FR-014）。"""
    llm = _StubLLM(items=[_indefinite_item(), _indefinite_item()])
    questions = _generator(llm).generate_by_video(
        video_contents=[_video("vid_01")],
        plan=QuestionPlan(indefinite=2, essay=0, code=0, scenario=0),
    )
    assert len(questions) == 2  # 题量必须等于契约目标，不能被去重削掉
    # 补题失败时从被判定重复的题里回填，因此题干仍可能相同
    assert all(question.question_type is QuestionType.INDEFINITE for question in questions)


def test_last_failures_reset_between_calls() -> None:
    """每次出题重置失败记录，避免上一次的原因串到下一次。"""
    generator = _generator(_StubLLM(fail_videos=frozenset({"vid_01"})))
    plan = QuestionPlan(indefinite=1, essay=0, code=0, scenario=0)
    generator.generate_by_video(video_contents=[_video("vid_01")], plan=plan)
    assert generator.last_failures
    generator.generate_by_video(video_contents=[_video("vid_02")], plan=plan)
    assert generator.last_failures == []
