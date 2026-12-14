"""学情分析 application 层单测（LA-06 ~ LA-08 + 并发归因故障隔离，注入 Fake 端口）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from contexts.learning_analytics.application.service import LearningAnalyticsService
from contexts.learning_analytics.domain.models import (
    AnalyticsChatContext,
    AnswerRecord,
    ChapterDiagnosisEvidence,
    ChatTurn,
    StudentLearningData,
    VideoCatalogItem,
    VideoProgressRecord,
    WeakPointCandidate,
)
from contexts.learning_analytics.domain.ports import (
    AdviceGeneratorPort,
    AnalyticsChatPort,
    AnalyticsRepositoryPort,
    ConversationMemoryPort,
)
from shared.common.enums import QuestionType, SessionType
from shared.common.exception import LLMUnavailableError


@dataclass
class FakeAnalyticsRepository:
    data: StudentLearningData
    calls: list[str] = field(default_factory=list)

    def get_student_learning_data(self, student_id: str) -> StudentLearningData:
        self.calls.append(student_id)
        return self.data


@dataclass
class FakeAdviceGenerator:
    responses: dict[str, str] = field(default_factory=dict)
    errors_by_chapter: dict[str, Exception] = field(default_factory=dict)
    error: Exception | None = None
    calls: list[tuple[WeakPointCandidate, ChapterDiagnosisEvidence | None]] = field(
        default_factory=list
    )

    def generate_weak_point_advice(
        self,
        candidate: WeakPointCandidate,
        *,
        evidence: ChapterDiagnosisEvidence | None = None,
    ) -> str:
        self.calls.append((candidate, evidence))
        if self.error is not None:
            raise self.error
        if candidate.chapter_id in self.errors_by_chapter:
            raise self.errors_by_chapter[candidate.chapter_id]
        return self.responses.get(candidate.chapter_id, "")


def _sample_data() -> StudentLearningData:
    return StudentLearningData(
        student_id="stu_1001",
        progress_records=(
            VideoProgressRecord("course_001", "vid_01", "chap_001", datetime(2026, 12, 8, 12, 0)),
            VideoProgressRecord("course_001", "vid_02", "chap_001", datetime(2026, 12, 9, 1, 0)),
        ),
        purchased_course_total_videos=3,
        answer_records=(
            AnswerRecord(
                answer_id="a1",
                question_id="q1",
                question_type=QuestionType.INDEFINITE,
                is_correct=False,
                score=0.0,
                answered_at=datetime(2026, 12, 8, 10, 0),
                video_chapter_id="chap_001",
                question_stem="监督学习概念",
                feedback="概念混淆",
            ),
            AnswerRecord(
                answer_id="a2",
                question_id="q2",
                question_type=QuestionType.ESSAY,
                is_correct=False,
                score=2.5,
                answered_at=datetime(2026, 12, 9, 2, 0),
                video_chapter_id=None,
                session_chapter_id="chap_001",
                question_stem="简述过拟合",
                feedback="缺少正则化要点",
            ),
            AnswerRecord(
                answer_id="a3",
                question_id="q3",
                question_type=QuestionType.SCENARIO,
                is_correct=True,
                score=4.5,
                answered_at=datetime(2026, 12, 9, 2, 0),
                video_chapter_id="chap_002",
            ),
        ),
        chapter_titles={
            "chap_001": "第 1 章 机器学习基础",
            "chap_002": "第 2 章 特征工程",
        },
        course_videos=(
            VideoCatalogItem("vid_01", "chap_001", "course_001", "1.1 概述", sort_order=1),
            VideoCatalogItem("vid_02", "chap_001", "course_001", "1.2 过拟合", sort_order=2),
            VideoCatalogItem("vid_03", "chap_002", "course_001", "2.1 缩放", sort_order=3),
        ),
    )


def test_fake_ports_satisfy_domain_protocols() -> None:
    repo = FakeAnalyticsRepository(data=StudentLearningData(student_id="stu_1"))
    advice = FakeAdviceGenerator()
    assert isinstance(repo, AnalyticsRepositoryPort)
    assert isinstance(advice, AdviceGeneratorPort)


def test_get_profile_returns_six_fields_and_latest_activity() -> None:
    repo = FakeAnalyticsRepository(data=_sample_data())
    service = LearningAnalyticsService(repo, FakeAdviceGenerator())

    profile = service.get_profile("stu_1001")
    assert profile.purchased_course_count == 1
    assert profile.completed_video_count == 2
    assert profile.total_video_count == 3
    assert profile.overall_accuracy == round(1 / 3, 4)
    assert profile.subjective_avg_score == 70.0
    assert profile.last_active_at == datetime(2026, 12, 9, 2, 0)


def test_get_profile_with_no_data_returns_null_stats() -> None:
    repo = FakeAnalyticsRepository(data=StudentLearningData(student_id="stu_empty"))
    service = LearningAnalyticsService(repo, FakeAdviceGenerator())

    profile = service.get_profile("stu_empty")
    assert profile.purchased_course_count == 0
    assert profile.completed_video_count == 0
    assert profile.total_video_count == 0
    assert profile.overall_accuracy is None
    assert profile.subjective_avg_score is None
    assert profile.last_active_at is None


def test_get_trend_returns_sorted_points() -> None:
    repo = FakeAnalyticsRepository(data=_sample_data())
    service = LearningAnalyticsService(repo, FakeAdviceGenerator())

    trend = service.get_trend("stu_1001")
    assert [(t.date, t.chapter_id, t.accuracy) for t in trend] == [
        ("2026-12-08", "chap_001", 0.0),
        ("2026-12-09", "chap_001", 0.0),
        ("2026-12-09", "chap_002", 1.0),
    ]


def test_get_weak_points_passes_rich_evidence_to_advice_generator() -> None:
    repo = FakeAnalyticsRepository(data=_sample_data())
    advice_gen = FakeAdviceGenerator(
        responses={"chap_001": "  概念与过拟合辨析薄弱，建议重看 1.2 节视频并重做论述题  "}
    )
    service = LearningAnalyticsService(repo, advice_gen)

    weak_points = service.get_weak_points("stu_1001")
    assert len(weak_points) == 1
    assert weak_points[0].chapter_id == "chap_001"
    assert weak_points[0].advice == "概念与过拟合辨析薄弱，建议重看 1.2 节视频并重做论述题"
    assert len(advice_gen.calls) == 1
    _, evidence = advice_gen.calls[0]
    assert evidence is not None
    assert len(evidence.wrong_answers) == 2
    assert evidence.wrong_type_counts == {"essay": 1, "indefinite": 1}


def test_parallel_diagnosis_isolates_single_chapter_failure_and_preserves_order() -> None:
    data = StudentLearningData(
        student_id="stu_multi",
        answer_records=(
            AnswerRecord(
                "a1", "q1", QuestionType.INDEFINITE, False, 0.0, datetime(2026, 12, 9, 1), "c1"
            ),
            AnswerRecord(
                "a2", "q2", QuestionType.INDEFINITE, False, 0.0, datetime(2026, 12, 9, 1), "c2"
            ),
            AnswerRecord(
                "a3", "q3", QuestionType.INDEFINITE, True, 1.0, datetime(2026, 12, 9, 2), "c2"
            ),
        ),
        chapter_titles={"c1": "第 1 章", "c2": "第 2 章"},
    )
    advice_gen = FakeAdviceGenerator(
        responses={"c1": "第 1 章精准归因"},
        errors_by_chapter={"c2": LLMUnavailableError("第 2 章超时")},
    )
    service = LearningAnalyticsService(
        FakeAnalyticsRepository(data=data),
        advice_gen,
        max_diagnosis_workers=3,
    )

    weak_points = service.get_weak_points("stu_multi")
    assert [w.chapter_id for w in weak_points] == ["c1", "c2"]
    assert weak_points[0].advice == "第 1 章精准归因"
    assert weak_points[1].advice == "章节「第 2 章」正确率 50%，建议回看对应视频并加强练习"


def test_get_weak_points_falls_back_on_llm_error_and_blank() -> None:
    repo = FakeAnalyticsRepository(data=_sample_data())

    service_err = LearningAnalyticsService(
        repo, FakeAdviceGenerator(error=LLMUnavailableError("服务超时"))
    )
    weak_err = service_err.get_weak_points("stu_1001")
    assert weak_err[0].advice == (
        "章节「第 1 章 机器学习基础」正确率 0%，建议回看对应视频并加强练习"
    )

    service_blank = LearningAnalyticsService(
        repo, FakeAdviceGenerator(responses={"chap_001": "  "})
    )
    weak_blank = service_blank.get_weak_points("stu_1001")
    assert weak_blank[0].advice == (
        "章节「第 1 章 机器学习基础」正确率 0%，建议回看对应视频并加强练习"
    )


def test_get_student_analytics_reads_repository_only_once() -> None:
    repo = FakeAnalyticsRepository(data=_sample_data())
    advice_gen = FakeAdviceGenerator(responses={"chap_001": "针对性建议"})
    service = LearningAnalyticsService(repo, advice_gen)

    result = service.get_student_analytics("stu_1001")
    assert repo.calls == ["stu_1001"]
    assert result.student_id == "stu_1001"
    assert result.weak_points[0].advice == "针对性建议"
    assert result.breakdown is not None
    assert result.breakdown.overall.trend == result.trend
    assert result.breakdown.overall.weak_points == result.weak_points


def test_get_student_analytics_splits_practice_exam_without_extra_llm_calls() -> None:
    data = StudentLearningData(
        student_id="stu_mix",
        answer_records=(
            AnswerRecord(
                answer_id="p1",
                question_id="q1",
                question_type=QuestionType.INDEFINITE,
                is_correct=False,
                score=0.0,
                answered_at=datetime(2026, 12, 8, 10, 0, 0),
                video_chapter_id="chap_001",
                session_type=SessionType.PRACTICE,
            ),
            AnswerRecord(
                answer_id="e1",
                question_id="q2",
                question_type=QuestionType.INDEFINITE,
                is_correct=True,
                score=1.0,
                answered_at=datetime(2026, 12, 9, 10, 0, 0),
                session_chapter_id="chap_001",
                session_type=SessionType.CHAPTER_EXAM,
            ),
            AnswerRecord(
                answer_id="e2",
                question_id="q3",
                question_type=QuestionType.INDEFINITE,
                is_correct=False,
                score=0.0,
                answered_at=datetime(2026, 12, 9, 10, 5, 0),
                session_chapter_id="chap_002",
                session_type=SessionType.CHAPTER_EXAM,
            ),
        ),
        chapter_titles={"chap_001": "第 1 章", "chap_002": "第 2 章"},
    )
    repo = FakeAnalyticsRepository(data=data)
    advice_gen = FakeAdviceGenerator(
        responses={"chap_001": "第1章LLM归因", "chap_002": "第2章LLM归因"}
    )
    service = LearningAnalyticsService(repo, advice_gen)

    result = service.get_student_analytics("stu_mix")
    assert result.profile.practice_accuracy == 0.0
    assert result.profile.exam_accuracy == 0.5
    assert result.profile.overall_accuracy == round(1 / 3, 4)
    assert result.breakdown is not None
    assert result.breakdown.practice.answered_count == 1
    assert result.breakdown.practice.weak_points[0].advice == "第1章LLM归因"
    assert result.breakdown.exam.answered_count == 2
    assert result.breakdown.exam.weak_points[0].advice == "第2章LLM归因"
    # 仅针对 overall 的 2 个薄弱章节调用 LLM，不重复为 practice/exam 调 LLM
    assert len(advice_gen.calls) == 2


@dataclass
class FakeChatAgent:
    response: str = ""
    error: Exception | None = None
    calls: list[AnalyticsChatContext] = field(default_factory=list)

    def reply(self, context: AnalyticsChatContext) -> str:
        self.calls.append(context)
        if self.error is not None:
            raise self.error
        return self.response


@dataclass
class FakeMemory:
    store: dict[str, list[ChatTurn]] = field(default_factory=dict)

    def get_history(self, conversation_id: str, *, limit: int = 10) -> list[ChatTurn]:
        return list(self.store.get(conversation_id, []))[-limit:]

    def append_turn(
        self,
        conversation_id: str,
        *,
        user_message: str,
        assistant_reply: str,
    ) -> None:
        self.store.setdefault(conversation_id, []).extend(
            [
                ChatTurn(role="user", content=user_message),
                ChatTurn(role="assistant", content=assistant_reply),
            ]
        )


def test_chat_with_agent_records_memory_and_supports_include_analytics() -> None:
    repo = FakeAnalyticsRepository(data=_sample_data())
    chat_agent = FakeChatAgent(response="  先巩固第 1 章再继续第 2 章视频  ")
    memory = FakeMemory()
    assert isinstance(chat_agent, AnalyticsChatPort)
    assert isinstance(memory, ConversationMemoryPort)

    service = LearningAnalyticsService(
        repo,
        FakeAdviceGenerator(responses={"chap_001": "概念易错"}),
        chat_agent=chat_agent,
        chat_memory=memory,
    )

    first = service.chat_with_agent(
        "stu_1001",
        message="帮我安排复习优先级",
        conversation_id="conv_1",
        include_analytics=True,
    )
    assert first.reply == "先巩固第 1 章再继续第 2 章视频"
    assert first.generated_by == "agent"
    assert first.conversation_id == "conv_1"
    assert first.analytics is not None
    assert len(first.quick_questions) == 3

    # 第二轮追问能看到第一轮历史
    second = service.chat_with_agent("stu_1001", message="具体看哪个视频", conversation_id="conv_1")
    assert second.analytics is None
    assert len(chat_agent.calls[1].history) == 2
    assert chat_agent.calls[1].history[0].content == "帮我安排复习优先级"


def test_chat_with_agent_falls_back_when_agent_missing_fails_or_blank() -> None:
    repo = FakeAnalyticsRepository(data=_sample_data())

    r_none = LearningAnalyticsService(repo, FakeAdviceGenerator()).chat_with_agent("stu_1001")
    assert r_none.generated_by == "fallback"
    assert "第 1 章 机器学习基础" in r_none.reply

    r_err = LearningAnalyticsService(
        repo,
        FakeAdviceGenerator(),
        chat_agent=FakeChatAgent(error=LLMUnavailableError("超时")),
    ).chat_with_agent("stu_1001", message="薄弱项怎么补强")
    assert r_err.generated_by == "fallback"
    assert "第 1 章 机器学习基础" in r_err.reply

    r_blank = LearningAnalyticsService(
        repo,
        FakeAdviceGenerator(),
        chat_agent=FakeChatAgent(response="   "),
    ).chat_with_agent("stu_1001")
    assert r_blank.generated_by == "fallback"
