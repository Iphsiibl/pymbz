"""学情分析 interface 层端到端与边界测试（LA-10、LA-13，严格对齐 API契约.md §2.5）。

说明：Day 6 前 api/routes/analytics.py 尚未由组长聚合本 router，
测试通过 conftest.py 的 error_app 挂载本领域 router 并注入内存 session，
不触碰 api/ 目录下任何文件。
"""

from __future__ import annotations

from collections.abc import Generator
from datetime import datetime
from decimal import Decimal

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from contexts.learning_analytics.interface.dependencies import clear_analytics_caches
from contexts.learning_analytics.interface.routes import router as analytics_router
from shared.common.enums import PracticeStatus, QuestionType, SessionType
from shared.common.exception import ErrorCode, LLMUnavailableError
from shared.infrastructure.db import get_session
from shared.infrastructure.db.models import (
    Chapter,
    Course,
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    StudentVideoProgress,
    Video,
)
from shared.infrastructure.llm import FakeLLMAdapter, LLMPort, get_llm


class _FailingLLM:
    def complete(self, prompt: str, *, system: str | None = None) -> str:
        raise LLMUnavailableError("模拟 LLM 不可用")

    def complete_json(
        self,
        prompt: str,
        *,
        schema: dict | None = None,
        system: str | None = None,
    ) -> dict:
        raise LLMUnavailableError("模拟 LLM 不可用")


def _build_client(
    error_app: FastAPI,
    session: Session,
    llm: LLMPort | None = None,
) -> TestClient:
    clear_analytics_caches()
    error_app.include_router(analytics_router, prefix="/api/v1/analytics")

    def _override_session() -> Generator[Session, None, None]:
        yield session

    error_app.dependency_overrides[get_session] = _override_session
    if llm is not None:
        error_app.dependency_overrides[get_llm] = lambda: llm
    return TestClient(error_app, raise_server_exceptions=False)


