"""课时笔记单测（2026-12-15 组长批准，决策 D-24）。

覆盖三层：
- infrastructure：笔记仓储（upsert 每小节一条、空内容清空、未知视频、
  列表联表标题与学员隔离）；
- application：用例（未写过返回空笔记 / 未知视频 404 / 列表直通）；
- interface：三个接口——登录门槛、`contentMd` 字段契约、`70009` 错误码，
  以及 D-24 的关键口径：**不购课也能读写与列出自己的笔记**。
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.handlers import register_exception_handlers
from contexts.platform.application.service import (
    GetLessonNoteUseCase,
    ListMyNotesUseCase,
    SaveLessonNoteUseCase,
)
from contexts.platform.domain.models import LessonNote, LessonNoteSummary
from contexts.platform.infrastructure.learning_repository import SqlLearningRepository
from contexts.platform.interface.dependencies import (
    get_get_lesson_note_use_case,
    get_list_my_notes_use_case,
    get_save_lesson_note_use_case,
)
from contexts.platform.interface.routes import auth_router, me_router
from shared.common.exception.codes import ErrorCode
from shared.common.exception.exceptions import NotFoundError
from shared.infrastructure.auth.passwords import hash_password
from shared.infrastructure.db import get_session
from shared.infrastructure.db.models import Chapter, Course, Student, Video

STUDENT_ID = "stu_1001"
DEMO_MOBILE = "13800000000"
DEMO_PASSWORD = "stu123"
DEMO_PASSWORD_HASH = hash_password(DEMO_PASSWORD)


@dataclass
class Api:
    client: TestClient
    app: FastAPI
    session: Session
    token: str


def _seed(session: Session) -> None:
    """与进度测试同构的最小目录：一门课 / 一章 / 两节 + 演示学员。**故意不种子购课**——
    笔记接口只认登录（D-24），这里从数据层面证明「未购课也能记笔记」。"""
    session.add_all(
        [
            Course(course_id="course_001", title="机器学习入门", listed=False),
            Chapter(
                chapter_id="chap_001", course_id="course_001", title="第 1 章 机器学习基础"
            ),
            Video(
                video_id="vid_01",
                chapter_id="chap_001",
                course_id="course_001",
                title="1.1 机器学习概述与监督学习",
                duration_seconds=1500,
            ),
            Video(
                video_id="vid_02",
                chapter_id="chap_001",
                course_id="course_001",
                title="1.2 过拟合与正则化",
                duration_seconds=1800,
            ),
            Student(
                student_id=STUDENT_ID,
                mobile=DEMO_MOBILE,
                password_hash=DEMO_PASSWORD_HASH,
                role="student",
                status="active",
                login_times=0,
            ),
        ]
    )
    session.commit()


# ------------------------------------------------------------------ infrastructure


@pytest.fixture
def repo(session: Session) -> SqlLearningRepository:
    _seed(session)
    return SqlLearningRepository(session)


def test_save_upserts_one_note_per_video(repo) -> None:
    first = repo.save_lesson_note(
        student_id=STUDENT_ID, video_id="vid_01", content_md="# 监督学习\n- 有标签"
    )
    assert first is not None
    assert first.content_md == "# 监督学习\n- 有标签"
    assert first.chapter_id == "chap_001"

    second = repo.save_lesson_note(
        student_id=STUDENT_ID, video_id="vid_01", content_md="改后的笔记"
    )

    assert second is not None
    assert second.content_md == "改后的笔记"
    assert second.updated_at >= first.updated_at
    rows = repo.list_lesson_notes(student_id=STUDENT_ID)
    assert len(rows) == 1  # 每一小节一条：更新而非新行
    assert rows[0].video_id == "vid_01"


def test_empty_content_clears_note_and_hides_from_list(repo) -> None:
    repo.save_lesson_note(student_id=STUDENT_ID, video_id="vid_01", content_md="有内容")
    cleared = repo.save_lesson_note(student_id=STUDENT_ID, video_id="vid_01", content_md="   ")

    assert cleared is not None
    assert cleared.content_md is None  # 空串清空 → 落 NULL
    assert repo.list_lesson_notes(student_id=STUDENT_ID) == ()


def test_save_lesson_note_unknown_video_returns_none(repo) -> None:
    assert (
        repo.save_lesson_note(student_id=STUDENT_ID, video_id="vid_404", content_md="x")
        is None
    )


def test_list_joins_titles_and_isolates_students(repo: SqlLearningRepository, session: Session) -> None:
    session.add(
        Student(
            student_id="stu_2002",
            mobile="13900000000",
            password_hash=DEMO_PASSWORD_HASH,
            role="student",
            status="active",
            login_times=0,
        )
    )
    session.commit()

    repo.save_lesson_note(student_id=STUDENT_ID, video_id="vid_01", content_md="我的第一节笔记")
    repo.save_lesson_note(student_id=STUDENT_ID, video_id="vid_02", content_md="我的第二节笔记")
    repo.save_lesson_note(student_id="stu_2002", video_id="vid_01", content_md="别人的笔记")

    notes = repo.list_lesson_notes(student_id=STUDENT_ID)

    assert {n.video_id for n in notes} == {"vid_01", "vid_02"}  # 看不到别人的
    top = notes[0]
    assert top.video_title == "1.2 过拟合与正则化"  # 按更新时间倒序
    assert top.chapter_title == "第 1 章 机器学习基础"
    assert top.course_title == "机器学习入门"


def test_get_lesson_note_returns_none_when_never_written(repo) -> None:
    assert repo.get_lesson_note(student_id=STUDENT_ID, video_id="vid_01") is None


# ------------------------------------------------------------------ domain


def test_lesson_note_to_api_uses_camel_case() -> None:
    note = LessonNote(video_id="vid_01", chapter_id="chap_001", content_md="# 标题")
    assert note.to_api()["videoId"] == "vid_01"
    assert note.to_api()["contentMd"] == "# 标题"
    assert note.to_api()["updatedAt"] is None


# ------------------------------------------------------------------ application


def test_get_lesson_note_use_case_returns_empty_note_not_404(repo) -> None:
    """没写过 → 空笔记（contentMd=None），前端渲染空编辑器，不 404。"""
    use_case = GetLessonNoteUseCase(learning=repo)
    note = use_case.execute(student_id=STUDENT_ID, video_id="vid_01")

    assert note.video_id == "vid_01"
    assert note.content_md is None


def test_save_lesson_note_use_case_unknown_video_is_404(repo) -> None:
    use_case = SaveLessonNoteUseCase(learning=repo)
    with pytest.raises(NotFoundError) as exc_info:
        use_case.execute(student_id=STUDENT_ID, video_id="vid_404", content_md="x")
    assert exc_info.value.code == ErrorCode.VIDEO_NOT_FOUND


def test_list_my_notes_use_case_passes_through(repo) -> None:
    repo.save_lesson_note(student_id=STUDENT_ID, video_id="vid_01", content_md="笔记")
    summaries = ListMyNotesUseCase(learning=repo).execute(student_id=STUDENT_ID)

    assert isinstance(summaries, tuple)
    assert summaries[0].content_md == "笔记"


# ------------------------------------------------------------------ interface


@pytest.fixture
def api(session: Session) -> Api:
    _seed(session)
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(auth_router, prefix="/api/v1/auth")
    app.include_router(me_router, prefix="/api/v1/me")
    app.dependency_overrides[get_session] = lambda: session

    login = TestClient(app).post(
        "/api/v1/auth/login", json={"mobile": DEMO_MOBILE, "password": DEMO_PASSWORD}
    )
    assert login.status_code == 200
    token = login.json()["data"]["token"]
    return Api(client=TestClient(app), app=app, session=session, token=token)


def _headers(api: Api) -> dict[str, str]:
    return {"Authorization": f"Bearer {api.token}"}


def test_note_apis_require_login(session: Session, api: Api) -> None:
    assert api.client.get("/api/v1/me/videos/vid_01/note").status_code == 401
    assert api.client.put("/api/v1/me/videos/vid_01/note", json={}).status_code == 401
    assert api.client.get("/api/v1/me/notes").status_code == 401


def test_note_roundtrip_without_purchase(session: Session, api: Api) -> None:
    """D-24 核心口径：**不购课**也能记 / 读笔记（fixture 没有种子任何购课记录）。"""
    empty = api.client.get("/api/v1/me/videos/vid_01/note", headers=_headers(api))
    assert empty.status_code == 200
    assert empty.json()["data"]["contentMd"] is None

    saved = api.client.put(
        "/api/v1/me/videos/vid_01/note",
        json={"contentMd": "# 监督学习\n- 有标签"},
        headers=_headers(api),
    )
    assert saved.status_code == 200
    assert saved.json()["data"]["contentMd"] == "# 监督学习\n- 有标签"
    assert saved.json()["data"]["videoId"] == "vid_01"

    loaded = api.client.get("/api/v1/me/videos/vid_01/note", headers=_headers(api))
    assert loaded.json()["data"]["contentMd"] == "# 监督学习\n- 有标签"


def test_save_note_unknown_video_is_404_70009(session: Session, api: Api) -> None:
    response = api.client.put(
        "/api/v1/me/videos/vid_404/note",
        json={"contentMd": "x"},
        headers=_headers(api),
    )

    assert response.status_code == 404
    assert response.json()["code"] == 70009


def test_my_notes_api_lists_with_titles(session: Session, api: Api) -> None:
    api.client.put(
        "/api/v1/me/videos/vid_01/note",
        json={"contentMd": "第一节笔记"},
        headers=_headers(api),
    )
    api.client.put(
        "/api/v1/me/videos/vid_02/note",
        json={"contentMd": "第二节笔记"},
        headers=_headers(api),
    )

    response = api.client.get("/api/v1/me/notes", headers=_headers(api))

    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["total"] == 2
    assert {item["videoTitle"] for item in payload["items"]} == {
        "1.1 机器学习概述与监督学习",
        "1.2 过拟合与正则化",
    }
    assert all(item["courseTitle"] == "机器学习入门" for item in payload["items"])


def test_clear_note_via_empty_content(session: Session, api: Api) -> None:
    headers = _headers(api)
    api.client.put(
        "/api/v1/me/videos/vid_01/note", json={"contentMd": "先写点"}, headers=headers
    )
    cleared = api.client.put(
        "/api/v1/me/videos/vid_01/note", json={"contentMd": ""}, headers=headers
    )

    assert cleared.status_code == 200
    assert cleared.json()["data"]["contentMd"] is None
    assert api.client.get("/api/v1/me/notes", headers=headers).json()["data"]["total"] == 0


def test_note_content_over_limit_is_422(session: Session, api: Api) -> None:
    response = api.client.put(
        "/api/v1/me/videos/vid_01/note",
        json={"contentMd": "字" * 20001},
        headers=_headers(api),
    )

    assert response.status_code == 422
