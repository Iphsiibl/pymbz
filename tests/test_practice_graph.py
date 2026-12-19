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
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from contexts.exam_grading.infrastructure.grader import LLMAnswerGrader
from contexts.exam_paper_generation.infrastructure.generator import LLMQuestionGenerator
from contexts.self_practice.application.graph import (
    PracticeGraph,
    _daily_limit,
    _lock_for,
    _student_lock_for,
)
from contexts.self_practice.domain.ports import GradeResult, Question
from contexts.self_practice.domain.repositories import PracticeRepository
from contexts.self_practice.infrastructure.practice_repository import SqlPracticeRepository
from shared.common.enums import PracticeStatus, QuestionType, SessionType
from shared.common.exception import (
    ConflictError,
    DailyLimitExceededError,
    LLMUnavailableError,
)
from shared.infrastructure.db.models import Course, PracticeAnswer, Video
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
    repo: PracticeRepository,
    *,
    questions: list[dict[str, Any]],
    grader: Any | None = None,
    sanitizer: Any | None = None,
) -> PracticeGraph:
    generator = LLMQuestionGenerator(llm=FakeLLMAdapter(default_json={"questions": questions}))
    actual_grader = grader or LLMAnswerGrader(llm=FakeLLMAdapter())
    return PracticeGraph(
        repository=repo,
        generator=generator,
        grader=actual_grader,
        checkpointer=SqliteSaver(sqlite3.connect(":memory:", check_same_thread=False)),
        sanitizer=sanitizer,
    )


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


def _save_test_question(repo: PracticeRepository, practice_id: str) -> None:
    question = Question(
        question_id=f"q_{practice_id}",
        video_id="v1",
        question_type=QuestionType.ESSAY,
        content={"stem": "什么是过拟合？"},
        reference_answer={"points": ["训练误差低，泛化误差高"]},
    )
    repo.save_questions(practice_id=practice_id, questions=[question])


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
    assert repo.count_today(student_id="stu_1", session_type=SessionType.PRACTICE) == 0
    _save_test_question(repo, "pr_1")
    assert repo.count_today(student_id="stu_1", session_type=SessionType.PRACTICE) == 1
    assert repo.count_today(student_id="stu_1", session_type=SessionType.CHAPTER_EXAM) == 0


def test_count_today_splits_at_midnight_cn(repo: PracticeRepository) -> None:
    """库内时间已是北京时间，自然日边界是 00:00（FR-040 :656）。"""
    repo.create_session(
        practice_id="pr_before",
        student_id="stu_tz",
        session_type=SessionType.PRACTICE,
        course_id=None,
        course_title=None,
        chapter_id=None,
        video_ids=["v1"],
        started_at=datetime(2026, 12, 11, 23, 59, 59),
    )
    repo.create_session(
        practice_id="pr_after",
        student_id="stu_tz",
        session_type=SessionType.PRACTICE,
        course_id=None,
        course_title=None,
        chapter_id=None,
        video_ids=["v1"],
        started_at=datetime(2026, 12, 12, 0, 0, 0),
    )
    _save_test_question(repo, "pr_before")
    _save_test_question(repo, "pr_after")
    day_11 = datetime(2026, 12, 11, 12, 0, 0)
    day_12 = datetime(2026, 12, 12, 12, 0, 0)
    assert repo.count_today(student_id="stu_tz", session_type=SessionType.PRACTICE, now=day_11) == 1
    assert repo.count_today(student_id="stu_tz", session_type=SessionType.PRACTICE, now=day_12) == 1
    # 再过一天归零，限额自然重置
    day_13 = datetime(2026, 12, 13, 12, 0, 0)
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
        _save_test_question(repo, f"pr_mix_{index}")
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
    _save_test_question(repo, "pr_other")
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


def test_grader_exception_scores_zero_without_blocking(repo: PracticeRepository) -> None:
    """最后防线：某一题判分抛异常时按 0 分处理，不影响其他题与满分口径。"""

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
    # 不再有转人工：满分恒等于题目数，异常题按 0 分计入
    assert result["full_score"] == float(len(questions))
    assert result["correct_count"] == len(questions) - 1
    assert result["total_score"] == float(len(questions) - 1)


