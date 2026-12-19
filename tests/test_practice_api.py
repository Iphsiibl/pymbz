"""练习 4 个 REST 接口测试（TestClient + dependency_overrides）。

用独立 dev_app（不 import api/），覆盖：generate 脱敏、grade 判分、
未提交回顾不给答案、已提交回顾给答案、不存在 404、重复提交 409。
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, time, timedelta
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
from contexts.self_practice.domain.ports import GradeResult, Question, QuestionPlan, VideoContent
from contexts.self_practice.infrastructure.practice_repository import SqlPracticeRepository
from contexts.self_practice.interface.dependencies import (
    _batch_timeout,
    _generate_timeout,
    get_generation_runner,
    get_graph,
    get_repository,
)
from contexts.self_practice.interface.routes import router
from shared.common.enums import PracticeStatus, QuestionType, SessionType
from shared.common.exception import AppError, ErrorCode, LLMUnavailableError
from shared.common.util.date_util import today_cn
from shared.infrastructure.db.models import (
    Course,
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    Video,
)
from shared.infrastructure.db.session import get_session, init_db
from shared.infrastructure.llm.fake_adapter import FakeLLMAdapter


class _InlineRunner:
    """测试用同步执行器：POST 返回前跑完出题，便于断言即时快照。"""

    def __init__(self, graph_factory: Any, session: Session) -> None:
        self._graph_factory = graph_factory
        self._session = session

    def submit(self, *, practice_id: str, state: dict[str, Any]) -> None:
        from contexts.self_practice.application.generation import execute_generation_job

        execute_generation_job(
            graph=self._graph_factory(),
            repository=SqlPracticeRepository(session=self._session),
            practice_id=practice_id,
            state=state,
        )


class _DeferredRunner:
    """测试用手动执行器：记录后台任务，由用例显式执行，模拟出题进行中。"""

    def __init__(self, graph_factory: Any, session: Session) -> None:
        self._graph_factory = graph_factory
        self._session = session
        self.jobs: list[tuple[str, dict[str, Any]]] = []

    def submit(self, *, practice_id: str, state: dict[str, Any]) -> None:
        self.jobs.append((practice_id, dict(state)))

    def run_next(self) -> None:
        from contexts.self_practice.application.generation import execute_generation_job

        practice_id, state = self.jobs.pop(0)
        execute_generation_job(
            graph=self._graph_factory(),
            repository=SqlPracticeRepository(session=self._session),
            practice_id=practice_id,
            state=state,
        )


def _build_api_client(session: Session, runner_builder: Any) -> TestClient:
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

    runner = runner_builder(_graph, session)
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_repository] = _repo
    app.dependency_overrides[get_graph] = _graph
    app.dependency_overrides[get_generation_runner] = lambda: runner
    return TestClient(app)


@pytest.fixture
def api_client(session: Session) -> TestClient:
    return _build_api_client(
        session, lambda graph_factory, db: _InlineRunner(graph_factory, db)
    )


@pytest.fixture
def deferred(session: Session) -> tuple[TestClient, _DeferredRunner]:
    runners: dict[str, _DeferredRunner] = {}

    def _build(graph_factory: Any, db: Session) -> _DeferredRunner:
        runner = _DeferredRunner(graph_factory, db)
        runners["runner"] = runner
        return runner

    client = _build_api_client(session, _build)
    return client, runners["runner"]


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


def _exam_video_payload() -> list[dict[str, str]]:
    return [{"videoId": "v1", "title": "视频1", "summary": "这是知识点摘要。" * 10}]


def _blank_answer_for(question: dict[str, Any]) -> Any:
    return [] if question["type"] in ("indefinite", "code") else "   "


def _valid_answer_for(question: dict[str, Any]) -> Any:
    if question["type"] == "indefinite":
        return [0]
    if question["type"] == "code":
        return ["x"]
    return "我的作答内容"


def test_chapter_exam_rejects_blank_submission_without_grading(
    api_client: TestClient,
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """章节考试不允许交白卷：空数组、全空作答均 422 + 10001，且不进入判分。"""
    exam = api_client.post(
        "/api/v1/practice/chapter-exam",
        json={"studentId": "stu_exam_blank", "videos": _exam_video_payload()},
    ).json()["data"]
    practice_id = exam["practiceId"]
    questions = exam["questions"]
    assert len(questions) > 1

    blank_answers = [
        {"questionId": item["questionId"], "answer": _blank_answer_for(item)}
        for item in questions
    ]

    def explode(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("交白卷不应进入判分")

    with monkeypatch.context() as patch:
        patch.setattr(LLMAnswerGrader, "grade", explode)
        for answers in ([], blank_answers):
            response = api_client.post(
                "/api/v1/practice/grade",
                json={"practiceId": practice_id, "answers": answers},
            )
            assert response.status_code == 422
            assert response.json()["code"] == int(ErrorCode.VALIDATION_ERROR)
            assert "不允许交白卷" in response.json()["message"]

    row = session.get(PracticeSession, practice_id)
    assert row is not None
    assert row.status == PracticeStatus.IN_PROGRESS.value
    assert (
        session.scalars(
            select(PracticeAnswer).where(PracticeAnswer.practice_id == practice_id)
        ).all()
        == []
    )


def test_chapter_exam_accepts_partial_submission(
    api_client: TestClient, session: Session
) -> None:
    """章节考试允许部分作答，未作答题目按错误计分。"""
    exam = api_client.post(
        "/api/v1/practice/chapter-exam",
        json={"studentId": "stu_exam_partial", "videos": _exam_video_payload()},
    ).json()["data"]
    practice_id = exam["practiceId"]
    questions = exam["questions"]
    first = questions[0]
    response = api_client.post(
        "/api/v1/practice/grade",
        json={
            "practiceId": practice_id,
            "answers": [
                {"questionId": first["questionId"], "answer": _valid_answer_for(first)}
            ],
        },
    )
    assert response.status_code == 200, response.json()
    graded = response.json()["data"]
    assert graded["questionCount"] == len(questions)
    assert graded["correctCount"] == 1
    row = session.get(PracticeSession, practice_id)
    assert row is not None
    assert row.status == PracticeStatus.SUBMITTED.value


def test_chapter_exam_rejects_blank_submission_for_retry_without_consuming_quota(
    api_client: TestClient, session: Session
) -> None:
    """复用旧卷的章节考试交白卷同样被拦截，且不扣当天考试次数。"""
    old_id = "pr_old_exam_blank"
    _seed_submitted_session(
        session,
        practice_id=old_id,
        student_id="stu_exam_retry_blank",
        session_type=SessionType.CHAPTER_EXAM,
    )
    retried = api_client.post(f"/api/v1/practice/{old_id}/retry")
    assert retried.status_code == 200, retried.json()
    data = retried.json()["data"]
    new_id = data["practiceId"]
    question = data["questions"][0]

    blank = api_client.post(
        "/api/v1/practice/grade",
        json={
            "practiceId": new_id,
            "answers": [{"questionId": question["questionId"], "answer": []}],
        },
    )
    assert blank.status_code == 422
    assert blank.json()["code"] == int(ErrorCode.VALIDATION_ERROR)
    assert "不允许交白卷" in blank.json()["message"]

    repo = SqlPracticeRepository(session=session)
    assert (
        repo.count_today(student_id="stu_exam_retry_blank", session_type=SessionType.CHAPTER_EXAM)
        == 0
    )
    row = session.get(PracticeSession, new_id)
    assert row is not None and row.status == PracticeStatus.IN_PROGRESS.value

    # 补上有效作答后仍可正常提交，并扣当天 1 次
    graded = api_client.post(
        "/api/v1/practice/grade",
        json={
            "practiceId": new_id,
            "answers": [{"questionId": question["questionId"], "answer": [0]}],
        },
    )
    assert graded.status_code == 200, graded.json()
    assert (
        repo.count_today(student_id="stu_exam_retry_blank", session_type=SessionType.CHAPTER_EXAM)
        == 1
    )


def test_practice_still_allows_blank_submission(
    api_client: TestClient, session: Session
) -> None:
    """「不允许交白卷」只约束章节考试；自主练习空卷仍可提交并按错计分。"""
    generated = api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_practice_blank", "videos": [{"videoId": "v1"}]},
    ).json()["data"]
    practice_id = generated["practiceId"]
    response = api_client.post(
        "/api/v1/practice/grade",
        json={"practiceId": practice_id, "answers": []},
    )
    assert response.status_code == 200, response.json()
    data = response.json()["data"]
    assert data["correctCount"] == 0
    assert data["totalScore"] == 0
    row = session.get(PracticeSession, practice_id)
    assert row is not None
    assert row.status == PracticeStatus.SUBMITTED.value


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
    rows = session.scalars(select(PracticeSession)).all()
    assert len(rows) == limit + 1  # 决策 D-26：失败任务保留为 failed 记录
    assert rows[-1].generation_state == "failed"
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
        json={"studentId": student_id, "courseTitle": "课程", "videos": [{"videoId": "v1"}]},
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


def test_history_lists_submitted_and_generated_unsubmitted_sessions(
    api_client: TestClient,
) -> None:
    """契约 §2.10（决策 D-26）：已提交记录与新流程生成的待作答记录都返回。"""
    submitted = _submit_practice(api_client, "stu_hist")
    generated = api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_hist", "videos": [{"videoId": "v1"}]},
    ).json()["data"]
    body = api_client.get(
        "/api/v1/practice/history", params={"studentId": "stu_hist"}
    ).json()["data"]
    sessions = body["sessions"]
    assert [item["practiceId"] for item in sessions] == [generated["practiceId"], submitted["practiceId"]]
    assert sessions[0]["status"] == "in_progress"
    assert sessions[0]["generationStatus"] == "ready"
    assert sessions[0]["submittedAt"] is None
    assert sessions[0]["questionCount"] == len(generated["questions"])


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


# ---------------------------------------------------------------- 决策 D-25：暂存与复用旧卷


def _yesterday_noon() -> datetime:
    return datetime.combine(today_cn() - timedelta(days=1), time(12, 0, 0))


def _seed_submitted_session(
    session: Session,
    *,
    practice_id: str,
    student_id: str,
    session_type: SessionType = SessionType.PRACTICE,
) -> str:
    """直接落库一条昨天的已提交会话（带 1 道不定项题与作答），返回 question_id。"""
    ts = _yesterday_noon()
    repo = SqlPracticeRepository(session=session)
    repo.create_session(
        practice_id=practice_id,
        student_id=student_id,
        session_type=session_type,
        course_id="c1",
        course_title="课程",
        chapter_id="ch1" if session_type == SessionType.CHAPTER_EXAM else None,
        video_ids=["v1"],
        started_at=ts,
    )
    question_id = f"q_{practice_id}"
    repo.save_questions(
        practice_id=practice_id,
        questions=[
            Question(
                question_id=question_id,
                video_id="v1",
                question_type=QuestionType.INDEFINITE,
                content={
                    "stem": f"旧题 {practice_id}",
                    "options": [
                        {"label": "A", "text": "分类"},
                        {"label": "B", "text": "聚类"},
                    ],
                },
                reference_answer={"answer": [0]},
                explanation="旧解析",
            )
        ],
    )
    repo.save_answers(
        practice_id=practice_id,
        student_id=student_id,
        answers=[
            GradeResult(question_id=question_id, is_correct=True, score=1.0, feedback="正确")
        ],
        answer_contents={question_id: [0]},
        manual_ids=[],
    )
    repo.submit_session(
        practice_id=practice_id, total_score=1.0, full_score=1.0, submitted_at=ts
    )
    repo.commit()
    return question_id


def _question_ids(payload: dict[str, Any]) -> list[str]:
    return [item["questionId"] for item in payload["questions"]]


def test_save_draft_resume_and_submit_clears_draft(
    api_client: TestClient, session: Session
) -> None:
    generated = api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_draft", "videos": [{"videoId": "v1"}]},
    ).json()["data"]
    practice_id = generated["practiceId"]
    questions = generated["questions"]
    first_id = questions[0]["questionId"]
    repo = SqlPracticeRepository(session=session)
    assert repo.count_today(student_id="stu_draft", session_type=SessionType.PRACTICE) == 1

    saved = api_client.put(
        f"/api/v1/practice/{practice_id}/draft",
        json={"answers": [{"questionId": first_id, "answer": [0]}]},
    )
    assert saved.status_code == 200, saved.json()
    assert saved.json()["data"]["practiceId"] == practice_id
    assert saved.json()["data"]["savedAt"].endswith("+08:00")
    assert repo.count_today(student_id="stu_draft", session_type=SessionType.PRACTICE) == 1

    detail = api_client.get(f"/api/v1/practice/{practice_id}").json()["data"]
    assert detail["status"] == "in_progress"
    assert detail["draftSavedAt"].endswith("+08:00")
    first = next(q for q in detail["questions"] if q["questionId"] == first_id)
    assert first["myAnswer"] == [0]
    assert "referenceAnswer" not in first
    assert "explanation" not in first
    assert all("referenceAnswer" not in q for q in detail["questions"])

    history = api_client.get(
        "/api/v1/practice/history",
        params={"studentId": "stu_draft", "sessionType": "practice"},
    ).json()["data"]["sessions"]
    assert len(history) == 1
    draft_record = history[0]
    assert draft_record["practiceId"] == practice_id
    assert draft_record["status"] == "in_progress"
    assert draft_record["submittedAt"] is None
    assert draft_record["totalScore"] is None
    assert draft_record["fullScore"] is None
    assert draft_record["correctCount"] == 0
    assert draft_record["questionCount"] == len(questions)
    assert draft_record["draftSavedAt"].endswith("+08:00")

    # 再次暂存覆盖旧草稿
    overwritten = api_client.put(
        f"/api/v1/practice/{practice_id}/draft",
        json={"answers": [{"questionId": first_id, "answer": []}]},
    )
    assert overwritten.status_code == 200
    detail = api_client.get(f"/api/v1/practice/{practice_id}").json()["data"]
    first = next(q for q in detail["questions"] if q["questionId"] == first_id)
    assert first["myAnswer"] == []

    # 提交后草稿清空、历史只显示 submitted
    answers = [{"questionId": q["questionId"], "answer": [0]} for q in questions]
    graded = api_client.post(
        "/api/v1/practice/grade", json={"practiceId": practice_id, "answers": answers}
    )
    assert graded.status_code == 200
    row = session.get(PracticeSession, practice_id)
    assert row is not None
    assert row.draft_answers is None
    assert row.draft_saved_at is None
    history = api_client.get(
        "/api/v1/practice/history",
        params={"studentId": "stu_draft", "sessionType": "practice"},
    ).json()["data"]["sessions"]
    assert len(history) == 1
    assert history[0]["status"] == "submitted"
    assert history[0]["draftSavedAt"] is None


def test_save_draft_validation_rules(api_client: TestClient) -> None:
    exam = api_client.post(
        "/api/v1/practice/chapter-exam",
        json={
            "studentId": "stu_draft_exam",
            "videos": [{"videoId": "v1", "title": "视频", "summary": "摘要" * 10}],
        },
    ).json()["data"]
    exam_draft = api_client.put(
        f"/api/v1/practice/{exam['practiceId']}/draft",
        json={"answers": [{"questionId": exam["questions"][0]["questionId"], "answer": [0]}]},
    )
    assert exam_draft.status_code == 422
    assert exam_draft.json()["code"] == int(ErrorCode.VALIDATION_ERROR)

    generated = api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_draft_bad", "videos": [{"videoId": "v1"}]},
    ).json()["data"]
    practice_id = generated["practiceId"]
    unknown = api_client.put(
        f"/api/v1/practice/{practice_id}/draft",
        json={"answers": [{"questionId": "q_not_mine", "answer": [0]}]},
    )
    assert unknown.status_code == 404
    assert unknown.json()["code"] == int(ErrorCode.PRACTICE_QUESTION_NOT_FOUND)

    missing = api_client.put(
        "/api/v1/practice/pr_missing/draft", json={"answers": []}
    )
    assert missing.status_code == 404
    assert missing.json()["code"] == int(ErrorCode.PRACTICE_NOT_FOUND)

    answers = [{"questionId": q["questionId"], "answer": [0]} for q in generated["questions"]]
    assert api_client.post(
        "/api/v1/practice/grade", json={"practiceId": practice_id, "answers": answers}
    ).status_code == 200
    submitted = api_client.put(
        f"/api/v1/practice/{practice_id}/draft", json={"answers": []}
    )
    assert submitted.status_code == 409
    assert submitted.json()["code"] == int(ErrorCode.PRACTICE_ALREADY_SUBMITTED)


def test_save_draft_does_not_call_llm_or_consume_quota(
    api_client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    generated = api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_draft_free", "videos": [{"videoId": "v1"}]},
    ).json()["data"]
    practice_id = generated["practiceId"]
    repo = SqlPracticeRepository(session=session)
    before = repo.count_today(student_id="stu_draft_free", session_type=SessionType.PRACTICE)

    def explode(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("暂存不应调用 LLM")

    with monkeypatch.context() as patch:
        patch.setattr(FakeLLMAdapter, "complete_json", explode)
        response = api_client.put(
            f"/api/v1/practice/{practice_id}/draft",
            json={
                "answers": [
                    {"questionId": generated["questions"][0]["questionId"], "answer": [0]}
                ]
            },
        )
    assert response.status_code == 200
    assert (
        repo.count_today(student_id="stu_draft_free", session_type=SessionType.PRACTICE)
        == before
    )
    # 草稿练习不会因为暂存而多扣一次：当天仍可再发起一次练习，第三次才超限
    assert api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_draft_free", "videos": [{"videoId": "v1"}]},
    ).status_code == 200
    assert api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_draft_free", "videos": [{"videoId": "v1"}]},
    ).status_code == 429


def test_retry_practice_reuses_paper_and_submit_consumes_quota(
    api_client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    generated = _submit_practice(api_client, "stu_retry_p1")
    old_id = generated["practiceId"]
    old_questions = generated["questions"]

    def explode(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("再次练习不应调用 LLM")

    with monkeypatch.context() as patch:
        patch.setattr(FakeLLMAdapter, "complete_json", explode)
        retried = api_client.post(f"/api/v1/practice/{old_id}/retry")
    assert retried.status_code == 200, retried.json()
    data = retried.json()["data"]
    new_id = data["practiceId"]
    assert new_id != old_id
    assert data["sessionType"] == "practice"
    assert data["courseTitle"] == "课程"
    assert data["warnings"] == []
    assert len(data["questions"]) == len(old_questions)
    assert all(
        new["type"] == old["type"] and new.get("stem") == old.get("stem")
        for new, old in zip(data["questions"], old_questions, strict=True)
    )
    assert set(_question_ids(data)).isdisjoint(_question_ids(generated))
    assert all("referenceAnswer" not in q and "explanation" not in q for q in data["questions"])

    repo = SqlPracticeRepository(session=session)
    assert repo.count_today(student_id="stu_retry_p1", session_type=SessionType.PRACTICE) == 1
    old_row = session.get(PracticeSession, old_id)
    new_row = session.get(PracticeSession, new_id)
    assert old_row is not None and old_row.archived_at is not None
    assert new_row is not None and new_row.reused_from == old_id

    # 原记录从历史消失；复用会话未暂存前也不出现
    history = api_client.get(
        "/api/v1/practice/history", params={"studentId": "stu_retry_p1"}
    ).json()["data"]["sessions"]
    assert history == []
    # 旧详情仍可访问，旧作答保留供学情
    old_detail = api_client.get(f"/api/v1/practice/{old_id}").json()["data"]
    assert old_detail["status"] == "submitted"
    old_answers = session.scalars(
        select(PracticeAnswer).where(PracticeAnswer.practice_id == old_id)
    ).all()
    assert len(old_answers) == len(old_questions)

    # 复用会话可暂存，暂存后出现在历史且提交前不扣次
    new_qid = data["questions"][0]["questionId"]
    draft = api_client.put(
        f"/api/v1/practice/{new_id}/draft",
        json={"answers": [{"questionId": new_qid, "answer": [0]}]},
    )
    assert draft.status_code == 200
    assert repo.count_today(student_id="stu_retry_p1", session_type=SessionType.PRACTICE) == 1
    history = api_client.get(
        "/api/v1/practice/history", params={"studentId": "stu_retry_p1"}
    ).json()["data"]["sessions"]
    assert [item["practiceId"] for item in history] == [new_id]
    assert history[0]["status"] == "in_progress"

    # 复用会话提交走 grade_existing（无 checkpoint）并扣当天 1 次
    answers = [{"questionId": q["questionId"], "answer": [0]} for q in data["questions"]]
    graded = api_client.post(
        "/api/v1/practice/grade", json={"practiceId": new_id, "answers": answers}
    )
    assert graded.status_code == 200, graded.json()
    assert graded.json()["data"]["correctCount"] == len(data["questions"])
    assert repo.count_today(student_id="stu_retry_p1", session_type=SessionType.PRACTICE) == 2
    history = api_client.get(
        "/api/v1/practice/history", params={"studentId": "stu_retry_p1"}
    ).json()["data"]["sessions"]
    assert [item["practiceId"] for item in history] == [new_id]
    assert history[0]["status"] == "submitted"
    assert history[0]["draftSavedAt"] is None

    # 当天次数用完：新出题与再次练习都被拦截
    assert api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_retry_p1", "videos": [{"videoId": "v1"}]},
    ).status_code == 429
    blocked = api_client.post(f"/api/v1/practice/{new_id}/retry")
    assert blocked.status_code == 429
    assert blocked.json()["code"] == int(ErrorCode.PRACTICE_DAILY_LIMIT_EXCEEDED)


def test_retry_exam_reuses_paper_and_exam_daily_limit(
    api_client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    old_id = "pr_old_exam"
    old_qid = _seed_submitted_session(
        session,
        practice_id=old_id,
        student_id="stu_retry_exam",
        session_type=SessionType.CHAPTER_EXAM,
    )

    def explode(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("再次考试不应调用 LLM")

    with monkeypatch.context() as patch:
        patch.setattr(FakeLLMAdapter, "complete_json", explode)
        retried = api_client.post(f"/api/v1/practice/{old_id}/retry")
    assert retried.status_code == 200, retried.json()
    data = retried.json()["data"]
    new_id = data["practiceId"]
    assert data["sessionType"] == "chapter_exam"
    assert len(data["questions"]) == 1
    assert data["questions"][0]["stem"] == f"旧题 {old_id}"
    assert data["questions"][0]["questionId"] != old_qid
    assert "referenceAnswer" not in data["questions"][0]
    assert "explanation" not in data["questions"][0]

    # 考试不允许暂存
    draft = api_client.put(
        f"/api/v1/practice/{new_id}/draft",
        json={"answers": [{"questionId": data["questions"][0]["questionId"], "answer": [0]}]},
    )
    assert draft.status_code == 422
    assert draft.json()["code"] == int(ErrorCode.VALIDATION_ERROR)

    history = api_client.get(
        "/api/v1/practice/history",
        params={"studentId": "stu_retry_exam", "sessionType": "chapter_exam"},
    ).json()["data"]["sessions"]
    assert history == []

    graded = api_client.post(
        "/api/v1/practice/grade",
        json={
            "practiceId": new_id,
            "answers": [
                {"questionId": data["questions"][0]["questionId"], "answer": [0]}
            ],
        },
    )
    assert graded.status_code == 200, graded.json()
    repo = SqlPracticeRepository(session=session)
    assert (
        repo.count_today(student_id="stu_retry_exam", session_type=SessionType.CHAPTER_EXAM)
        == 1
    )
    history = api_client.get(
        "/api/v1/practice/history",
        params={"studentId": "stu_retry_exam", "sessionType": "chapter_exam"},
    ).json()["data"]["sessions"]
    assert [item["practiceId"] for item in history] == [new_id]
    assert history[0]["status"] == "submitted"

    # 旧记录仍可按旧 id 访问，旧作答保留（学情读取全部 practice_answer）
    old_detail = api_client.get(f"/api/v1/practice/{old_id}").json()["data"]
    assert old_detail["status"] == "submitted"
    assert old_detail["questions"][0]["myAnswer"] == [0]
    assert "referenceAnswer" in old_detail["questions"][0]
    assert (
        session.scalar(
            select(PracticeQuestion.question_id).where(PracticeQuestion.practice_id == old_id)
        )
        == old_qid
    )
    assert len(
        session.scalars(
            select(PracticeAnswer).where(PracticeAnswer.practice_id == old_id)
        ).all()
    ) == 1

    # 当天考试次数已用完，再次考试在开始时即被拦截
    blocked = api_client.post(f"/api/v1/practice/{new_id}/retry")
    assert blocked.status_code == 429
    assert blocked.json()["code"] == int(ErrorCode.PRACTICE_DAILY_LIMIT_EXCEEDED)


def test_retry_exam_blocked_same_day_after_exam(
    api_client: TestClient,
) -> None:
    exam = api_client.post(
        "/api/v1/practice/chapter-exam",
        json={
            "studentId": "stu_exam_today",
            "videos": [{"videoId": "v1", "title": "视频", "summary": "摘要" * 10}],
        },
    ).json()["data"]
    practice_id = exam["practiceId"]
    answers = [{"questionId": q["questionId"], "answer": [0]} for q in exam["questions"]]
    assert api_client.post(
        "/api/v1/practice/grade", json={"practiceId": practice_id, "answers": answers}
    ).status_code == 200
    blocked = api_client.post(f"/api/v1/practice/{practice_id}/retry")
    assert blocked.status_code == 429
    assert blocked.json()["code"] == int(ErrorCode.PRACTICE_DAILY_LIMIT_EXCEEDED)


def test_retry_rejects_in_progress_and_archived_sessions(
    api_client: TestClient, session: Session
) -> None:
    generated = api_client.post(
        "/api/v1/practice/generate",
        json={"studentId": "stu_retry_bad", "videos": [{"videoId": "v1"}]},
    ).json()["data"]
    practice_id = generated["practiceId"]
    before = len(session.scalars(select(PracticeSession)).all())

    in_progress = api_client.post(f"/api/v1/practice/{practice_id}/retry")
    assert in_progress.status_code == 409
    assert len(session.scalars(select(PracticeSession)).all()) == before

    missing = api_client.post("/api/v1/practice/pr_missing/retry")
    assert missing.status_code == 404
    assert missing.json()["code"] == int(ErrorCode.PRACTICE_NOT_FOUND)

    answers = [{"questionId": q["questionId"], "answer": [0]} for q in generated["questions"]]
    assert api_client.post(
        "/api/v1/practice/grade", json={"practiceId": practice_id, "answers": answers}
    ).status_code == 200
    first_retry = api_client.post(f"/api/v1/practice/{practice_id}/retry")
    assert first_retry.status_code == 200
    after_first = len(session.scalars(select(PracticeSession)).all())
    assert after_first == before + 1

    archived = api_client.post(f"/api/v1/practice/{practice_id}/retry")
    assert archived.status_code == 409
    assert len(session.scalars(select(PracticeSession)).all()) == after_first
    source = session.get(PracticeSession, practice_id)
    assert source is not None
    assert source.status is PracticeStatus.SUBMITTED


def test_retry_grade_rechecks_daily_limit(
    api_client: TestClient, session: Session
) -> None:
    old_id = "pr_old_recheck"
    _seed_submitted_session(
        session,
        practice_id=old_id,
        student_id="stu_recheck",
        session_type=SessionType.PRACTICE,
    )
    retried = api_client.post(f"/api/v1/practice/{old_id}/retry")
    assert retried.status_code == 200, retried.json()
    new_id = retried.json()["data"]["practiceId"]
    new_qid = retried.json()["data"]["questions"][0]["questionId"]

    # 提交前把当天新出题次数用完（限额 2）
    for _ in range(2):
        response = api_client.post(
            "/api/v1/practice/generate",
            json={"studentId": "stu_recheck", "videos": [{"videoId": "v1"}]},
        )
        assert response.status_code == 200
    repo = SqlPracticeRepository(session=session)
    assert repo.count_today(student_id="stu_recheck", session_type=SessionType.PRACTICE) == 2

    blocked = api_client.post(
        "/api/v1/practice/grade",
        json={"practiceId": new_id, "answers": [{"questionId": new_qid, "answer": [0]}]},
    )
    assert blocked.status_code == 429
    assert blocked.json()["code"] == int(ErrorCode.PRACTICE_DAILY_LIMIT_EXCEEDED)
    row = session.get(PracticeSession, new_id)
    assert row is not None
    assert row.status is PracticeStatus.IN_PROGRESS
    assert (
        session.scalars(
            select(PracticeAnswer).where(PracticeAnswer.practice_id == new_id)
        ).all()
        == []
    )


def test_retry_precheck_blocks_when_daily_limit_reached(
    api_client: TestClient, session: Session
) -> None:
    old_id = "pr_old_blocked"
    _seed_submitted_session(
        session,
        practice_id=old_id,
        student_id="stu_precheck",
        session_type=SessionType.PRACTICE,
    )
    for _ in range(2):
        assert api_client.post(
            "/api/v1/practice/generate",
            json={"studentId": "stu_precheck", "videos": [{"videoId": "v1"}]},
        ).status_code == 200
    before = len(session.scalars(select(PracticeSession)).all())
    blocked = api_client.post(f"/api/v1/practice/{old_id}/retry")
    assert blocked.status_code == 429
    assert blocked.json()["code"] == int(ErrorCode.PRACTICE_DAILY_LIMIT_EXCEEDED)
    assert len(session.scalars(select(PracticeSession)).all()) == before
    source = session.get(PracticeSession, old_id)
    assert source is not None
    assert source.archived_at is None


# ---------------------------------------------------------------- 决策 D-26：后台继续出题


def test_background_generation_lifecycle(
    deferred: tuple[TestClient, _DeferredRunner], session: Session
) -> None:
    """发起后先返回 generating；完成后置 ready 并能作答，生成中拒绝暂存/判分。"""
    client, runner = deferred
    response = client.post(
        "/api/v1/practice/generate",
        json={
            "studentId": "stu_bg",
            "courseTitle": "课程",
            "videos": [{"videoId": "v1"}],
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["generationStatus"] == "generating"
    assert data["generationError"] is None
    assert data["questions"] == []
    assert data["sessionType"] == "practice"
    assert data["courseTitle"] == "课程"
    practice_id = data["practiceId"]
    assert len(runner.jobs) == 1

    detail = client.get(f"/api/v1/practice/{practice_id}").json()["data"]
    assert detail["generationStatus"] == "generating"
    assert detail["questionCount"] == 0
    assert detail["questions"] == []
    assert "referenceAnswer" not in str(detail)

    history = client.get(
        "/api/v1/practice/history", params={"studentId": "stu_bg"}
    ).json()["data"]["sessions"]
    assert [item["practiceId"] for item in history] == [practice_id]
    assert history[0]["generationStatus"] == "generating"
    assert history[0]["status"] == "in_progress"
    assert history[0]["questionCount"] == 0

    draft = client.put(f"/api/v1/practice/{practice_id}/draft", json={"answers": []})
    assert draft.status_code == 409
    grade = client.post(
        "/api/v1/practice/grade", json={"practiceId": practice_id, "answers": []}
    )
    assert grade.status_code == 409

    repo = SqlPracticeRepository(session=session)
    assert repo.count_today(student_id="stu_bg", session_type=SessionType.PRACTICE) == 1

    runner.run_next()
    detail = client.get(f"/api/v1/practice/{practice_id}").json()["data"]
    assert detail["generationStatus"] == "ready"
    assert detail["questions"]
    assert detail["questionCount"] == len(detail["questions"])
    assert all(
        "referenceAnswer" not in question and "explanation" not in question
        for question in detail["questions"]
    )
    history = client.get(
        "/api/v1/practice/history", params={"studentId": "stu_bg"}
    ).json()["data"]["sessions"]
    assert history[0]["generationStatus"] == "ready"
    assert history[0]["questionCount"] == len(detail["questions"])

    qid = detail["questions"][0]["questionId"]
    draft = client.put(
        f"/api/v1/practice/{practice_id}/draft",
        json={"answers": [{"questionId": qid, "answer": [0]}]},
    )
    assert draft.status_code == 200


def test_background_generation_failure_releases_quota_and_idempotent(
    deferred: tuple[TestClient, _DeferredRunner],
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """生成中重复发起幂等返回原会话；失败不占次数、进入历史并可重新出题。"""
    client, runner = deferred
    monkeypatch.setenv("PRACTICE_DAILY_LIMIT", "1")
    payload = {
        "studentId": "stu_bg_fail",
        "courseTitle": "课程",
        "videos": [{"videoId": "v1"}],
    }
    first = client.post("/api/v1/practice/generate", json=payload)
    assert first.status_code == 200
    data = first.json()["data"]
    practice_id = data["practiceId"]
    assert data["generationStatus"] == "generating"
    assert len(runner.jobs) == 1

    # 同一学员同类型已有生成中任务：幂等返回原会话，不重复扣次 / 提交任务
    duplicate = client.post("/api/v1/practice/generate", json=payload)
    assert duplicate.status_code == 200
    assert duplicate.json()["data"]["practiceId"] == practice_id
    assert duplicate.json()["data"]["generationStatus"] == "generating"
    assert len(runner.jobs) == 1

    def unavailable(*args: Any, **kwargs: Any) -> None:
        raise LLMUnavailableError()

    with monkeypatch.context() as patch:
        patch.setattr(FakeLLMAdapter, "complete_json", unavailable)
        with pytest.raises(AppError) as exc_info:
            runner.run_next()
    assert "未扣除出题次数" in exc_info.value.message

    detail = client.get(f"/api/v1/practice/{practice_id}").json()["data"]
    assert detail["generationStatus"] == "failed"
    assert detail["generationError"]
    assert detail["questions"] == []
    assert detail["questionCount"] == 0
    assert len(runner.jobs) == 0

    repo = SqlPracticeRepository(session=session)
    assert repo.count_today(student_id="stu_bg_fail", session_type=SessionType.PRACTICE) == 0

    history = client.get(
        "/api/v1/practice/history", params={"studentId": "stu_bg_fail"}
    ).json()["data"]["sessions"]
    assert [item["practiceId"] for item in history] == [practice_id]
    assert history[0]["generationStatus"] == "failed"
    assert history[0]["generationError"] == detail["generationError"]
    assert history[0]["status"] == "in_progress"

    # 失败任务拒绝暂存与判分
    assert (
        client.put(f"/api/v1/practice/{practice_id}/draft", json={"answers": []}).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/practice/grade", json={"practiceId": practice_id, "answers": []}
        ).status_code
        == 409
    )

    # 失败不占次数：可以重新出题并成功
    retry = client.post("/api/v1/practice/generate", json=payload)
    assert retry.status_code == 200
    retry_data = retry.json()["data"]
    assert retry_data["practiceId"] != practice_id
    assert retry_data["generationStatus"] == "generating"
    assert len(runner.jobs) == 1
    runner.run_next()
    ready = client.get(f"/api/v1/practice/{retry_data['practiceId']}").json()["data"]
    assert ready["generationStatus"] == "ready"
    assert ready["questions"]

    history = client.get(
        "/api/v1/practice/history", params={"studentId": "stu_bg_fail"}
    ).json()["data"]["sessions"]
    by_id = {item["practiceId"]: item for item in history}
    assert by_id[practice_id]["generationStatus"] == "failed"
    assert by_id[retry_data["practiceId"]]["generationStatus"] == "ready"
    assert (
        client.post("/api/v1/practice/generate", json=payload).status_code == 429
    )


def test_background_chapter_exam_generating_in_history(
    deferred: tuple[TestClient, _DeferredRunner],
) -> None:
    """章节考试出题中/待作答进入考试记录（不混入练习记录）。"""
    client, runner = deferred
    payload = {
        "studentId": "stu_bg_exam",
        "courseTitle": "课程",
        "videos": [{"videoId": "v1", "title": "视频1", "summary": "摘要" * 10}],
    }
    response = client.post("/api/v1/practice/chapter-exam", json=payload)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["sessionType"] == "chapter_exam"
    assert data["generationStatus"] == "generating"
    assert data["questions"] == []

    history = client.get(
        "/api/v1/practice/history",
        params={"studentId": "stu_bg_exam", "sessionType": "chapter_exam"},
    ).json()["data"]["sessions"]
    assert [item["practiceId"] for item in history] == [data["practiceId"]]
    assert history[0]["generationStatus"] == "generating"
    assert history[0]["status"] == "in_progress"
    assert history[0]["sessionType"] == "chapter_exam"
    practice_history = client.get(
        "/api/v1/practice/history",
        params={"studentId": "stu_bg_exam", "sessionType": "practice"},
    ).json()["data"]["sessions"]
    assert practice_history == []

    runner.run_next()
    detail = client.get(f"/api/v1/practice/{data['practiceId']}").json()["data"]
    assert detail["generationStatus"] == "ready"
    assert detail["questions"]
    history = client.get(
        "/api/v1/practice/history",
        params={"studentId": "stu_bg_exam", "sessionType": "chapter_exam"},
    ).json()["data"]["sessions"]
    assert history[0]["generationStatus"] == "ready"
    assert history[0]["questionCount"] == len(detail["questions"])


def test_background_generation_persists_skipped_video_warnings(
    deferred: tuple[TestClient, _DeferredRunner],
) -> None:
    """缺失课件的视频警告在预占时写入，生成中/完成后都能读到。"""
    client, runner = deferred
    expected = [
        {
            "videoId": "missing",
            "code": "VIDEO_CONTENT_MISSING",
            "message": "该视频暂无讲解内容，已跳过",
        }
    ]
    data = client.post(
        "/api/v1/practice/generate",
        json={
            "studentId": "stu_bg_warn",
            "videos": [{"videoId": "v1"}, {"videoId": "missing"}],
        },
    ).json()["data"]
    assert data["generationStatus"] == "generating"
    assert data["warnings"] == expected
    detail = client.get(f"/api/v1/practice/{data['practiceId']}").json()["data"]
    assert detail["warnings"] == expected
    runner.run_next()
    detail = client.get(f"/api/v1/practice/{data['practiceId']}").json()["data"]
    assert detail["generationStatus"] == "ready"
    assert detail["warnings"] == expected


def test_recover_stale_generations_on_startup(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """服务重启清理残留 generating 会话并释放次数额度。"""
    from sqlalchemy.orm import sessionmaker

    from contexts.self_practice.interface import dependencies

    repo = SqlPracticeRepository(session=session)
    repo.create_session(
        practice_id="pr_stale",
        student_id="stu_stale",
        session_type=SessionType.PRACTICE,
        course_id=None,
        course_title="课程",
        chapter_id=None,
        video_ids=["v1"],
        generation_state="generating",
    )
    repo.commit()
    factory = sessionmaker(
        bind=session.get_bind(), autoflush=False, autocommit=False, future=True
    )
    monkeypatch.setattr(dependencies, "SessionLocal", factory)
    assert dependencies.recover_stale_generations() == 1
    session.expire_all()
    row = session.get(PracticeSession, "pr_stale")
    assert row is not None
    assert row.generation_state == "failed"
    assert row.generation_error == "服务重启导致出题中断，请重新出题"
    assert repo.count_today(student_id="stu_stale", session_type=SessionType.PRACTICE) == 0
    assert dependencies.recover_stale_generations() == 0
