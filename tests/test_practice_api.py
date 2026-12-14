"""练习 4 个 REST 接口测试（TestClient + dependency_overrides）。

用独立 dev_app（不 import api/），覆盖：generate 脱敏、grade 判分、
未提交回顾不给答案、已提交回顾给答案、不存在 404、重复提交 409。
"""

from __future__ import annotations

import sqlite3
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from langgraph.checkpoint.sqlite import SqliteSaver
from sqlalchemy import select
from sqlalchemy.orm import Session

from contexts.exam_grading.infrastructure.grader import LLMAnswerGrader
from contexts.exam_paper_generation.infrastructure.generator import LLMQuestionGenerator
from contexts.self_practice.application.graph import PracticeGraph
from contexts.self_practice.domain.ports import Question, QuestionPlan, VideoContent
from contexts.self_practice.infrastructure.practice_repository import SqlPracticeRepository
from contexts.self_practice.interface.dependencies import (
    _batch_timeout,
    _generate_timeout,
    get_graph,
    get_repository,
)
from contexts.self_practice.interface.routes import router
from shared.common.enums import SessionType
from shared.common.exception import AppError, ErrorCode, LLMUnavailableError
from shared.infrastructure.db.models import Course, PracticeSession, Video
from shared.infrastructure.db.session import get_session, init_db
from shared.infrastructure.llm.fake_adapter import FakeLLMAdapter


@pytest.fixture
def api_client(session: Session) -> TestClient:
    init_db()
    session.add(Course(course_id="c1", title="课程", subject_level1="计算机"))
    session.add(
        Video(
            video_id="v1",
            chapter_id="ch1",
            course_id="c1",
            title="视频1",
            content_md="这是讲解内容用于出题。" * 20,
        )
    )
    session.flush()

    app = FastAPI()

    @app.exception_handler(AppError)
    async def _app_error(request: Any, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.http_status, content={
            "code": int(exc.code), "message": exc.message, "data": None
        })

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Any, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={
            "code": int(ErrorCode.VALIDATION_ERROR),
            "message": "请求参数不合法",
            "data": jsonable_encoder(exc.errors()),
        })

    app.include_router(router, prefix="/api/v1/practice")

    def _repo():
        return SqlPracticeRepository(session=session)

    cached_graph: dict[str, Any] = {}

    def _graph():
        if "graph" in cached_graph:
            return cached_graph["graph"]
        llm = FakeLLMAdapter(default_json={
            "questions": [{
                "type": "indefinite",
                "stem": "下列哪个是监督学习？",
                "options": [
                    {"label": "A", "text": "分类"},
                    {"label": "B", "text": "聚类"},
                    {"label": "C", "text": "降维"},
                    {"label": "D", "text": "生成"},
                ],
                "answer": [0],
                "explanation": "分类有标签",
            }]
        })
        cached_graph["graph"] = PracticeGraph(
            repository=SqlPracticeRepository(session=session),
            generator=LLMQuestionGenerator(llm=llm),
            grader=LLMAnswerGrader(llm=FakeLLMAdapter()),
            checkpointer=SqliteSaver(sqlite3.connect(":memory:", check_same_thread=False)),
        )
        return cached_graph["graph"]

    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_repository] = _repo
    app.dependency_overrides[get_graph] = _graph
    return TestClient(app)


def test_generate_returns_questions_without_reference(api_client: TestClient) -> None:
    response = api_client.post(
        "/api/v1/practice/generate",
        json={
            "studentId": "stu_1",
            "courseId": "c1",
            "videos": [{"videoId": "v1"}],
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["sessionType"] == "practice"
    assert data["questions"]
    assert "referenceAnswer" not in data["questions"][0]
    assert "explanation" not in data["questions"][0]


def test_generate_grade_and_review(api_client: TestClient) -> None:
    generated = api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_1", "videos": [{"videoId": "v1"}]},
    ).json()["data"]
    practice_id = generated["practiceId"]

    unreviewed = api_client.get(f"/api/v1/practice/{practice_id}").json()["data"]
    assert unreviewed["status"] == "in_progress"
    assert "referenceAnswer" not in unreviewed["questions"][0]

    question_id = unreviewed["questions"][0]["questionId"]
    graded = api_client.post(
        "/api/v1/practice/grade",
        json={"practiceId": practice_id, "answers": [{"questionId": question_id, "answer": [0]}]},
    )
    assert graded.status_code == 200, graded.json()
    assert graded.json()["data"]["correctCount"] >= 1

    reviewed = api_client.get(f"/api/v1/practice/{practice_id}").json()["data"]
    assert reviewed["status"] == "submitted"
    assert "referenceAnswer" in reviewed["questions"][0]


def test_grade_returns_results_with_reference_answer(api_client: TestClient) -> None:
    """契约 §2.8：判分响应必须带 results 与参考答案/解析。"""
    generated = api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_res", "videos": [{"videoId": "v1"}]},
    ).json()["data"]
    practice_id = generated["practiceId"]
    question_id = generated["questions"][0]["questionId"]
    graded = api_client.post(
        "/api/v1/practice/grade",
        json={"practiceId": practice_id, "answers": [{"questionId": question_id, "answer": [0]}]},
    ).json()["data"]
    assert graded["questionCount"] == len(generated["questions"])
    result = next(item for item in graded["results"] if item["questionId"] == question_id)
    assert result["isCorrect"] is True
    assert result["score"] == 1.0
    assert result["referenceAnswer"] == {"answer": [0]}
    assert "explanation" in result