def test_save_answers_is_idempotent(repo: PracticeRepository, session: Session) -> None:
    """重复提交（前端超时重试）不应产生两条同一题作答。"""
    repo.create_session(
        practice_id="pr_idem",
        student_id="stu_1",
        session_type=SessionType.PRACTICE,
        course_id=None,
        course_title=None,
        chapter_id=None,
        video_ids=["v1"],
    )
    results = [
        GradeResult(question_id="q_idem", is_correct=True, score=1.0, feedback="正确")
    ]
    for _ in range(2):
        repo.save_answers(
            practice_id="pr_idem",
            student_id="stu_1",
            answers=results,
            answer_contents={"q_idem": [0]},
            manual_ids=[],
        )
    count = session.scalar(
        select(func.count())
        .select_from(PracticeAnswer)
        .where(PracticeAnswer.practice_id == "pr_idem")
    )
    assert count == 1


def test_sanitizer_is_used_before_generation(repo: PracticeRepository) -> None:
    """挂了改写器时，出题 Prompt 里应该是改写后的课件。"""

    class _RewritingSanitizer:
        def sanitize(self, *, text: str) -> str:
            return text + "\n\n【已校对：过拟合指训练集好测试集差】"

    graph = _graph(repo, questions=[_indefinite_item()], sanitizer=_RewritingSanitizer())
    graph.invoke_generate(
        {
            "student_id": "stu_1",
            "session_type": SessionType.PRACTICE,
            "video_ids": ["v1"],
        },
        thread_id="pr_sanitize",
    )
    prompt = graph._generator._llm.calls[0].prompt  # noqa: SLF001 验证改写内容进入 Prompt
    assert "已校对" in prompt


def test_sanitizer_is_optional(repo: PracticeRepository) -> None:
    """不传改写器时流程照常（默认关闭也能出题）。"""
    graph = _graph(repo, questions=[_indefinite_item()])
    out = graph.invoke_generate(
        {
            "student_id": "stu_1",
            "session_type": SessionType.PRACTICE,
            "video_ids": ["v1"],
        },
        thread_id="pr_no_sanitize",
    )
    assert out["__interrupt__"][0].value["questions"]


def test_daily_limit_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """未配置时保持 FR-040 口径：练习 2 次 / 考试 1 次。"""
    monkeypatch.delenv("PRACTICE_DAILY_LIMIT", raising=False)
    monkeypatch.delenv("EXAM_DAILY_LIMIT", raising=False)
    assert _daily_limit(SessionType.PRACTICE) == 2
    assert _daily_limit(SessionType.CHAPTER_EXAM) == 1


def test_daily_limit_is_configurable(monkeypatch: pytest.MonkeyPatch) -> None:
    """联调期可用环境变量放宽限额。"""
    monkeypatch.setenv("PRACTICE_DAILY_LIMIT", "5")
    monkeypatch.setenv("EXAM_DAILY_LIMIT", "3")
    assert _daily_limit(SessionType.PRACTICE) == 5
    assert _daily_limit(SessionType.CHAPTER_EXAM) == 3


