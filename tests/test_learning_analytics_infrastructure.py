"""学情分析 infrastructure 层单测（LA-09 只读仓储 + 缓存 + 薄弱点归因诊断 Agent）。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

from contexts.learning_analytics.domain.models import (
    AnalyticsChatContext,
    ChapterDiagnosisEvidence,
    ChatTurn,
    StudentAnalytics,
    StudentProfile,
    TrendPoint,
    VideoCatalogItem,
    WeakPoint,
    WeakPointCandidate,
    WrongAnswerEvidence,
)
from contexts.learning_analytics.domain.ports import (
    AdviceGeneratorPort,
    AnalyticsChatPort,
    AnalyticsRepositoryPort,
    ConversationMemoryPort,
)
from contexts.learning_analytics.infrastructure.cache import FingerprintCache
from contexts.learning_analytics.infrastructure.chat_agent import LearningAnalyticsChatAgent
from contexts.learning_analytics.infrastructure.diagnosis_agent import WeakPointDiagnosisAgent
from contexts.learning_analytics.infrastructure.llm_advice_adapter import LLMAdviceAdapter
from contexts.learning_analytics.infrastructure.memory_adapter import SharedMemoryAdapter
from contexts.learning_analytics.infrastructure.repository import SqlAlchemyAnalyticsRepository
from shared.common.enums import PracticeStatus, QuestionType, SessionType
from shared.common.util.json_util import JsonParseError
from shared.infrastructure.db.models import (
    Chapter,
    Course,
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    StudentVideoProgress,
    Video,
)
from shared.infrastructure.llm.fake_adapter import FakeLLMAdapter
from shared.infrastructure.memory import InMemoryMemory


def _seed_analytics_fixture(session: Session) -> None:
    """构造覆盖练习题、章节考试题、无归属题、多课程与多学生的测试数据。"""
    session.add_all(
        [
            Course(course_id="course_001", title="机器学习入门", subject_level1="人工智能"),
            Course(course_id="course_002", title="深度学习进阶", subject_level1="人工智能"),
            Chapter(chapter_id="chap_001", course_id="course_001", title="第 1 章 机器学习基础"),
            Chapter(chapter_id="chap_002", course_id="course_001", title="第 2 章 特征工程"),
            Chapter(chapter_id="chap_003", course_id="course_002", title="第 1 章 神经网络"),
            Video(
                video_id="vid_01", chapter_id="chap_001", course_id="course_001", title="1.1 概述"
            ),
            Video(
                video_id="vid_02", chapter_id="chap_001", course_id="course_001", title="1.2 过拟合"
            ),
            Video(
                video_id="vid_03", chapter_id="chap_002", course_id="course_001", title="2.1 缩放"
            ),
            Video(
                video_id="vid_04", chapter_id="chap_003", course_id="course_002", title="1.1 MLP"
            ),
        ]
    )
    session.add_all(
        [
            StudentVideoProgress(
                student_id="stu_1001",
                video_id="vid_01",
                chapter_id="chap_001",
                completed_at=datetime(2026, 12, 8, 12, 0, 0),
            ),
            StudentVideoProgress(
                student_id="stu_1001",
                video_id="vid_02",
                chapter_id="chap_001",
                completed_at=None,
            ),
            StudentVideoProgress(
                student_id="stu_other",
                video_id="vid_04",
                chapter_id="chap_003",
                completed_at=datetime(2026, 12, 9, 12, 0, 0),
            ),
        ]
    )
    session.add_all(
        [
            PracticeSession(
                practice_id="pr_practice",
                student_id="stu_1001",
                course_id="course_001",
                chapter_id=None,
                video_ids=["vid_01"],
                session_type=SessionType.PRACTICE,
                status=PracticeStatus.SUBMITTED,
            ),
            PracticeSession(
                practice_id="pr_exam",
                student_id="stu_1001",
                course_id="course_001",
                chapter_id="chap_002",
                video_ids=["vid_03"],
                session_type=SessionType.CHAPTER_EXAM,
                status=PracticeStatus.SUBMITTED,
            ),
            PracticeSession(
                practice_id="pr_orphan",
                student_id="stu_1001",
                course_id=None,
                chapter_id=None,
                video_ids=[],
                session_type=SessionType.PRACTICE,
                status=PracticeStatus.SUBMITTED,
            ),
        ]
    )
    session.add_all(
        [
            PracticeQuestion(
                question_id="q_vid",
                practice_id="pr_practice",
                video_id="vid_01",
                question_type=QuestionType.INDEFINITE,
                content={"stem": "题1"},
                reference_answer={"answer": [0]},
            ),
            PracticeQuestion(
                question_id="q_exam",
                practice_id="pr_exam",
                video_id=None,
                question_type=QuestionType.ESSAY,
                content={"stem": "题2"},
                reference_answer={"points": ["要点1"]},
            ),
            PracticeQuestion(
                question_id="q_orphan",
                practice_id="pr_orphan",
                video_id=None,
                question_type=QuestionType.CODE,
                content={},
                reference_answer={"answers": ["x"]},
            ),
        ]
    )
    session.add_all(
        [
            PracticeAnswer(
                answer_id="a_vid",
                practice_id="pr_practice",
                question_id="q_vid",
                student_id="stu_1001",
                answer_content=[0],
                is_correct=True,
                score=Decimal("1.00"),
                feedback="正确",
                answered_at=datetime(2026, 12, 8, 13, 0, 0),
            ),
            PracticeAnswer(
                answer_id="a_exam",
                practice_id="pr_exam",
                question_id="q_exam",
                student_id="stu_1001",
                answer_content="作答",
                is_correct=False,
                score=Decimal("3.40"),
                feedback="缺少正则化对比",
                answered_at=datetime(2026, 12, 9, 2, 0, 0),
            ),
            PracticeAnswer(
                answer_id="a_orphan",
                practice_id="pr_orphan",
                question_id="q_orphan",
                student_id="stu_1001",
                answer_content=["x"],
                is_correct=True,
                score=None,
                answered_at=datetime(2026, 12, 9, 3, 0, 0),
            ),
        ]
    )
    session.commit()


# ---------------------------------------------------------------- 只读仓储测试


def test_repository_reads_all_three_chapter_cases_and_course_videos(session: Session) -> None:
    _seed_analytics_fixture(session)
    repo = SqlAlchemyAnalyticsRepository(session)
    assert isinstance(repo, AnalyticsRepositoryPort)

    data = repo.get_student_learning_data("stu_1001")
    assert data.student_id == "stu_1001"
    assert len(data.progress_records) == 2
    assert data.purchased_course_total_videos == 3
    assert [v.video_id for v in data.course_videos] == ["vid_01", "vid_02", "vid_03"]

    answers_by_id = {a.answer_id: a for a in data.answer_records}
    assert answers_by_id["a_vid"].video_chapter_id == "chap_001"
    assert answers_by_id["a_vid"].question_stem == "题1"
    assert answers_by_id["a_vid"].session_type == SessionType.PRACTICE
    assert answers_by_id["a_exam"].session_chapter_id == "chap_002"
    assert answers_by_id["a_exam"].feedback == "缺少正则化对比"
    assert answers_by_id["a_exam"].session_type == SessionType.CHAPTER_EXAM
    assert answers_by_id["a_orphan"].question_stem == ""
    assert data.chapter_titles == {
        "chap_001": "第 1 章 机器学习基础",
        "chap_002": "第 2 章 特征工程",
    }


def test_repository_keeps_archived_old_session_and_reused_session_answers(
    session: Session,
) -> None:
    """再次练习归档旧会话后，旧作答与新复用会话作答都继续被学情读取。"""
    _seed_analytics_fixture(session)
    session.add_all(
        [
            PracticeSession(
                practice_id="pr_old_archived",
                student_id="stu_1001",
                course_id="course_001",
                chapter_id="chap_001",
                video_ids=["vid_01"],
                session_type=SessionType.PRACTICE,
                status=PracticeStatus.SUBMITTED,
                archived_at=datetime(2026, 12, 10, 12, 0, 0),
            ),
            PracticeSession(
                practice_id="pr_reused_new",
                student_id="stu_1001",
                course_id="course_001",
                chapter_id="chap_001",
                video_ids=["vid_01"],
                session_type=SessionType.PRACTICE,
                status=PracticeStatus.SUBMITTED,
                reused_from="pr_old_archived",
            ),
        ]
    )
    session.add_all(
        [
            PracticeQuestion(
                question_id="q_old_archived",
                practice_id="pr_old_archived",
                video_id="vid_01",
                question_type=QuestionType.INDEFINITE,
                content={"stem": "旧会话题"},
                reference_answer={"answer": [0]},
            ),
            PracticeQuestion(
                question_id="q_reused_new",
                practice_id="pr_reused_new",
                video_id="vid_01",
                question_type=QuestionType.INDEFINITE,
                content={"stem": "复用会话题"},
                reference_answer={"answer": [0]},
            ),
        ]
    )
    session.add_all(
        [
            PracticeAnswer(
                answer_id="a_old_archived",
                practice_id="pr_old_archived",
                question_id="q_old_archived",
                student_id="stu_1001",
                answer_content=[0],
                is_correct=True,
                score=Decimal("1.00"),
                feedback="正确",
                answered_at=datetime(2026, 12, 10, 12, 5, 0),
            ),
            PracticeAnswer(
                answer_id="a_reused_new",
                practice_id="pr_reused_new",
                question_id="q_reused_new",
                student_id="stu_1001",
                answer_content=[1],
                is_correct=False,
                score=Decimal("0.00"),
                feedback="错误",
                answered_at=datetime(2026, 12, 11, 12, 5, 0),
            ),
        ]
    )
    session.commit()

    data = SqlAlchemyAnalyticsRepository(session).get_student_learning_data("stu_1001")
    answers_by_id = {a.answer_id: a for a in data.answer_records}
    assert "a_old_archived" in answers_by_id
    assert "a_reused_new" in answers_by_id
    assert answers_by_id["a_old_archived"].question_stem == "旧会话题"
    assert answers_by_id["a_old_archived"].session_chapter_id == "chap_001"
    assert answers_by_id["a_reused_new"].question_stem == "复用会话题"
    assert answers_by_id["a_reused_new"].session_chapter_id == "chap_001"


def test_repository_handles_student_with_no_records(session: Session) -> None:
    _seed_analytics_fixture(session)
    data = SqlAlchemyAnalyticsRepository(session).get_student_learning_data("stu_unknown")
    assert data.progress_records == ()
    assert data.purchased_course_total_videos == 0
    assert data.course_videos == ()
    assert data.answer_records == ()
    assert data.chapter_titles == {}


def test_repository_executes_only_select_statements(session: Session) -> None:
    _seed_analytics_fixture(session)
    executed_sql: list[str] = []

    def _capture_sql(
        _conn: object,
        _cursor: object,
        statement: str,
        _parameters: object,
        _context: object,
        _executemany: bool,
    ) -> None:
        executed_sql.append(statement.strip().upper())

    engine = session.get_bind()
    event.listen(engine, "before_cursor_execute", _capture_sql)
    try:
        SqlAlchemyAnalyticsRepository(session).get_student_learning_data("stu_1001")
    finally:
        event.remove(engine, "before_cursor_execute", _capture_sql)

    assert executed_sql
    assert all(sql.startswith("SELECT") for sql in executed_sql)


# ---------------------------------------------------------------- 状态指纹缓存测试


def test_fingerprint_cache_lru_ttl_and_clear() -> None:
    now = [100.0]
    cache: FingerprintCache[str] = FingerprintCache(
        maxsize=2, ttl_seconds=10.0, clock=lambda: now[0]
    )
    assert cache.get("missing") is None

    cache.set("k1", "v1")
    cache.set("k2", "v2")
    assert cache.get("k1") == "v1"
    cache.set("k3", "v3")
    assert cache.get("k2") is None
    assert cache.get("k1") == "v1"
    assert cache.get("k3") == "v3"

    now[0] += 11.0
    assert cache.get("k1") is None

    cache.set("k4", "v4")
    cache.clear()
    assert cache.get("k4") is None


# ---------------------------------------------------------------- 基础单轮适配器测试


def test_llm_advice_adapter_extracts_and_handles_empty_and_invalid_json() -> None:
    llm = FakeLLMAdapter(responses=['{"advice": "建议先回顾正则化推导再重做错题"}'])
    adapter = LLMAdviceAdapter(llm)
    assert isinstance(adapter, AdviceGeneratorPort)

    candidate = WeakPointCandidate("chap_001", "第 1 章 机器学习基础", 0.4, 2, 5)
    assert adapter.generate_weak_point_advice(candidate) == "建议先回顾正则化推导再重做错题"

    assert LLMAdviceAdapter(FakeLLMAdapter(default_json={})).generate_weak_point_advice(
        candidate
    ) == ""

    with pytest.raises(JsonParseError):
        LLMAdviceAdapter(FakeLLMAdapter(responses=["bad", "still bad"])).generate_weak_point_advice(
            candidate
        )


# ---------------------------------------------------------------- 薄弱点深度归因诊断 Agent


def _sample_evidence() -> ChapterDiagnosisEvidence:
    candidate = WeakPointCandidate("chap_002", "第 2 章 特征工程", 0.4, 2, 5)
    return ChapterDiagnosisEvidence(
        student_id="stu_1001",
        candidate=candidate,
        wrong_answers=(
            WrongAnswerEvidence(
                question_id="q1",
                question_type=QuestionType.ESSAY,
                stem="为什么需要特征缩放？",
                feedback="未提及梯度下降收敛速度",
                answered_at=datetime(2026, 12, 9, 2, 0),
            ),
        ),
        wrong_type_counts={"essay": 2, "indefinite": 1},
        unwatched_video_titles=("2.2 缺失值填充",),
        trend_direction="declining",
        latest_answered_at=datetime(2026, 12, 9, 2, 0),
    )


def test_diagnosis_agent_supports_tool_call_then_final_and_caches_result() -> None:
    llm = FakeLLMAdapter(
        responses=[
            '{"action": "call_tool", "tool": "get_chapter_wrong_answers"}',
            (
                '{"action": "final", '
                '"advice": "论述题未掌握特征缩放原因，且 2.2 未看完，建议先补看再重练"}'
            ),
        ]
    )
    cache: FingerprintCache[str] = FingerprintCache()
    agent = WeakPointDiagnosisAgent(llm, cache=cache, max_steps=2)
    assert isinstance(agent, AdviceGeneratorPort)

    evidence = _sample_evidence()
    advice = agent.generate_weak_point_advice(evidence.candidate, evidence=evidence)
    assert advice == "论述题未掌握特征缩放原因，且 2.2 未看完，建议先补看再重练"
    assert llm.call_count == 2
    assert "get_chapter_wrong_answers" in llm.calls[1].prompt
    assert "为什么需要特征缩放" in llm.calls[1].prompt

    cached = agent.generate_weak_point_advice(evidence.candidate, evidence=evidence)
    assert cached == advice
    assert llm.call_count == 2


def test_diagnosis_agent_can_call_other_tools_and_handle_none_evidence() -> None:
    llm = FakeLLMAdapter(
        responses=[
            '{"action": "call_tool", "tool": "get_chapter_unwatched_videos"}',
            '{"advice": "请先学完未观看视频"}',
        ]
    )
    agent = WeakPointDiagnosisAgent(llm)
    candidate = WeakPointCandidate("chap_002", "第 2 章", 0.4, 2, 5)
    assert agent.generate_weak_point_advice(candidate, evidence=None) == "请先学完未观看视频"
    assert "unwatchedVideos" in llm.calls[1].prompt

    llm2 = FakeLLMAdapter(
        responses=[
            '{"action": "call_tool", "tool": "get_chapter_trend_summary"}',
            '{"action": "final", "advice": "走势下滑需巩固"}',
        ]
    )
    evidence = _sample_evidence()
    assert (
        WeakPointDiagnosisAgent(llm2).generate_weak_point_advice(
            evidence.candidate, evidence=evidence
        )
        == "走势下滑需巩固"
    )
    assert "declining" in llm2.calls[1].prompt

    llm3 = FakeLLMAdapter(
        responses=[
            '{"action": "call_tool", "tool": "get_chapter_wrong_answers"}',
            '{"action": "final", "advice": "无证据也可结束"}',
        ]
    )
    assert WeakPointDiagnosisAgent(llm3).generate_weak_point_advice(candidate) == "无证据也可结束"


def test_diagnosis_agent_guardrails_on_unknown_tool_non_dict_or_empty() -> None:
    candidate = WeakPointCandidate("chap_002", "第 2 章", 0.4, 2, 5)
    llm_unknown = FakeLLMAdapter(responses=['{"action": "call_tool", "tool": "hack_db"}'])
    assert WeakPointDiagnosisAgent(llm_unknown).generate_weak_point_advice(candidate) == ""

    assert WeakPointDiagnosisAgent(FakeLLMAdapter(default_json={})).generate_weak_point_advice(
        candidate
    ) == ""

    assert (
        WeakPointDiagnosisAgent(FakeLLMAdapter(responses=["[1, 2, 3]"])).generate_weak_point_advice(
            candidate
        )
        == ""
    )


# ---------------------------------------------------------------- 对话诊断 Agent & 会话记忆适配器


def _sample_chat_context(
    *,
    message: str | None = "帮我安排本周复习优先级",
    history: tuple[ChatTurn, ...] = (),
) -> AnalyticsChatContext:
    analytics = StudentAnalytics(
        student_id="stu_1001",
        profile=StudentProfile(1, 2, 3, 0.5, 3.4, datetime(2026, 12, 9, 2, 0)),
        trend=(TrendPoint("chap_002", "第 2 章 特征工程", "2026-12-09", 0.4),),
        weak_points=(WeakPoint("chap_002", "第 2 章 特征工程", 0.4, "特征缩放易错"),),
    )
    unwatched = (VideoCatalogItem("vid_03", "chap_002", "course_001", "2.2 特征缩放", 2),)
    return AnalyticsChatContext(
        student_id="stu_1001",
        analytics=analytics,
        unwatched_videos=unwatched,
        message=message,
        history=history,
    )


def test_shared_memory_adapter_appends_and_slices_history() -> None:
    adapter = SharedMemoryAdapter(InMemoryMemory())
    assert isinstance(adapter, ConversationMemoryPort)
    assert adapter.get_history("conv_1") == []

    for i in range(6):
        adapter.append_turn("conv_1", user_message=f"问{i}", assistant_reply=f"答{i}")

    default_window = adapter.get_history("conv_1")
    assert len(default_window) == 10
    assert (default_window[0].role, default_window[0].content) == ("user", "问1")
    assert (default_window[-1].role, default_window[-1].content) == ("assistant", "答5")

    recent = adapter.get_history("conv_1", limit=2)
    assert [(t.role, t.content) for t in recent] == [("user", "问5"), ("assistant", "答5")]
    assert len(adapter.get_history("conv_1", limit=0)) == 12


def test_chat_agent_tool_call_cache_and_multi_turn_history() -> None:
    llm = FakeLLMAdapter(
        responses=[
            '{"action": "call_tool", "tool": "get_weak_points_and_unwatched"}',
            '{"action": "final", "reply": "本周先补 2.2 特征缩放视频，再重练第 2 章。"}',
        ]
    )
    cache: FingerprintCache[str] = FingerprintCache()
    agent = LearningAnalyticsChatAgent(llm, cache=cache, max_steps=2)
    assert isinstance(agent, AnalyticsChatPort)

    ctx = _sample_chat_context()
    reply = agent.reply(ctx)
    assert reply == "本周先补 2.2 特征缩放视频，再重练第 2 章。"
    assert llm.call_count == 2
    assert "2.2 特征缩放" in llm.calls[1].prompt

    # 无历史且状态未变 -> 命中指纹缓存
    assert agent.reply(ctx) == reply
    assert llm.call_count == 2

    # 带历史的多轮追问跳过缓存并把对话历史带进 prompt
    llm_turn2 = FakeLLMAdapter(
        responses=['{"reply": "先看 2.2 视频，重点练 fit 与 transform 区分"}']
    )
    ctx_hist = _sample_chat_context(
        message="具体先看哪个视频？",
        history=(
            ChatTurn("user", "帮我安排本周复习优先级"),
            ChatTurn("assistant", reply),
        ),
    )
    assert LearningAnalyticsChatAgent(llm_turn2, cache=cache).reply(ctx_hist) == (
        "先看 2.2 视频，重点练 fit 与 transform 区分"
    )
    assert "近期对话历史" in llm_turn2.calls[0].prompt


def test_chat_agent_other_tools_and_guardrails() -> None:
    ctx_no_msg = _sample_chat_context(message=None)

    llm_profile = FakeLLMAdapter(
        responses=[
            '{"action": "call_tool", "tool": "get_student_profile"}',
            '{"action": "final", "reply": "画像已核查完毕"}',
        ]
    )
    assert LearningAnalyticsChatAgent(llm_profile).reply(ctx_no_msg) == "画像已核查完毕"
    assert "overallAccuracy" in llm_profile.calls[1].prompt

    llm_trend = FakeLLMAdapter(
        responses=[
            '{"action": "call_tool", "tool": "get_mastery_trend"}',
            '{"action": "final", "reply": "趋势已核查完毕"}',
        ]
    )
    assert LearningAnalyticsChatAgent(llm_trend).reply(ctx_no_msg) == "趋势已核查完毕"
    assert "2026-12-09" in llm_trend.calls[1].prompt

    # 护栏：未知工具、默认空 dict、非 dict JSON
    assert (
        LearningAnalyticsChatAgent(
            FakeLLMAdapter(responses=['{"action": "call_tool", "tool": "bad_tool"}'])
        ).reply(ctx_no_msg)
        == ""
    )
    assert LearningAnalyticsChatAgent(FakeLLMAdapter(default_json={})).reply(ctx_no_msg) == ""
    assert LearningAnalyticsChatAgent(FakeLLMAdapter(responses=["[]"])).reply(ctx_no_msg) == ""
