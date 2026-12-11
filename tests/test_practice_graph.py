"""N-01 状态机与 SP-12 仓储测试。

覆盖：
- 仓储 CRUD 与中国自然日限额
- 状态机 generate 跑到 await_answer 中断；grade 用同一 thread_id 恢复
- state 瘦身：落库后 contents / questions 从 checkpoint 清空
- 转人工题不阻塞其他题、不计入分数
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Any

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver
from sqlalchemy.orm import Session

from contexts.exam_grading.infrastructure.grader import LLMAnswerGrader
from contexts.exam_paper_generation.infrastructure.generator import LLMQuestionGenerator
from contexts.self_practice.application.graph import PracticeGraph
from contexts.self_practice.domain.ports import Question
from contexts.self_practice.domain.repositories import PracticeRepository
from contexts.self_practice.infrastructure.practice_repository import SqlPracticeRepository
from shared.common.enums import PracticeStatus, QuestionType, SessionType
from shared.common.exception import LLMUnavailableError
from shared.infrastructure.db.models import Course, Video
from shared.infrastructure.db.session import init_db
from shared.infrastructure.llm.fake_adapter import FakeLLMAdapter


@pytest.fixture
def repo(session: Session) -> PracticeRepository:
    init_db()
    session.add(Course(course_id="c1", title="课程", subject_level1="计算机"))
    session.add(
        Video(
            video_id="v1",
            chapter_id="ch1",
            course_id="c1",
            title="视频1",
            content_md="这是视频一的讲解内容，用于出题。" * 20,
        )
    )
    session.add(
        Video(
            video_id="v2",
            chapter_id="ch1",
            course_id="c1",
            title="视频2",
            content_md="这是视频二的讲解内容，也用于出题。" * 20,
        )
    )
    session.flush()
    return SqlPracticeRepository(session=session)


def _graph(
    repo: PracticeRepository, *, questions: list[dict[str, Any]], grader: Any | None = None
) -> tuple[PracticeGraph, Any]:
    generator = LLMQuestionGenerator(llm=FakeLLMAdapter(default_json={"questions": questions}))
    actual_grader = grader or LLMAnswerGrader(llm=FakeLLMAdapter())
    graph = PracticeGraph(
        repository=repo,
        generator=generator,
        grader=actual_grader,
        checkpointer=SqliteSaver(sqlite3.connect(":memory:", check_same_thread=False)),
    )
    return graph


def _indefinite_item() -> dict[str, Any]:
    return {
        "type": "indefinite",
        "stem": "下列哪个是监督学习？",
        "options": [
            {"label": "A", "text": "分类"},
            {"label": "B", "text": "聚类"},
            {"label": "C", "text": "降维"},
            {"label": "D", "text": "生成"},
        ],
        "answer": [0],
    }


def test_repository_reads_video_content_md(repo: PracticeRepository) -> None:
    assert repo.get_video_contents(video_ids=["v1", "missing"]) == {
        "v1": "这是视频一的讲解内容，用于出题。" * 20
    }


def test_repository_counts_today(repo: PracticeRepository) -> None:
    repo.create_session(
        practice_id="pr_1",
        student_id="stu_1",
        session_type=SessionType.PRACTICE,
        course_id=None,
        course_title=None,
        chapter_id=None,
        video_ids=["v1"],
    )
    assert repo.count_today(student_id="stu_1", session_type=SessionType.PRACTICE) == 1
    assert repo.count_today(student_id="stu_1", session_type=SessionType.CHAPTER_EXAM) == 0


def test_count_today_splits_at_utc_16(repo: PracticeRepository) -> None:
    """中国自然日的边界是 UTC 16:00（FR-040 :656）。

    UTC 15:59:59 → 中国 23:59:59（当天）；UTC 16:00:00 → 中国次日 00:00:00。
    """
    repo.create_session(
        practice_id="pr_before",
        student_id="stu_tz",
        session_type=SessionType.PRACTICE,
        course_id=None,
        course_title=None,
        chapter_id=None,
        video_ids=["v1"],
        started_at=datetime(2026, 12, 11, 15, 59, 59),
    )
    repo.create_session(
        practice_id="pr_after",
        student_id="stu_tz",
        session_type=SessionType.PRACTICE,
        course_id=None,
        course_title=None,
        chapter_id=None,
        video_ids=["v1"],
        started_at=datetime(2026, 12, 11, 16, 0, 0),
    )
    day_11 = datetime(2026, 12, 11, 4, 0, 0)  # 中国 12-11 12:00
    day_12 = datetime(2026, 12, 12, 4, 0, 0)  # 中国 12-12 12:00
    assert repo.count_today(student_id="stu_tz", session_type=SessionType.PRACTICE, now=day_11) == 1
    assert repo.count_today(student_id="stu_tz", session_type=SessionType.PRACTICE, now=day_12) == 1
    # 再过一天归零，限额自然重置
    day_13 = datetime(2026, 12, 13, 4, 0, 0)
    assert repo.count_today(student_id="stu_tz", session_type=SessionType.PRACTICE, now=day_13) == 0


def test_count_today_is_independent_per_type_and_student(repo: PracticeRepository) -> None:
    """练习 / 考试独立计数，且不同学生互不影响（FR-040）。"""
    same_day = datetime(2026, 12, 11, 4, 0, 0)
    for index, session_type in enumerate(
        [SessionType.PRACTICE, SessionType.PRACTICE, SessionType.CHAPTER_EXAM]
    ):
        repo.create_session(
            practice_id=f"pr_mix_{index}",
            student_id="stu_mix",
            session_type=session_type,
            course_id=None,
            course_title=None,
            chapter_id=None,
            video_ids=["v1"],
            started_at=same_day,
        )
    repo.create_session(
        practice_id="pr_other",
        student_id="stu_other",
        session_type=SessionType.PRACTICE,
        course_id=None,
        course_title=None,
        chapter_id=None,
        video_ids=["v1"],
        started_at=same_day,
    )
    assert repo.count_today(
        student_id="stu_mix", session_type=SessionType.PRACTICE, now=same_day
    ) == 2
    assert repo.count_today(
        student_id="stu_mix", session_type=SessionType.CHAPTER_EXAM, now=same_day
    ) == 1
    assert repo.count_today(
        student_id="stu_other", session_type=SessionType.PRACTICE, now=same_day
    ) == 1


def test_generate_interrupts_then_grade_resumes(repo: PracticeRepository) -> None:
    graph = _graph(repo, questions=[_indefinite_item()])
    out = graph.invoke_generate(
        {
            "student_id": "stu_1",
            "session_type": SessionType.PRACTICE,
            "video_ids": ["v1"],
            "course_id": "c1",
        },
        thread_id="pr_test_1",
    )
    assert "__interrupt__" in out
    practice_id = out["__interrupt__"][0].value["practiceId"]
    assert repo.get_session(practice_id=practice_id) is not None

    result = graph.invoke_grade(thread_id="pr_test_1", answers=[])
    assert result["stage"] == "done"
    record = repo.get_session(practice_id=practice_id)
    assert record is not None
    assert record.status == PracticeStatus.SUBMITTED.value


def test_checkpoint_is_slim_after_persist(repo: PracticeRepository) -> None:
    graph = _graph(repo, questions=[_indefinite_item()])
    config = {"configurable": {"thread_id": "pr_slim"}}
    graph.invoke_generate(
        {
            "student_id": "stu_1",
            "session_type": SessionType.PRACTICE,
            "video_ids": ["v1"],
        },
        thread_id="pr_slim",
    )
    checkpoint = graph._graph.get_state(config)  # noqa: SLF001 测试内部状态以验证瘦身
    values = checkpoint.values
    assert "contents" not in values or values["contents"] == []
    assert "questions" not in values or values["questions"] == []
    assert "summaries" not in values or values["summaries"] == []


def test_generated_question_is_persisted(repo: PracticeRepository) -> None:
    graph = _graph(repo, questions=[_indefinite_item()])
    out = graph.invoke_generate(
        {
            "student_id": "stu_1",
            "session_type": SessionType.PRACTICE,
            "video_ids": ["v1"],
        },
        thread_id="pr_test_2",
    )
    practice_id = out["__interrupt__"][0].value["practiceId"]
    questions = repo.get_questions(practice_id=practice_id)
    assert len(questions) >= 1
    assert questions[0].question_type == QuestionType.INDEFINITE.value


def test_grade_scores_answers(repo: PracticeRepository) -> None:
    graph = _graph(
        repo,
        questions=[_indefinite_item()],
        grader=LLMAnswerGrader(llm=FakeLLMAdapter()),
    )
    out = graph.invoke_generate(
        {
            "student_id": "stu_1",
            "session_type": SessionType.PRACTICE,
            "video_ids": ["v1"],
        },
        thread_id="pr_test_3",
    )
    practice_id = out["__interrupt__"][0].value["practiceId"]
    questions = repo.get_questions(practice_id=practice_id)
    answers = [{"questionId": q.question_id, "answer": [0]} for q in questions]
    result = graph.invoke_grade(thread_id="pr_test_3", answers=answers)
    assert result["correct_count"] == len(questions)
    assert result["full_score"] == float(len(questions))
    assert result["total_score"] == result["full_score"]


def test_manual_grading_does_not_block_others(repo: PracticeRepository) -> None:
    class _FlakyGrader:
        def __init__(self) -> None:
            self.calls = 0

        def grade(self, *, question: Question, answer: Any) -> Any:
            from contexts.self_practice.domain.ports import GradeResult

            self.calls += 1
            if self.calls == 1:
                raise LLMUnavailableError("模拟不可用")
            return GradeResult(
                question_id=question.question_id,
                is_correct=True,
                score=1.0,
                feedback="正确",
            )

    graph = _graph(repo, questions=[_indefinite_item(), _indefinite_item()], grader=_FlakyGrader())
    out = graph.invoke_generate(
        {
            "student_id": "stu_1",
            "session_type": SessionType.PRACTICE,
            "video_ids": ["v1"],
        },
        thread_id="pr_test_4",
    )
    practice_id = out["__interrupt__"][0].value["practiceId"]
    questions = repo.get_questions(practice_id=practice_id)
    answers = [{"questionId": q.question_id, "answer": [0]} for q in questions]
    result = graph.invoke_grade(thread_id="pr_test_4", answers=answers)
    assert result["stage"] == "done"
    assert result["full_score"] == float(len(questions) - 1)  # 转人工题不计入
