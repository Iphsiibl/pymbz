"""interface 层单测：课程目录与演示登录四个接口（组长维护）。

`api/routes/catalog.py` / `api/routes/auth.py` 归组长聚合，
这里自建 app + 依赖覆盖做接口测试，不改 `api/`。
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.handlers import register_exception_handlers
from contexts.platform.interface.routes import auth_router, catalog_router
from shared.common.exception.codes import ErrorCode
from shared.infrastructure.db import get_session
from shared.infrastructure.db.models import Chapter, Course, Video

COURSES_URL = "/api/v1/catalog/courses"
CATEGORIES_URL = "/api/v1/catalog/categories"
LOGIN_URL = "/api/v1/auth/login"
DEMO_ACCOUNTS_URL = "/api/v1/auth/demo-accounts"


@dataclass
class Api:
    client: TestClient
    app: FastAPI
    session: Session


def _seed(session: Session) -> None:
    session.add_all(
        [
            # 联调课程：有章节与视频，但 listed=False —— 不出现在主页列表
            Course(
                course_id="course_001",
                title="机器学习入门",
                subject_level1="人工智能",
                subject_level2="机器学习",
                description="分组项目联调用示例课程",
                cover_url="/covers/ai-ml.jpg",
                lesson_num=None,
                duration_seconds=None,
                listed=False,
            ),
            # 上游快照课程：课时数与时长来自上游字段
            Course(
                course_id="course_002",
                title="第五模块: Transformer热身赛",
                subject_level1="人工智能",
                subject_level2="大模型算法开发岗",
                description="本模块是 Transformer 模型的入门启蒙内容",
                cover_url="/covers/upstream/c1-transformer.jpg",
                lesson_num=8,
                duration_seconds=5293,
                listed=True,
            ),
            Course(
                course_id="course_003",
                title="JavaSE 第一部分",
                subject_level1="后端开发",
                subject_level2="Java基础",
                description="本阶段数据Java的入门阶段",
                cover_url="/covers/upstream/c7-java-basics.jpg",
                lesson_num=42,
                duration_seconds=34026,
                listed=True,
            ),
            # 课时数为 0：如实返回 0（前端显示「暂无课时」）
            Course(
                course_id="course_004",
                title="第十一模块：LangChain与Agent全栈实战",
                subject_level1=None,
                subject_level2=None,
                description=None,
                cover_url=None,
                lesson_num=0,
                duration_seconds=0,
                listed=True,
            ),
            # 上游 duration 为 null（如 MYSQL技术）：如实返回 null，**不编造 0**
            Course(
                course_id="course_006",
                title="MYSQL技术",
                subject_level1="数据库开发",
                subject_level2="数据库与JDBC",
                description="上游没有给时长",
                cover_url="/covers/upstream/c19-mysql.jpg",
                lesson_num=20,
                duration_seconds=None,
                listed=True,
            ),
            # 本地课程：没有上游课时/时长字段，沿用章节 / 视频聚合结果
            Course(
                course_id="course_005",
                title="本地课程",
                subject_level1="后端开发",
                subject_level2="Java基础",
                description="本地课程没有上游课时与时长字段",
                cover_url=None,
                lesson_num=None,
                duration_seconds=None,
                listed=True,
            ),
        ]
    )
    session.flush()
    session.add(Chapter(chapter_id="chap_001", course_id="course_001", title="第 1 章"))
    session.add(Chapter(chapter_id="chap_005", course_id="course_005", title="第 1 章"))
    session.flush()
    session.add_all(
        [
            Video(
                video_id="vid_01",
                chapter_id="chap_001",
                course_id="course_001",
                title="1.1 概述",
                duration_seconds=1500,
            ),
            Video(
                video_id="vid_02",
                chapter_id="chap_005",
                course_id="course_005",
                title="1.1 概述",
                duration_seconds=1500,
            ),
            Video(
                video_id="vid_03",
                chapter_id="chap_005",
                course_id="course_005",
                title="1.2 过拟合",
                duration_seconds=1800,
            ),
        ]
    )
    session.commit()


@pytest.fixture
def api(session: Session) -> Api:
    _seed(session)
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(catalog_router, prefix="/api/v1/catalog")
    app.include_router(auth_router, prefix="/api/v1/auth")
    app.dependency_overrides[get_session] = lambda: session
    return Api(client=TestClient(app), app=app, session=session)


# ------------------------------------------------------------------ 课程列表


def test_list_courses_returns_contract_envelope(api: Api) -> None:
    resp = api.client.get(COURSES_URL)

    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == int(ErrorCode.OK)
    assert body["message"] == "ok"

    data = body["data"]
    assert set(data) == {"items", "total", "page", "pageSize", "totalPages"}
    assert data["total"] == 5
    assert data["page"] == 1
    assert data["pageSize"] == 9
    assert data["totalPages"] == 1

    first = data["items"][0]
    assert set(first) == {
        "courseId",
        "title",
        "subjectLevel1",
        "subjectLevel2",
        "description",
        "coverUrl",
        "lessonNum",
        "chapterCount",
        "videoCount",
        "durationSeconds",
    }
    assert first["courseId"] == "course_002"
    assert first["title"] == "第五模块: Transformer热身赛"
    assert first["coverUrl"] == "/covers/upstream/c1-transformer.jpg"
    assert first["subjectLevel1"] == "人工智能"
    assert first["subjectLevel2"] == "大模型算法开发岗"
    # 上游课程的课时数与时长如实返回
    assert first["lessonNum"] == 8
    assert first["durationSeconds"] == 5293
    # 上游快照里没有章节 / 视频，不编造
    assert first["chapterCount"] == 0
    assert first["videoCount"] == 0


def test_list_courses_excludes_unlisted_demo_course(api: Api) -> None:
    resp = api.client.get(COURSES_URL)

    course_ids = [item["courseId"] for item in resp.json()["data"]["items"]]
    assert "course_001" not in course_ids


def test_local_course_falls_back_to_chapter_and_video_aggregation(api: Api) -> None:
    resp = api.client.get(COURSES_URL)

    local = next(
        item for item in resp.json()["data"]["items"] if item["courseId"] == "course_005"
    )
    assert local["lessonNum"] == 2
    assert local["durationSeconds"] == 3300
    assert local["chapterCount"] == 1
    assert local["videoCount"] == 2


def test_zero_lesson_num_is_reported_as_zero(api: Api) -> None:
    resp = api.client.get(COURSES_URL)

    zero = next(
        item for item in resp.json()["data"]["items"] if item["courseId"] == "course_004"
    )
    assert zero["lessonNum"] == 0
    assert zero["durationSeconds"] == 0


def test_null_upstream_duration_is_reported_as_null(api: Api) -> None:
    """上游 duration 为 null 时如实返回 null，**不编造 0**（前端显示「暂无时长」）。"""
    resp = api.client.get(COURSES_URL)

    item = next(
        entry for entry in resp.json()["data"]["items"] if entry["courseId"] == "course_006"
    )
    assert item["lessonNum"] == 20
    assert item["durationSeconds"] is None


def test_list_courses_filters_by_level1(api: Api) -> None:
    resp = api.client.get(COURSES_URL, params={"level1": "人工智能"})

    data = resp.json()["data"]
    assert data["total"] == 1
    assert [item["courseId"] for item in data["items"]] == ["course_002"]


def test_list_courses_filters_by_level2(api: Api) -> None:
    resp = api.client.get(COURSES_URL, params={"level1": "后端开发", "level2": "Java基础"})

    data = resp.json()["data"]
    assert data["total"] == 2
    assert [item["courseId"] for item in data["items"]] == ["course_003", "course_005"]


def test_list_courses_searches_keyword_in_title_and_description(api: Api) -> None:
    resp = api.client.get(COURSES_URL, params={"keyword": "Transformer"})

    data = resp.json()["data"]
    assert data["total"] == 1
    assert data["items"][0]["courseId"] == "course_002"


def test_list_courses_without_match_returns_empty_page(api: Api) -> None:
    resp = api.client.get(COURSES_URL, params={"keyword": "不存在的课程"})

    data = resp.json()["data"]
    assert data["total"] == 0
    assert data["items"] == []
    assert data["totalPages"] == 1


def test_list_courses_paginates(api: Api) -> None:
    resp = api.client.get(COURSES_URL, params={"page": 2, "pageSize": 1})

    data = resp.json()["data"]
    assert data["total"] == 5
    assert data["page"] == 2
    assert data["pageSize"] == 1
    assert data["totalPages"] == 5
    assert [item["courseId"] for item in data["items"]] == ["course_003"]


def test_list_courses_rejects_out_of_range_page_size(api: Api) -> None:
    resp = api.client.get(COURSES_URL, params={"pageSize": 999})

    assert resp.status_code == 422
    assert resp.json()["code"] == int(ErrorCode.VALIDATION_ERROR)


# ------------------------------------------------------------------ 分类导航


def test_list_categories_returns_level1_with_children(api: Api) -> None:
    resp = api.client.get(CATEGORIES_URL)

    body = resp.json()
    assert body["code"] == int(ErrorCode.OK)
    categories = body["data"]["categories"]
    # 联调课程（listed=False）的「机器学习」分类不进导航
    # 二级分类按上游分类树顺序排（Java基础 → JavaEE → 框架技术 → …）
    assert categories == [
        {"level1": "人工智能", "children": ["大模型算法开发岗"]},
        {"level1": "后端开发", "children": ["Java基础"]},
        {"level1": "数据库开发", "children": ["数据库与JDBC"]},
    ]


# ------------------------------------------------------------------ 演示登录


def test_login_with_demo_account_returns_token(api: Api) -> None:
    resp = api.client.post(LOGIN_URL, json={"username": "stu_1001", "password": "stu123"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == int(ErrorCode.OK)

    data = body["data"]
    assert set(data) == {"token", "user", "expiresIn"}
    assert data["token"]
    assert data["expiresIn"] == 24 * 3600
    assert data["user"] == {
        "accountId": "acc_stu_1001",
        "username": "stu_1001",
        "displayName": "学员 · 张同学",
        "role": "student",
    }
    # 登录响应不回显口令
    assert "password" not in str(data)


def test_login_with_wrong_password_returns_70001(api: Api) -> None:
    resp = api.client.post(LOGIN_URL, json={"username": "stu_1001", "password": "wrong"})

    assert resp.status_code == 401
    body = resp.json()
    assert body["code"] == int(ErrorCode.AUTH_INVALID_CREDENTIALS)
    assert body["data"] is None


def test_login_with_unknown_account_returns_70001(api: Api) -> None:
    resp = api.client.post(LOGIN_URL, json={"username": "nobody", "password": "stu123"})

    assert resp.status_code == 401
    assert resp.json()["code"] == int(ErrorCode.AUTH_INVALID_CREDENTIALS)


def test_login_with_blank_username_returns_10001(api: Api) -> None:
    resp = api.client.post(LOGIN_URL, json={"username": "   ", "password": "stu123"})

    assert resp.status_code == 422
    assert resp.json()["code"] == int(ErrorCode.VALIDATION_ERROR)


def test_login_without_body_returns_10001(api: Api) -> None:
    resp = api.client.post(LOGIN_URL, json={})

    assert resp.status_code == 422
    assert resp.json()["code"] == int(ErrorCode.VALIDATION_ERROR)


def test_demo_accounts_lists_only_student_account(api: Api) -> None:
    resp = api.client.get(DEMO_ACCOUNTS_URL)

    body = resp.json()
    assert body["code"] == int(ErrorCode.OK)
    accounts = body["data"]["accounts"]
    # 2026-12-11 用户决定：演示账号只保留学员，不做老师端 / 管理端
    assert [account["username"] for account in accounts] == ["stu_1001"]
    assert [account["role"] for account in accounts] == ["student"]
    # 演示环境故意公开口令，方便登录页一键填充
    assert accounts[0]["password"] == "stu123"


@pytest.mark.parametrize("username", ["tea_1001", "adm_1001"])
def test_removed_demo_accounts_can_no_longer_log_in(api: Api, username: str) -> None:
    resp = api.client.post(
        LOGIN_URL, json={"username": username, "password": f"{username}_pass"}
    )

    assert resp.status_code == 401
    assert resp.json()["code"] == int(ErrorCode.AUTH_INVALID_CREDENTIALS)