def test_review_returns_my_answer_and_counts(api_client: TestClient) -> None:
    """契约 §2.11：已提交回顾带 myAnswer / isCorrect / score / feedback 与 correctCount。"""
    generated = api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_rev", "videos": [{"videoId": "v1"}]},
    ).json()["data"]
    practice_id = generated["practiceId"]
    answers = [{"questionId": q["questionId"], "answer": [0]} for q in generated["questions"]]
    api_client.post(
        "/api/v1/practice/grade", json={"practiceId": practice_id, "answers": answers}
    )
    reviewed = api_client.get(f"/api/v1/practice/{practice_id}").json()["data"]
    assert reviewed["correctCount"] == len(generated["questions"])
    first = reviewed["questions"][0]
    assert first["myAnswer"] == [0]
    assert first["isCorrect"] is True
    assert first["score"] == 1.0
    assert first["feedback"]


def test_review_time_has_cn_offset(api_client: TestClient) -> None:
    """契约 §0：时间必须是带 +08:00 的 ISO8601。"""
    generated = api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_time", "videos": [{"videoId": "v1"}]},
    ).json()["data"]
    reviewed = api_client.get(f"/api/v1/practice/{generated['practiceId']}").json()["data"]
    assert reviewed["startedAt"].endswith("+08:00")


def test_unknown_question_id_returns_20006(api_client: TestClient) -> None:
    """契约 §2.8 接口对接文档：不属于该练习的 questionId → 404 + 20006。"""
    generated = api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_q", "videos": [{"videoId": "v1"}]},
    ).json()["data"]
    response = api_client.post(
        "/api/v1/practice/grade",
        json={
            "practiceId": generated["practiceId"],
            "answers": [{"questionId": "q_not_mine", "answer": [0]}],
        },
    )
    assert response.status_code == 404
    assert response.json()["code"] == int(ErrorCode.PRACTICE_QUESTION_NOT_FOUND)


def test_all_content_missing_returns_20004(api_client: TestClient) -> None:
    """契约 §2.7：练习所有视频无内容 → 422 + 20004。"""
    response = api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_20004", "videos": [{"videoId": "missing"}]},
    )
    assert response.status_code == 422
    assert response.json()["code"] == int(ErrorCode.PRACTICE_VIDEO_CONTENT_MISSING)


def test_all_summaries_empty_returns_20005(api_client: TestClient) -> None:
    """契约 §2.9：章节考试全部摘要为空 → 422 + 20005。"""
    response = api_client.post(
        "/api/v1/practice/chapter-exam",
        json={
            "studentId": "stu_20005",
            "videos": [{"videoId": "v1", "title": "空", "summary": ""}],
        },
    )
    assert response.status_code == 422
    assert response.json()["code"] == int(ErrorCode.PRACTICE_NO_EXAMABLE_CONTENT)