@pytest.mark.parametrize("raw", ["abc", "0", "-1", " "])
def test_daily_limit_falls_back_on_invalid(
    monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    """非法或非正数回退默认值，避免误配把练习彻底禁用。"""
    monkeypatch.setenv("PRACTICE_DAILY_LIMIT", raw)
    assert _daily_limit(SessionType.PRACTICE) == 2


def test_grade_rejected_while_grading(repo: PracticeRepository) -> None:
    """同一会话判分进行中时，重复提交直接 409，不重复烧 LLM。"""
    graph = _graph(repo, questions=[_indefinite_item()])
    out = graph.invoke_generate(
        {
            "student_id": "stu_1",
            "session_type": SessionType.PRACTICE,
            "video_ids": ["v1"],
        },
        thread_id="pr_lock",
    )
    practice_id = out["__interrupt__"][0].value["practiceId"]
    lock = _lock_for(practice_id)
    with lock:
        with pytest.raises(ConflictError):
            graph.invoke_grade(thread_id=practice_id, answers=[])


# ---------------------------------------------------------------- 决策 D-25：复用旧卷口径


def _save_indefinite(repo: PracticeRepository, practice_id: str, question_id: str) -> None:
    repo.save_questions(
        practice_id=practice_id,
        questions=[
            Question(
                question_id=question_id,
                video_id="v1",
                question_type=QuestionType.INDEFINITE,
                content={
                    "stem": "下列哪个是监督学习？",
                    "options": [
                        {"label": "A", "text": "分类"},
                        {"label": "B", "text": "聚类"},
                    ],
                },
                reference_answer={"answer": [0]},
            )
        ],
    )


def test_count_today_new_and_reused_rules(repo: PracticeRepository) -> None:
    """新出题按 started_at；复用旧卷仅提交成功按 submitted_at；空卷不计。"""
    day = datetime(2026, 12, 12, 12, 0, 0)
    yesterday = datetime(2026, 12, 11, 12, 0, 0)
    common = dict(
        student_id="stu_rules",
        session_type=SessionType.PRACTICE,
        course_id=None,
        course_title=None,
        chapter_id=None,
        video_ids=["v1"],
    )
    # 新出题：昨天发起不计今天，今天发起计今天
    repo.create_session(practice_id="pr_new_y", started_at=yesterday, **common)
    _save_test_question(repo, "pr_new_y")
    repo.create_session(practice_id="pr_new_t", started_at=day, **common)
    _save_test_question(repo, "pr_new_t")
    # 复用旧卷：未提交不计；今天提交计今天；昨天提交不计今天
    repo.create_session(
        practice_id="pr_reused_open", started_at=day, reused_from="pr_new_y", **common
    )
    _save_test_question(repo, "pr_reused_open")
    repo.create_session(
        practice_id="pr_reused_done", started_at=yesterday, reused_from="pr_new_y", **common
    )
    _save_test_question(repo, "pr_reused_done")
    repo.submit_session(
        practice_id="pr_reused_done", total_score=1.0, full_score=1.0, submitted_at=day
    )
    repo.create_session(
        practice_id="pr_reused_y", started_at=yesterday, reused_from="pr_new_y", **common
    )
    _save_test_question(repo, "pr_reused_y")
    repo.submit_session(
        practice_id="pr_reused_y", total_score=1.0, full_score=1.0, submitted_at=yesterday
    )
    # 空卷（无题目）即使提交也不计
    repo.create_session(
        practice_id="pr_reused_noq", started_at=day, reused_from="pr_new_y", **common
    )
    repo.submit_session(
        practice_id="pr_reused_noq", total_score=0.0, full_score=0.0, submitted_at=day
    )

    assert repo.count_today(
        student_id="stu_rules", session_type=SessionType.PRACTICE, now=day
    ) == 2
    # 已归档的复用提交仍计入当天（当天做题次数不会因再次练习被洗掉）
    assert repo.archive_session(practice_id="pr_reused_done", archived_at=day)
    assert repo.count_today(
        student_id="stu_rules", session_type=SessionType.PRACTICE, now=day
    ) == 2
    # 次日归零
    assert repo.count_today(
        student_id="stu_rules",
        session_type=SessionType.PRACTICE,
        now=datetime(2026, 12, 13, 12, 0, 0),
    ) == 0


def test_grade_existing_for_reused_session_without_checkpoint(
    repo: PracticeRepository,
) -> None:
    """复用旧卷的新会话没有 checkpoint，直接从 collect_answers 判分。"""
    repo.create_session(
        practice_id="pr_reused_grade",
        student_id="stu_reused",
        session_type=SessionType.PRACTICE,
        course_id="c1",
        course_title="课程",
        chapter_id=None,
        video_ids=["v1"],
        reused_from="pr_source",
    )
    _save_indefinite(repo, "pr_reused_grade", "q_reused_1")
    graph = _graph(repo, questions=[_indefinite_item()])
    result = graph.invoke_grade(
        thread_id="pr_reused_grade",
        answers=[{"questionId": "q_reused_1", "answer": [0]}],
    )
    assert result["stage"] == "done"
    assert result["correct_count"] == 1
    assert result["total_score"] == 1.0
    record = repo.get_session(practice_id="pr_reused_grade")
    assert record is not None
    assert record.status == PracticeStatus.SUBMITTED.value


def test_grade_existing_checks_daily_limit_before_grading(
    repo: PracticeRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    """复用会话提交前在锁内再校验当日额度，超限不判分、不写答案。"""

    class _CountingGrader:
        def __init__(self) -> None:
            self.calls = 0

        def grade(self, *, question: Question, answer: Any) -> GradeResult:
            self.calls += 1
            return GradeResult(
                question_id=question.question_id, is_correct=True, score=1.0, feedback="正确"
            )

    grader = _CountingGrader()
    repo.create_session(
        practice_id="pr_reused_limit",
        student_id="stu_limit_reused",
        session_type=SessionType.PRACTICE,
        course_id=None,
        course_title=None,
        chapter_id=None,
        video_ids=["v1"],
        reused_from="pr_source",
    )
    _save_indefinite(repo, "pr_reused_limit", "q_reused_limit")
    # 当天已有一次新出题（限额设为 1）
    repo.create_session(
        practice_id="pr_new_limit",
        student_id="stu_limit_reused",
        session_type=SessionType.PRACTICE,
        course_id=None,
        course_title=None,
        chapter_id=None,
        video_ids=["v1"],
    )
    _save_indefinite(repo, "pr_new_limit", "q_new_limit")
    monkeypatch.setenv("PRACTICE_DAILY_LIMIT", "1")
    graph = _graph(repo, questions=[_indefinite_item()], grader=grader)
    with pytest.raises(DailyLimitExceededError):
        graph.invoke_grade(
            thread_id="pr_reused_limit",
            answers=[{"questionId": "q_reused_limit", "answer": [0]}],
        )
    assert grader.calls == 0
    record = repo.get_session(practice_id="pr_reused_limit")
    assert record is not None
    assert record.status == PracticeStatus.IN_PROGRESS.value
    assert repo.get_answers(practice_id="pr_reused_limit") == []


def test_grade_existing_rejected_while_student_has_grade_lock(
    repo: PracticeRepository,
) -> None:
    """同一学员同时只允许一个复用会话判分（防并发绕过限额）。"""
    repo.create_session(
        practice_id="pr_reused_lock_student",
        student_id="stu_grade_lock",
        session_type=SessionType.PRACTICE,
        course_id=None,
        course_title=None,
        chapter_id=None,
        video_ids=["v1"],
        reused_from="pr_source",
    )
    _save_indefinite(repo, "pr_reused_lock_student", "q_reused_lock_student")
    graph = _graph(repo, questions=[_indefinite_item()])
    lock = _student_lock_for("stu_grade_lock")
    with lock:
        with pytest.raises(ConflictError):
            graph.invoke_grade(
                thread_id="pr_reused_lock_student",
                answers=[{"questionId": "q_reused_lock_student", "answer": [0]}],
            )
    record = repo.get_session(practice_id="pr_reused_lock_student")
    assert record is not None
    assert record.status == PracticeStatus.IN_PROGRESS.value


# ---------------------------------------------------------------- 决策 D-26：后台出题


def test_graph_generate_marks_session_ready_with_warnings(repo: PracticeRepository) -> None:
    """旧直接调用路径也写 generation_state=ready 并保留跳过的视频警告。"""
    graph = _graph(repo, questions=[_indefinite_item()])
    out = graph.invoke_generate(
        {
            "student_id": "stu_ready_state",
            "session_type": SessionType.PRACTICE,
            "video_ids": ["v1", "missing"],
        },
        thread_id="pr_ready_state",
    )
    assert out["__interrupt__"][0].value["questions"]
    record = repo.get_session(practice_id="pr_ready_state")
    assert record is not None
    assert record.generation_state == "ready"
    assert record.generation_warnings == [
        {
            "videoId": "missing",
            "code": "VIDEO_CONTENT_MISSING",
            "message": "该视频暂无讲解内容，已跳过",
        }
    ]


def test_prepared_generation_skips_quota_and_marks_ready(
    repo: PracticeRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    """接口层预占的 generating 会话已计入次数，后台任务不再重复校验限额。"""
    monkeypatch.setenv("PRACTICE_DAILY_LIMIT", "1")
    repo.create_session(
        practice_id="pr_prepared",
        student_id="stu_prepared",
        session_type=SessionType.PRACTICE,
        course_id="c1",
        course_title="课程",
        chapter_id=None,
        video_ids=["v1"],
        generation_state="generating",
    )
    repo.commit()
    assert repo.count_today(student_id="stu_prepared", session_type=SessionType.PRACTICE) == 1
    graph = _graph(repo, questions=[_indefinite_item()])
    out = graph.invoke_generate(
        {
            "student_id": "stu_prepared",
            "session_type": SessionType.PRACTICE,
            "video_ids": ["v1"],
            "session_prepared": True,
        },
        thread_id="pr_prepared",
    )
    assert out["__interrupt__"][0].value["questions"]
    record = repo.get_session(practice_id="pr_prepared")
    assert record is not None
    assert record.generation_state == "ready"
    assert repo.get_questions(practice_id="pr_prepared")


def test_generation_state_repository_helpers(
    repo: PracticeRepository, session: Session
) -> None:
    """预占、状态更新、生成中查询、重启恢复与历史过滤口径。"""
    common = dict(
        student_id="stu_gen_repo",
        session_type=SessionType.PRACTICE,
        course_id=None,
        course_title="课程",
        chapter_id=None,
        video_ids=["v1"],
    )
    repo.create_session(
        practice_id="pr_gen_repo",
        generation_state="generating",
        generation_warnings=[{"videoId": "v1", "code": "X", "message": "提示"}],
        **common,
    )
    repo.commit()
    found = repo.find_generating_session(
        student_id="stu_gen_repo", session_type=SessionType.PRACTICE
    )
    assert found is not None
    assert found.practice_id == "pr_gen_repo"
    assert found.generation_warnings == [{"videoId": "v1", "code": "X", "message": "提示"}]
    assert repo.count_today(student_id="stu_gen_repo", session_type=SessionType.PRACTICE) == 1

    repo.update_generation_state(practice_id="pr_gen_repo", state="failed", error="出题失败")
    repo.commit()
    record = repo.get_session(practice_id="pr_gen_repo")
    assert record is not None
    assert record.generation_state == "failed"
    assert record.generation_error == "出题失败"
    assert (
        repo.find_generating_session(
            student_id="stu_gen_repo", session_type=SessionType.PRACTICE
        )
        is None
    )
    assert repo.count_today(student_id="stu_gen_repo", session_type=SessionType.PRACTICE) == 0

    repo.create_session(practice_id="pr_gen_stale", generation_state="generating", **common)
    # 旧孤儿 in_progress（无 generation_state）不应出现在历史里
    repo.create_session(practice_id="pr_orphan", **common)
    repo.commit()
    assert repo.fail_stale_generations(error="服务重启") == 1
    repo.commit()
    session.expire_all()
    stale = repo.get_session(practice_id="pr_gen_stale")
    assert stale is not None
    assert stale.generation_state == "failed"
    assert stale.generation_error == "服务重启"
    assert (
        repo.find_generating_session(
            student_id="stu_gen_repo", session_type=SessionType.PRACTICE
        )
        is None
    )
    history_ids = [
        item.practice_id
        for item in repo.list_history_sessions(
            student_id="stu_gen_repo", session_type=SessionType.PRACTICE
        )
    ]
    assert "pr_gen_repo" in history_ids
    assert "pr_gen_stale" in history_ids
    assert "pr_orphan" not in history_ids
