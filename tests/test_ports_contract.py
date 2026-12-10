"""端口契约冻结守卫（规划 :135「Day 1 下午前冻结端口签名」）。

这个测试的作用是：**谁改了冻结的签名，pytest 立刻红**。
改契约必须先找组长（决策 D-09、全员须知第 1 条）。
"""

from __future__ import annotations

import inspect
from dataclasses import FrozenInstanceError

import pytest

from contexts.self_practice.domain.ports import (
    CHAPTER_EXAM_PLAN,
    GradeResult,
    GradingPort,
    Question,
    QuestionGenerationPort,
    QuestionPlan,
    VideoContent,
    VideoSummary,
)
from shared.common.enums import QuestionType


def _params(func: object) -> list[tuple[str, inspect.ParameterKind]]:
    return [(name, p.kind) for name, p in inspect.signature(func).parameters.items()]  # type: ignore[arg-type]


def test_question_generation_port_signature_is_frozen() -> None:
    assert _params(QuestionGenerationPort.plan_counts) == [
        ("self", inspect.Parameter.POSITIONAL_OR_KEYWORD),
        ("content_length", inspect.Parameter.KEYWORD_ONLY),
        ("has_code_block", inspect.Parameter.KEYWORD_ONLY),
    ]
    assert _params(QuestionGenerationPort.generate_by_video) == [
        ("self", inspect.Parameter.POSITIONAL_OR_KEYWORD),
        ("video_contents", inspect.Parameter.KEYWORD_ONLY),
        ("plan", inspect.Parameter.KEYWORD_ONLY),
    ]
    assert _params(QuestionGenerationPort.generate_chapter_exam) == [
        ("self", inspect.Parameter.POSITIONAL_OR_KEYWORD),
        ("summaries", inspect.Parameter.KEYWORD_ONLY),
        ("plan", inspect.Parameter.KEYWORD_ONLY),
    ]


def test_grading_port_signature_is_frozen() -> None:
    assert _params(GradingPort.grade) == [
        ("self", inspect.Parameter.POSITIONAL_OR_KEYWORD),
        ("question", inspect.Parameter.KEYWORD_ONLY),
        ("answer", inspect.Parameter.KEYWORD_ONLY),
    ]


def test_chapter_exam_plan_is_fixed_20_5_1_1() -> None:
    """需求书 FR-037 :634。"""
    assert CHAPTER_EXAM_PLAN == QuestionPlan(indefinite=20, essay=5, code=1, scenario=1)
    assert CHAPTER_EXAM_PLAN.total == 27


def test_question_plan_total() -> None:
    assert QuestionPlan(indefinite=10, essay=3, code=0, scenario=1).total == 14


def test_value_objects_are_frozen() -> None:
    question = Question(
        question_id="q1",
        video_id="vid_01",
        question_type=QuestionType.ESSAY,
        content={"stem": "简述过拟合"},
        reference_answer={"points": ["训练误差小", "测试误差大"]},
    )
    with pytest.raises(FrozenInstanceError):
        question.explanation = "改不了"  # type: ignore[misc]

    result = GradeResult(question_id="q1", is_correct=True, score=1.0, feedback="正确")
    with pytest.raises(FrozenInstanceError):
        result.score = 0.0  # type: ignore[misc]


def test_ports_are_runtime_checkable() -> None:
    class _Gen:
        def plan_counts(self, *, content_length: int, has_code_block: bool) -> QuestionPlan:
            return QuestionPlan(1, 1, 0, 1)

        def generate_by_video(self, *, video_contents, plan) -> list[Question]:
            return []

        def generate_chapter_exam(self, *, summaries, plan) -> list[Question]:
            return []

    class _Grader:
        def grade(self, *, question: Question, answer: object) -> GradeResult:
            return GradeResult(question_id=question.question_id, is_correct=True, score=1.0, feedback="")

    assert isinstance(_Gen(), QuestionGenerationPort)
    assert isinstance(_Grader(), GradingPort)


def test_video_summary_shape() -> None:
    summary = VideoSummary(video_id="vid_01", title="1.1", summary="要点")
    assert (summary.video_id, summary.title, summary.summary) == ("vid_01", "1.1", "要点")


def test_video_content_shape() -> None:
    """按视频并行出题的入参（决策 D-17）。"""
    item = VideoContent(video_id="vid_01", content="# 机器学习概述")
    assert (item.video_id, item.content) == ("vid_01", "# 机器学习概述")