def test_review_not_found(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/practice/pr_missing")
    assert response.status_code == 404
    assert response.json()["code"] == int(ErrorCode.PRACTICE_NOT_FOUND)


def test_chapter_exam_uses_summary_and_returns_questions(api_client: TestClient) -> None:
    response = api_client.post(
        "/api/v1/practice/chapter-exam",
        json={
            "studentId": "stu_exam",
            "chapterId": "ch1",
            "courseId": "c1",
            "courseTitle": "课程",
            "videos": [
                {"videoId": "v1", "title": "视频1", "summary": "这是知识点摘要。" * 10}
            ],
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["sessionType"] == "chapter_exam"
    assert data["questions"]


def test_chapter_exam_allocates_one_plan_across_distinct_videos(
    api_client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, QuestionPlan]] = []
    generate = LLMQuestionGenerator._generate_for_video

    def record(
        self: LLMQuestionGenerator,
        video: VideoContent,
        share: QuestionPlan,
        existing_stems: tuple[str, ...] = (),
    ) -> list[Question]:
        calls.append((video.video_id, share))
        return generate(self, video, share, existing_stems)

    monkeypatch.setattr(LLMQuestionGenerator, "_generate_for_video", record)
    videos = [
        {"videoId": f"v{i}", "title": f"视频{i}", "summary": "监督学习介绍。"}
        for i in range(8)
    ]
    response = api_client.post(
        "/api/v1/practice/chapter-exam",
        json={"studentId": "stu_plan", "videos": [*videos, videos[0]]},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert all(q["videoId"] is None for q in data["questions"])
    expected_ids = [item["videoId"] for item in videos]
    assert session.get(PracticeSession, data["practiceId"]).video_ids == expected_ids
    # 首轮按视频轮转一次，8 个视频共分到 26 道（章节考试 20+5+1，无代码块故 code=0）
    first_round = calls[: len(videos)]
    assert sorted(video_id for video_id, _ in first_round) == expected_ids
    assert sum(share.total for _, share in first_round) == 26
    # 模型每次只发一道题且题干相同，去重后会继续补题；补题请求的份额必须小于首轮总额
    assert all(share.total < 26 for _, share in calls[len(videos) :])


@pytest.mark.parametrize(
    ("endpoint", "session_type", "limit"),
    [
        ("generate", SessionType.PRACTICE, 2),
        ("chapter-exam", SessionType.CHAPTER_EXAM, 1),
    ],
)
def test_empty_papers_do_not_consume_quota_and_can_retry(
    api_client: TestClient,
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
    endpoint: str,
    session_type: SessionType,
    limit: int,
) -> None:
    repo = SqlPracticeRepository(session=session)
    for i in range(limit):
        repo.create_session(
            practice_id=f"legacy_{i}",
            student_id="stu_retry",
            session_type=session_type,
            course_id="c1",
            course_title="课程",
            chapter_id="ch1",
            video_ids=["v1"],
        )
    repo.commit()
    url = f"/api/v1/practice/{endpoint}"
    payload = {"studentId": "stu_retry", "videos": [{"videoId": "v1", "summary": "监督学习"}]}

    def unavailable(*args: Any, **kwargs: Any) -> None:
        raise LLMUnavailableError()

    with monkeypatch.context() as patch:
        patch.setattr(FakeLLMAdapter, "complete_json", unavailable)
        response = api_client.post(url, json=payload)
    assert response.status_code == 503
    assert response.json()["code"] == int(ErrorCode.PRACTICE_GENERATION_EMPTY)
    assert "未扣除出题次数" in response.json()["message"]
    assert "服务异常" in response.json()["message"]
    assert response.json()["data"] is None
    assert len(session.scalars(select(PracticeSession)).all()) == limit
    assert repo.count_today(student_id="stu_retry", session_type=session_type) == 0
    for _ in range(limit):
        assert api_client.post(url, json=payload).json()["data"]["questions"]
    assert api_client.post(url, json=payload).status_code == 429


def test_daily_limit_blocks_third_practice(api_client: TestClient) -> None:
    payload = {"studentId": "stu_limit", "videos": [{"videoId": "v1"}]}
    assert api_client.post("/api/v1/practice/generate", json=payload).status_code == 200
    assert api_client.post("/api/v1/practice/generate", json=payload).status_code == 200
    third = api_client.post("/api/v1/practice/generate", json=payload)
    assert third.status_code == 429
    assert third.json()["code"] == int(ErrorCode.PRACTICE_DAILY_LIMIT_EXCEEDED)


def test_daily_limit_env_overrides_default(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """联调期可用 PRACTICE_DAILY_LIMIT 放宽限额。"""
    monkeypatch.setenv("PRACTICE_DAILY_LIMIT", "1")
    payload = {"studentId": "stu_limit_env", "videos": [{"videoId": "v1"}]}
    assert api_client.post("/api/v1/practice/generate", json=payload).status_code == 200
    second = api_client.post("/api/v1/practice/generate", json=payload)
    assert second.status_code == 429


def test_generate_timeout_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """未配置时返回 None，交给生成器按 2 × LLM_TIMEOUT 推导。"""
    monkeypatch.delenv("LLM_GENERATE_TIMEOUT", raising=False)
    assert _generate_timeout() is None
    assert _batch_timeout() is None


def test_generate_timeout_is_configurable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_GENERATE_TIMEOUT", "180")
    monkeypatch.setenv("LLM_BATCH_TIMEOUT", "200")
    assert _generate_timeout() == 180.0
    assert _batch_timeout() == 200.0


@pytest.mark.parametrize("raw", ["abc", "0", "-5", " "])
def test_generate_timeout_falls_back_on_invalid(
    monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    """非法或非正数视为未配置，避免误配把出题卡死。"""
    monkeypatch.setenv("LLM_GENERATE_TIMEOUT", raw)
    assert _generate_timeout() is None


def test_real_get_graph_assembles(
    session: Session, tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """不 override 依赖，验证真实装配路径（含 checkpointer 缓存）可用。

    接口测试都 override 了 `get_graph`，装配层的 NameError 之类问题会被掩盖。
    """
    from contexts.self_practice.interface.dependencies import get_graph

    monkeypatch.setenv("MBZ_CHECKPOINT_DB", str(tmp_path / "ckpt.db"))
    graph = get_graph(
        repository=SqlPracticeRepository(session=session),
        llm=FakeLLMAdapter(default_json={"questions": []}),
    )
    assert graph is not None


def test_generate_with_missing_content_returns_warning(api_client: TestClient) -> None:
    response = api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_warn", "videos": [{"videoId": "missing"}]},
    )
    assert response.status_code == 422  # 全部视频无内容则无法出题


def test_duplicate_submit_conflict(api_client: TestClient) -> None:
    generated = api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_1", "videos": [{"videoId": "v1"}]},
    ).json()["data"]
    practice_id = generated["practiceId"]
    answers = [
        {"questionId": q["questionId"], "answer": [0]}
        for q in generated["questions"]
    ]
    assert api_client.post(
        "/api/v1/practice/grade", json={"practiceId": practice_id, "answers": answers}
    ).status_code == 200
    second = api_client.post(
        "/api/v1/practice/grade", json={"practiceId": practice_id, "answers": answers}
    )
    assert second.status_code == 409
    assert second.json()["code"] == int(ErrorCode.PRACTICE_ALREADY_SUBMITTED)


def _submit_practice(api_client: TestClient, student_id: str) -> dict[str, Any]:
    """发起并提交一次练习，返回 generate 的 data。"""
    generated = api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": student_id, "videos": [{"videoId": "v1"}]},
    ).json()["data"]
    answers = [
        {"questionId": question["questionId"], "answer": [0]}
        for question in generated["questions"]
    ]
    assert api_client.post(
        "/api/v1/practice/grade",
        json={"practiceId": generated["practiceId"], "answers": answers},
    ).status_code == 200
    return generated


def test_history_lists_only_submitted_sessions(api_client: TestClient) -> None:
    """契约 §2.10：只返回已提交记录。"""
    submitted = _submit_practice(api_client, "stu_hist")
    # 再造一次未提交的会话
    api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_hist", "videos": [{"videoId": "v1"}]},
    )
    body = api_client.get(
        "/api/v1/practice/history", params={"studentId": "stu_hist"}
    ).json()["data"]
    assert [item["practiceId"] for item in body["sessions"]] == [submitted["practiceId"]]


def test_history_returns_stats_and_cn_time(api_client: TestClient) -> None:
    """统计字段由作答聚合：全答对时 correctCount == questionCount。"""
    submitted = _submit_practice(api_client, "stu_hist2")
    sessions = api_client.get(
        "/api/v1/practice/history", params={"studentId": "stu_hist2"}
    ).json()["data"]["sessions"]
    assert len(sessions) == 1
    item = sessions[0]
    assert item["questionCount"] == len(submitted["questions"])
    assert item["correctCount"] == len(submitted["questions"])
    assert item["sessionType"] == "practice"
    assert item["status"] == "submitted"
    assert item["startedAt"].endswith("+08:00")
    assert item["submittedAt"].endswith("+08:00")


def test_history_filters_by_session_type(api_client: TestClient) -> None:
    _submit_practice(api_client, "stu_hist3")
    practice_only = api_client.get(
        "/api/v1/practice/history",
        params={"studentId": "stu_hist3", "sessionType": "practice"},
    ).json()["data"]["sessions"]
    exam_only = api_client.get(
        "/api/v1/practice/history",
        params={"studentId": "stu_hist3", "sessionType": "chapter_exam"},
    ).json()["data"]["sessions"]
    assert len(practice_only) == 1
    assert exam_only == []


def test_history_empty_for_unknown_student(api_client: TestClient) -> None:
    body = api_client.get(
        "/api/v1/practice/history", params={"studentId": "stu_nobody"}
    ).json()["data"]
    assert body["sessions"] == []


def test_history_rejects_invalid_session_type(api_client: TestClient) -> None:
    response = api_client.get(
        "/api/v1/practice/history",
        params={"studentId": "stu_hist4", "sessionType": "foo"},
    )
    assert response.status_code == 422
    assert response.json()["code"] == int(ErrorCode.VALIDATION_ERROR)
