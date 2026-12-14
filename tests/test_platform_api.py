"""interface 层单测：课程目录与学员登录四个接口（组长维护）。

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
from shared.infrastructure.auth.passwords import hash_password
from shared.infrastructure.db import get_session
from shared.infrastructure.db.models import Chapter, Course, Student, Video

COURSES_URL = "/api/v1/catalog/courses"
HOME_URL = "/api/v1/catalog/home"
CATEGORIES_URL = "/api/v1/catalog/categories"
LOGIN_URL = "/api/v1/auth/login"
DEMO_ACCOUNTS_URL = "/api/v1/auth/demo-accounts"

DEMO_MOBILE = "13800000000"
DEMO_PASSWORD = "stu123"
# bcrypt 一次约 0.3 秒，模块级算一次就够
DEMO_PASSWORD_HASH = hash_password(DEMO_PASSWORD)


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
    # 演示学员账号（决策 D-19）：登录用手机号 + 口令，库里只存 bcrypt 哈希
    session.add(
        Student(
            student_id="stu_1001",
            mobile=DEMO_MOBILE,
            password_hash=DEMO_PASSWORD_HASH,
            role="student",
            status="active",
            display_name="学员 · 张同学",
            login_times=0,
        )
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


def test_home_catalog_returns_all_listed_courses_and_subjects_at_once(api: Api) -> None:
    resp = api.client.get(HOME_URL)

    body = resp.json()
    assert resp.status_code == 200
    assert body["code"] == int(ErrorCode.OK)
    data = body["data"]
    # 首页不再分页，也不能把联调课程（listed=False）带出来。
    listed_ids = {
        row.course_id for row in api.session.query(Course).filter(Course.listed.is_(True)).all()
    }
    assert {item["courseId"] for item in data["items"]} == listed_ids
    assert "total" not in data and "pageSize" not in data
    assert data["subjects"] == ["人工智能", "后端开发", "数据库开发"]


def test_get_course_by_id_returns_unlisted_course_card(api: Api) -> None:
    resp = api.client.get(f"{COURSES_URL}/course_001")

    body = resp.json()
    assert resp.status_code == 200
    assert body["code"] == int(ErrorCode.OK)
    assert body["data"]["courseId"] == "course_001"
    assert body["data"]["title"] == "机器学习入门"


def test_get_unknown_course_returns_404_and_70006(api: Api) -> None:
    resp = api.client.get(f"{COURSES_URL}/not-exist")

    assert resp.status_code == 404
    assert resp.json()["code"] == int(ErrorCode.COURSE_NOT_FOUND)


def test_local_course_falls_back_to_chapter_and_video_aggregation(api: Api) -> None:
    resp = api.client.get(COURSES_URL)

    local = next(item for item in resp.json()["data"]["items"] if item["courseId"] == "course_005")
    assert local["lessonNum"] == 2
    assert local["durationSeconds"] == 3300
    assert local["chapterCount"] == 1
    assert local["videoCount"] == 2


def test_zero_lesson_num_is_reported_as_zero(api: Api) -> None:
    resp = api.client.get(COURSES_URL)

    zero = next(item for item in resp.json()["data"]["items"] if item["courseId"] == "course_004")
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


# ------------------------------------------------------------------ 学员登录


def test_login_with_mobile_and_password_returns_token(api: Api) -> None:
    resp = api.client.post(LOGIN_URL, json={"mobile": DEMO_MOBILE, "password": DEMO_PASSWORD})

    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == int(ErrorCode.OK)

    data = body["data"]
    assert set(data) == {"token", "user", "expiresIn"}
    assert data["token"]
    assert data["expiresIn"] == 24 * 3600
    assert data["user"] == {
        "studentId": "stu_1001",
        "mobile": "138****0000",
        "displayName": "学员 · 张同学",
        "role": "student",
        "avatar": None,
        "vipLevel": 0,
    }
    # 登录响应不回显口令
    assert "password" not in str(data)


def test_login_with_wrong_password_returns_70001(api: Api) -> None:
    resp = api.client.post(LOGIN_URL, json={"mobile": DEMO_MOBILE, "password": "wrong"})

    assert resp.status_code == 401
    body = resp.json()
    assert body["code"] == int(ErrorCode.AUTH_INVALID_CREDENTIALS)
    assert body["data"] is None


def test_login_with_unknown_account_returns_70001(api: Api) -> None:
    resp = api.client.post(LOGIN_URL, json={"mobile": "13900000000", "password": DEMO_PASSWORD})

    assert resp.status_code == 401
    assert resp.json()["code"] == int(ErrorCode.AUTH_INVALID_CREDENTIALS)


def test_login_error_message_does_not_reveal_account_existence(api: Api) -> None:
    """账号不存在与口令错误：同一句提示，不泄露账号是否存在。"""
    wrong_password = api.client.post(LOGIN_URL, json={"mobile": DEMO_MOBILE, "password": "wrong"})
    unknown_account = api.client.post(
        LOGIN_URL, json={"mobile": "13900000000", "password": DEMO_PASSWORD}
    )

    assert wrong_password.json()["message"] == unknown_account.json()["message"]


def test_login_with_blank_mobile_returns_10001(api: Api) -> None:
    resp = api.client.post(LOGIN_URL, json={"mobile": "   ", "password": DEMO_PASSWORD})

    assert resp.status_code == 422
    assert resp.json()["code"] == int(ErrorCode.VALIDATION_ERROR)


def test_login_with_illegal_mobile_format_returns_10001(api: Api) -> None:
    resp = api.client.post(LOGIN_URL, json={"mobile": "123", "password": DEMO_PASSWORD})

    assert resp.status_code == 422
    assert resp.json()["code"] == int(ErrorCode.VALIDATION_ERROR)


def test_login_without_body_returns_10001(api: Api) -> None:
    resp = api.client.post(LOGIN_URL, json={})

    assert resp.status_code == 422
    assert resp.json()["code"] == int(ErrorCode.VALIDATION_ERROR)


def test_login_with_disabled_account_returns_70005(api: Api) -> None:
    row = api.session.query(Student).filter(Student.student_id == "stu_1001").one()
    row.status = "disabled"
    api.session.commit()

    resp = api.client.post(LOGIN_URL, json={"mobile": DEMO_MOBILE, "password": DEMO_PASSWORD})

    assert resp.status_code == 403
    assert resp.json()["code"] == int(ErrorCode.AUTH_ACCOUNT_DISABLED)


def test_demo_accounts_lists_only_student_account(api: Api) -> None:
    resp = api.client.get(DEMO_ACCOUNTS_URL)

    body = resp.json()
    assert body["code"] == int(ErrorCode.OK)
    accounts = body["data"]["accounts"]
    # 2026-12-11 用户决定：演示账号只保留学员，不做老师端 / 管理端
    assert [account["studentId"] for account in accounts] == ["stu_1001"]
    assert [account["role"] for account in accounts] == ["student"]
    # 演示环境故意公开口令，方便登录页一键填充
    assert accounts[0]["password"] == "stu123"
    # 手机号一律脱敏
    assert accounts[0]["mobileMasked"] == "138****0000"


@pytest.mark.parametrize("mobile", ["13900001001", "13800001002"])
def test_other_accounts_can_no_longer_log_in(api: Api, mobile: str) -> None:
    resp = api.client.post(LOGIN_URL, json={"mobile": mobile, "password": "whatever"})

    assert resp.status_code == 401
    assert resp.json()["code"] == int(ErrorCode.AUTH_INVALID_CREDENTIALS)