def _seed_full_scenario(session: Session) -> None:
    """编造多章节、跨日期、含练习 + 章节考试 + 无归属题 + 恰好 60% 边界的完整数据集。"""
    session.add_all(
        [
            Course(course_id="course_001", title="机器学习入门", subject_level1="人工智能"),
            Chapter(chapter_id="chap_001", course_id="course_001", title="第 1 章 机器学习基础"),
            Chapter(chapter_id="chap_002", course_id="course_001", title="第 2 章 特征工程"),
            Chapter(chapter_id="chap_003", course_id="course_001", title="第 3 章 模型评估"),
            Video(
                video_id="vid_01", chapter_id="chap_001", course_id="course_001", title="1.1 概述"
            ),
            Video(
                video_id="vid_02", chapter_id="chap_002", course_id="course_001", title="2.1 缩放"
            ),
            Video(
                video_id="vid_03", chapter_id="chap_003", course_id="course_001", title="3.1 指标"
            ),
        ]
    )
    session.add_all(
        [
            StudentVideoProgress(
                student_id="stu_1001",
                video_id="vid_01",
                chapter_id="chap_001",
                completed_at=datetime(2026, 12, 8, 20, 0, 0),
            ),
            StudentVideoProgress(
                student_id="stu_1001",
                video_id="vid_02",
                chapter_id="chap_002",
                completed_at=datetime(2026, 12, 9, 9, 0, 0),
            ),
            StudentVideoProgress(
                student_id="stu_1001",
                video_id="vid_03",
                chapter_id="chap_003",
                completed_at=datetime(2026, 12, 9, 9, 30, 0),
            ),
        ]
    )
    session.add_all(
        [
            PracticeSession(
                practice_id="pr_1",
                student_id="stu_1001",
                course_id="course_001",
                chapter_id=None,
                video_ids=["vid_01", "vid_02"],
                session_type=SessionType.PRACTICE,
                status=PracticeStatus.SUBMITTED,
            ),
            PracticeSession(
                practice_id="pr_exam_2",
                student_id="stu_1001",
                course_id="course_001",
                chapter_id="chap_003",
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

    questions = [
        PracticeQuestion(
            question_id="q1",
            practice_id="pr_1",
            video_id="vid_01",
            question_type=QuestionType.INDEFINITE,
            content={"stem": "q1"},
            reference_answer={"answer": [0]},
        ),
        PracticeQuestion(
            question_id="q2",
            practice_id="pr_1",
            video_id="vid_01",
            question_type=QuestionType.ESSAY,
            content={"stem": "简述过拟合"},
            reference_answer={"points": ["p1"]},
        ),
        PracticeQuestion(
            question_id="q3",
            practice_id="pr_1",
            video_id="vid_01",
            question_type=QuestionType.SCENARIO,
            content={"stem": "场景分析"},
            reference_answer={"points": ["p1"]},
        ),
        *[
            PracticeQuestion(
                question_id=f"q2_{i}",
                practice_id="pr_1",
                video_id="vid_02",
                question_type=QuestionType.INDEFINITE,
                content={"stem": f"q2_{i}"},
                reference_answer={"answer": [0]},
            )
            for i in range(5)
        ],
        PracticeQuestion(
            question_id="qe1",
            practice_id="pr_exam_2",
            video_id=None,
            question_type=QuestionType.INDEFINITE,
            content={"stem": "qe1"},
            reference_answer={"answer": [0]},
        ),
        PracticeQuestion(
            question_id="qe2",
            practice_id="pr_exam_2",
            video_id=None,
            question_type=QuestionType.ESSAY,
            content={"stem": "精确率与召回率"},
            reference_answer={"points": ["p1"]},
        ),
        PracticeQuestion(
            question_id="qo1",
            practice_id="pr_orphan",
            video_id=None,
            question_type=QuestionType.CODE,
            content={"stem": "qo1"},
            reference_answer={"answers": ["x"]},
        ),
    ]
    session.add_all(questions)

    answers = [
        PracticeAnswer(
            answer_id="a1",
            practice_id="pr_1",
            question_id="q1",
            student_id="stu_1001",
            answer_content=[0],
            is_correct=True,
            score=Decimal("1.00"),
            answered_at=datetime(2026, 12, 8, 10, 0, 0),
        ),
        PracticeAnswer(
            answer_id="a2",
            practice_id="pr_1",
            question_id="q2",
            student_id="stu_1001",
            answer_content="答2",
            is_correct=False,
            score=Decimal("3.00"),
            feedback="缺少正则化要点",
            answered_at=datetime(2026, 12, 8, 10, 5, 0),
        ),
        PracticeAnswer(
            answer_id="a3",
            practice_id="pr_1",
            question_id="q3",
            student_id="stu_1001",
            answer_content="答3",
            is_correct=False,
            score=Decimal("3.20"),
            answered_at=datetime(2026, 12, 9, 9, 0, 0),
        ),
        *[
            PracticeAnswer(
                answer_id=f"a2_{i}",
                practice_id="pr_1",
                question_id=f"q2_{i}",
                student_id="stu_1001",
                answer_content=[0],
                is_correct=(i < 3),
                score=Decimal("1.00") if i < 3 else Decimal("0.00"),
                answered_at=datetime(2026, 12, 9, 9, 10, 0),
            )
            for i in range(5)
        ],
        PracticeAnswer(
            answer_id="ae1",
            practice_id="pr_exam_2",
            question_id="qe1",
            student_id="stu_1001",
            answer_content=[0],
            is_correct=True,
            score=Decimal("1.00"),
            answered_at=datetime(2026, 12, 9, 10, 0, 0),
        ),
        PracticeAnswer(
            answer_id="ae2",
            practice_id="pr_exam_2",
            question_id="qe2",
            student_id="stu_1001",
            answer_content="答e2",
            is_correct=False,
            score=Decimal("4.00"),
            feedback="混淆了召回率分母",
            answered_at=datetime(2026, 12, 9, 10, 0, 0),
        ),
        PracticeAnswer(
            answer_id="ao1",
            practice_id="pr_orphan",
            question_id="qo1",
            student_id="stu_1001",
            answer_content=["x"],
            is_correct=True,
            score=Decimal("1.00"),
            answered_at=datetime(2026, 12, 9, 9, 50, 0),
        ),
    ]
    session.add_all(answers)
    session.commit()


def test_get_student_analytics_full_end_to_end_contract(
    error_app: FastAPI, session: Session
) -> None:
    _seed_full_scenario(session)
    llm = FakeLLMAdapter(
        responses=[
            '{"action": "final", "advice": "建议重点复盘错题并巩固核心概念"}',
        ]
    )
    client = _build_client(error_app, session, llm=llm)

    resp = client.get("/api/v1/analytics/student/stu_1001")
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == int(ErrorCode.OK)
    assert body["message"] == "ok"

    data = body["data"]
    assert data["studentId"] == "stu_1001"
    assert data["profile"] == {
        "purchasedCourseCount": 1,
        "completedVideoCount": 3,
        "totalVideoCount": 3,
        "practiceAccuracy": round(5 / 9, 4),
        "examAccuracy": 0.5,
        "overallAccuracy": round(6 / 11, 4),
        "subjectiveAvgScore": 68.0,
        "lastActiveAt": "2026-12-09T10:00:00+08:00",
    }
    assert data["trend"] == [
        {
            "chapterId": "chap_001",
            "chapterTitle": "第 1 章 机器学习基础",
            "date": "2026-12-08",
            "accuracy": 0.5,
        },
        {
            "chapterId": "chap_001",
            "chapterTitle": "第 1 章 机器学习基础",
            "date": "2026-12-09",
            "accuracy": 0.0,
        },
        {
            "chapterId": "chap_002",
            "chapterTitle": "第 2 章 特征工程",
            "date": "2026-12-09",
            "accuracy": 0.6,
        },
        {
            "chapterId": "chap_003",
            "chapterTitle": "第 3 章 模型评估",
            "date": "2026-12-09",
            "accuracy": 0.5,
        },
    ]
    assert [w["chapterId"] for w in data["weakPoints"]] == ["chap_001", "chap_003"]
    assert data["weakPoints"][0]["advice"] == "建议重点复盘错题并巩固核心概念"
    assert data["weakPoints"][1]["advice"] == "建议重点复盘错题并巩固核心概念"

    # 分维度对比：练习 / 考试 / 综合（练习+考试）
    breakdown = data["breakdown"]
    assert breakdown["practice"]["answeredCount"] == 9
    assert breakdown["practice"]["correctCount"] == 5
    assert breakdown["practice"]["accuracy"] == round(5 / 9, 4)
    assert [w["chapterId"] for w in breakdown["practice"]["weakPoints"]] == ["chap_001"]
    assert breakdown["exam"]["answeredCount"] == 2
    assert breakdown["exam"]["correctCount"] == 1
    assert breakdown["exam"]["accuracy"] == 0.5
    assert [w["chapterId"] for w in breakdown["exam"]["weakPoints"]] == ["chap_003"]
    assert breakdown["overall"]["answeredCount"] == 11
    assert breakdown["overall"]["correctCount"] == 6
    assert breakdown["overall"]["accuracy"] == round(6 / 11, 4)
    assert breakdown["overall"]["trend"] == data["trend"]
    assert breakdown["overall"]["weakPoints"] == data["weakPoints"]


def test_default_fake_llm_falls_back_to_deterministic_advice(
    error_app: FastAPI, session: Session
) -> None:
    _seed_full_scenario(session)
    client = _build_client(error_app, session, llm=None)

    resp = client.get("/api/v1/analytics/student/stu_1001")
    assert resp.status_code == 200
    weak_points = resp.json()["data"]["weakPoints"]
    assert weak_points[0]["advice"] == (
        "章节「第 1 章 机器学习基础」正确率 33.3%，建议回看对应视频并加强练习"
    )
    assert weak_points[1]["advice"] == (
        "章节「第 3 章 模型评估」正确率 50%，建议回看对应视频并加强练习"
    )


def test_llm_error_does_not_fail_request_and_uses_fallback_advice(
    error_app: FastAPI, session: Session
) -> None:
    _seed_full_scenario(session)
    client = _build_client(error_app, session, llm=_FailingLLM())

    resp = client.get("/api/v1/analytics/student/stu_1001")
    assert resp.status_code == 200
    weak_points = resp.json()["data"]["weakPoints"]
    assert len(weak_points) == 2
    assert "建议回看对应视频并加强练习" in weak_points[0]["advice"]


def test_student_with_no_answers_returns_null_accuracy_and_empty_lists(
    error_app: FastAPI, session: Session
) -> None:
    session.add_all(
        [
            Course(course_id="course_001", title="机器学习入门"),
            Chapter(chapter_id="chap_001", course_id="course_001", title="第 1 章"),
            Video(video_id="vid_01", chapter_id="chap_001", course_id="course_001", title="1.1"),
            StudentVideoProgress(
                student_id="stu_seed",
                video_id="vid_01",
                chapter_id="chap_001",
                completed_at=datetime(2026, 12, 9, 8, 0, 0),
            ),
        ]
    )
    session.commit()

    client = _build_client(error_app, session)
    resp = client.get("/api/v1/analytics/student/stu_seed")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["profile"] == {
        "purchasedCourseCount": 1,
        "completedVideoCount": 1,
        "totalVideoCount": 1,
        "practiceAccuracy": None,
        "examAccuracy": None,
        "overallAccuracy": None,
        "subjectiveAvgScore": None,
        "lastActiveAt": "2026-12-09T08:00:00+08:00",
    }
    assert data["trend"] == []
    assert data["weakPoints"] == []
    assert data["breakdown"]["practice"]["accuracy"] is None
    assert data["breakdown"]["exam"]["accuracy"] is None
    assert data["breakdown"]["overall"]["answeredCount"] == 0


def test_student_with_only_ungraded_answers_returns_null_stats(
    error_app: FastAPI, session: Session
) -> None:
    session.add_all(
        [
            Course(course_id="course_001", title="机器学习入门"),
            Chapter(chapter_id="chap_001", course_id="course_001", title="第 1 章"),
            Video(video_id="vid_01", chapter_id="chap_001", course_id="course_001", title="1.1"),
            PracticeSession(
                practice_id="pr_ungraded",
                student_id="stu_ungraded",
                course_id="course_001",
                chapter_id="chap_001",
                video_ids=["vid_01"],
                session_type=SessionType.PRACTICE,
            ),
            PracticeQuestion(
                question_id="q_u1",
                practice_id="pr_ungraded",
                video_id="vid_01",
                question_type=QuestionType.ESSAY,
                content={"stem": "q"},
                reference_answer={"points": ["p"]},
            ),
            PracticeAnswer(
                answer_id="a_u1",
                practice_id="pr_ungraded",
                question_id="q_u1",
                student_id="stu_ungraded",
                answer_content="未批改作答",
                is_correct=None,
                score=None,
                answered_at=datetime(2026, 12, 9, 12, 0, 0),
            ),
        ]
    )
    session.commit()

    client = _build_client(error_app, session)
    resp = client.get("/api/v1/analytics/student/stu_ungraded")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["profile"]["overallAccuracy"] is None
    assert data["profile"]["subjectiveAvgScore"] is None
    assert data["profile"]["lastActiveAt"] == "2026-12-09T12:00:00+08:00"
    assert data["trend"] == []
    assert data["weakPoints"] == []


def test_student_with_no_data_at_all_returns_null_fields(
    error_app: FastAPI, session: Session
) -> None:
    client = _build_client(error_app, session)
    resp = client.get("/api/v1/analytics/student/stu_nonexistent")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["profile"] == {
        "purchasedCourseCount": 0,
        "completedVideoCount": 0,
        "totalVideoCount": 0,
        "practiceAccuracy": None,
        "examAccuracy": None,
        "overallAccuracy": None,
        "subjectiveAvgScore": None,
        "lastActiveAt": None,
    }
    assert data["trend"] == []
    assert data["weakPoints"] == []
    assert data["breakdown"]["overall"]["accuracy"] is None


def test_blank_student_id_returns_422_envelope(
    error_app: FastAPI, session: Session
) -> None:
    client = _build_client(error_app, session)
    resp = client.get("/api/v1/analytics/student/%20%20")
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == int(ErrorCode.VALIDATION_ERROR)
    assert body["data"] is None

    resp_post = client.post("/api/v1/analytics/agent", json={"studentId": "   "})
    assert resp_post.status_code == 422
    assert resp_post.json()["code"] == int(ErrorCode.VALIDATION_ERROR)


def test_post_analytics_agent_chat_with_real_llm_fallback_and_memory(
    error_app: FastAPI, session: Session
) -> None:
    _seed_full_scenario(session)

    # 1. 默认 FakeLLMAdapter -> 首屏初始诊断走确定性兜底，支持 includeAnalytics
    client_fb = _build_client(error_app, session, llm=None)
    resp_fb = client_fb.post(
        "/api/v1/analytics/agent",
        json={"studentId": "stu_1001", "includeAnalytics": True},
    )
    assert resp_fb.status_code == 200
    body_fb = resp_fb.json()
    assert body_fb["code"] == int(ErrorCode.OK)
    data_fb = body_fb["data"]
    assert data_fb["studentId"] == "stu_1001"
    assert data_fb["generatedBy"] == "fallback"
    assert "第 1 章 机器学习基础" in data_fb["reply"]
    assert len(data_fb["quickQuestions"]) == 3
    assert data_fb["analytics"]["profile"]["completedVideoCount"] == 3

    # 2. LLM 正常输出 + 多轮 conversationId 追问
    llm = FakeLLMAdapter(
        responses=[
            '{"action": "final", "advice": "第 1 章基础薄弱"}',
            '{"action": "final", "advice": "第 3 章评估指标易混"}',
            '{"action": "final", "reply": "本周建议优先攻克第 1 章基础，再复盘第 3 章。"}',
            '{"action": "final", "reply": "第 1 章重点复盘过拟合与正则化要点即可。"}',
        ]
    )
    client_ai = _build_client(error_app, session, llm=llm)
    r1 = client_ai.post(
        "/api/v1/analytics/agent",
        json={
            "studentId": "stu_1001",
            "message": "帮我安排本周复习优先级",
            "conversationId": "conv_demo_1",
        },
    )
    assert r1.status_code == 200
    d1 = r1.json()["data"]
    assert d1["generatedBy"] == "agent"
    assert d1["conversationId"] == "conv_demo_1"
    assert d1["reply"] == "本周建议优先攻克第 1 章基础，再复盘第 3 章。"
    assert d1["analytics"] is None

    # 第二轮追问：薄弱点归因命中缓存，聊天 Agent 带上上一轮历史回答
    r2 = client_ai.post(
        "/api/v1/analytics/agent",
        json={
            "studentId": "stu_1001",
            "message": "第 1 章具体复习什么？",
            "conversationId": "conv_demo_1",
        },
    )
    assert r2.status_code == 200
    assert r2.json()["data"]["reply"] == "第 1 章重点复盘过拟合与正则化要点即可。"
    assert "帮我安排本周复习优先级" in llm.calls[-1].prompt

    # 3. LLM 异常时依然返回 200 + 确定性兜底回复
    client_err = _build_client(error_app, session, llm=_FailingLLM())
    r_err = client_err.post(
        "/api/v1/analytics/agent",
        json={"studentId": "stu_1001", "message": "薄弱项怎么补强"},
    )
    assert r_err.status_code == 200
    assert r_err.json()["data"]["generatedBy"] == "fallback"
    assert "第 1 章 机器学习基础" in r_err.json()["data"]["reply"]
