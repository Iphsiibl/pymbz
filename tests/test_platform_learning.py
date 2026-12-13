"""「我的课程 / 个人中心」单测（组长维护）。

覆盖三层：
- infrastructure：本地学习数据仓储（进度 / 时长 / 练习统计）与**已购口径**（决策 D-20）；
- application：用例（页码归一、关键词归一、档案拼装）；
- interface：两个接口的鉴权与契约字段。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.handlers import register_exception_handlers
from contexts.platform.application.service import (
    GetMyProfileUseCase,
    ListMyCoursesUseCase,
)
from contexts.platform.domain.models import (
    LearningSnapshot,
    MyCourseCard,
    MyCoursePage,
)
from contexts.platform.infrastructure.learning_repository import SqlLearningRepository
from contexts.platform.infrastructure.purchase_repository import SqlCoursePurchaseRepository
from contexts.platform.infrastructure.student_repository import SqlStudentAccountRepository
from contexts.platform.interface.routes import auth_router, me_router
from shared.common.enums import PurchaseStatus
from shared.common.exception.codes import ErrorCode
from shared.common.exception.exceptions import AuthTokenInvalidError, NotFoundError
from shared.common.util.date_util import utc_now_naive
from shared.infrastructure.auth.passwords import hash_password
from shared.infrastructure.auth.tokens import JwtTokenService
from shared.infrastructure.db import get_session
from shared.infrastructure.db.models import (
    Chapter,
    Course,
    PracticeAnswer,
    PracticeSession,
    Student,
    StudentCoursePurchase,
    StudentVideoProgress,
    Video,
)

COURSES_URL = "/api/v1/me/courses"
PROFILE_URL = "/api/v1/me/profile"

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
    now = utc_now_naive()
    session.add_all(
        [
            Course(
                course_id="course_001",
                title="机器学习入门",
                subject_level1="人工智能",
                subject_level2="机器学习",
                description="联调课程",
                cover_url="/covers/ai-ml.jpg",
                lesson_num=None,
                duration_seconds=None,
                listed=False,
            ),
            Course(
                course_id="course_002",
                title="第五模块: Transformer热身赛",
                subject_level1="人工智能",
                subject_level2="大模型算法开发岗",
                description="上游课程",
                cover_url="/covers/upstream/c1-transformer.jpg",
                lesson_num=8,
                duration_seconds=5293,
                listed=True,
            ),
            # 有学习记录但**未购**的课：改按已购口径（决策 D-20）后不出现在我的课程里
            Course(
                course_id="course_003",
                title="JavaSE 零基础",
                subject_level1="后端开发",
                subject_level2="Java基础",
                description="只学过、没买",
                lesson_num=10,
                duration_seconds=3600,
                listed=True,
            ),
        ]
    )
    session.add_all(
        [
            Chapter(chapter_id="chap_001", course_id="course_001", title="第 1 章"),
            Chapter(chapter_id="chap_002", course_id="course_002", title="第 2 章"),
            Chapter(chapter_id="chap_003", course_id="course_003", title="第 3 章"),
        ]
    )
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
                chapter_id="chap_001",
                course_id="course_001",
                title="1.2 过拟合",
                duration_seconds=1800,
            ),
            Video(
                video_id="vid_03",
                chapter_id="chap_002",
                course_id="course_002",
                title="2.1 热身",
                duration_seconds=600,
            ),
            Video(
                video_id="vid_04",
                chapter_id="chap_003",
                course_id="course_003",
                title="3.1 入门",
                duration_seconds=900,
            ),
        ]
    )
    session.add_all(
        [
            # 已完成的两个视频（今天）
            StudentVideoProgress(
                student_id=STUDENT_ID,
                video_id="vid_01",
                chapter_id="chap_001",
                completed_at=now,
            ),
            StudentVideoProgress(
                student_id=STUDENT_ID,
                video_id="vid_02",
                chapter_id="chap_001",
                completed_at=now,
            ),
            # 只登记没完成的视频：算「有学习记录」但不算完成
            StudentVideoProgress(
                student_id=STUDENT_ID,
                video_id="vid_03",
                chapter_id="chap_002",
                completed_at=None,
            ),
            # 未购课程的学习记录：不影响已购口径
            StudentVideoProgress(
                student_id=STUDENT_ID,
                video_id="vid_04",
                chapter_id="chap_003",
                completed_at=now,
            ),
        ]
    )
    # 购课记录（决策 D-20）：course_001 / course_002 已购，course_003 未购
    session.add_all(
        [
            StudentCoursePurchase(
                student_id=STUDENT_ID,
                course_id="course_001",
                status=PurchaseStatus.ACTIVE,
            ),
            StudentCoursePurchase(
                student_id=STUDENT_ID,
                course_id="course_002",
                status=PurchaseStatus.ACTIVE,
            ),
        ]
    )
    session.add(
        PracticeSession(
            practice_id="prac_001",
            student_id=STUDENT_ID,
            course_id="course_001",
            session_type="practice",
            status="graded",
            started_at=now,
            submitted_at=now,
        )
    )
    session.add_all(
        [
            PracticeAnswer(
                answer_id="ans_001",
                practice_id="prac_001",
                question_id="q_001",
                student_id=STUDENT_ID,
                answer_content={"text": "A"},
                is_correct=True,
                score=5,
                answered_at=now,
            ),
            PracticeAnswer(
                answer_id="ans_002",
                practice_id="prac_001",
                question_id="q_002",
                student_id=STUDENT_ID,
                answer_content={"text": "B"},
                is_correct=False,
                score=0,
                answered_at=now,
            ),
        ]
    )
    # 演示学员账号（决策 D-19）：登录手机号 + 口令，库里只存 bcrypt 哈希
    session.add(
        Student(
            student_id=STUDENT_ID,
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
    app.include_router(me_router, prefix="/api/v1/me")
    app.include_router(auth_router, prefix="/api/v1/auth")
    app.dependency_overrides[get_session] = lambda: session

    # 走真实登录流程取 token：用接口层的真实签发流程，测试才算端到端
    login = TestClient(app).post(
        "/api/v1/auth/login", json={"mobile": DEMO_MOBILE, "password": DEMO_PASSWORD}
    )
    assert login.status_code == 200
    token = login.json()["data"]["token"]

    return Api(client=TestClient(app), app=app, session=session, token=token)


def _headers(api: Api) -> dict[str, str]:
    return {"Authorization": f"Bearer {api.token}"}


# ------------------------------------------------------------------ infrastructure


def test_repository_lists_only_purchased_courses(session: Session) -> None:
    """「我的课程」按**已购**口径（决策 D-20）：有学习记录但未购的课不出现。"""
    _seed(session)
    repository = SqlLearningRepository(session)

    page = repository.list_my_courses(student_id=STUDENT_ID)

    assert page.total == 2
    assert {item.course_id for item in page.items} == {"course_001", "course_002"}


def test_repository_computes_progress_from_completed_videos(session: Session) -> None:
    _seed(session)
    repository = SqlLearningRepository(session)

    page = repository.list_my_courses(student_id=STUDENT_ID)
    card = next(item for item in page.items if item.course_id == "course_001")

    assert card.video_count == 2
    assert card.completed_video_count == 2
    assert card.progress_percent == 100
    # 只登记没完成的视频 → 进度 0%，不编造
    pending = next(item for item in page.items if item.course_id == "course_002")
    assert pending.video_count == 1
    assert pending.completed_video_count == 0
    assert pending.progress_percent == 0


def test_repository_returns_empty_page_without_purchases(session: Session) -> None:
    _seed(session)
    repository = SqlLearningRepository(session)

    page = repository.list_my_courses(student_id="stu_9999")

    assert page.total == 0
    assert page.items == ()


def test_repository_hides_cancelled_purchase_until_repurchase(session: Session) -> None:
    """退课（软删除）后立即从「我的课程」消失，再购课恢复——学习记录始终保留。"""
    _seed(session)
    repository = SqlLearningRepository(session)
    purchases = SqlCoursePurchaseRepository(session)

    purchases.cancel_purchase(student_id=STUDENT_ID, course_id="course_001")
    remaining = repository.list_my_courses(student_id=STUDENT_ID)
    assert {item.course_id for item in remaining.items} == {"course_002"}

    purchases.purchase(student_id=STUDENT_ID, course_id="course_001")
    restored = repository.list_my_courses(student_id=STUDENT_ID)
    assert {item.course_id for item in restored.items} == {"course_001", "course_002"}
    # 退课不动学习进度：course_001 的进度仍是 100%
    card = next(item for item in restored.items if item.course_id == "course_001")
    assert card.progress_percent == 100


def test_repository_snapshot_counts_study_time_and_practice(session: Session) -> None:
    _seed(session)
    repository = SqlLearningRepository(session)

    snapshot = repository.get_learning_snapshot(student_id=STUDENT_ID)

    # 已完成三个视频（course_001 两个 + 未购课程 course_003 一个）：1500 + 1800 + 900 秒
    assert snapshot.total_study_seconds == 4200
    assert snapshot.day_study_seconds == 4200
    assert snapshot.week_study_seconds == 4200
    assert snapshot.month_study_seconds == 4200
    assert snapshot.quarter_study_seconds == 4200
    assert snapshot.completed_video_count == 3
    assert snapshot.total_video_count == 4
    # 学情汇总的「在学课程数」仍是**学习记录口径**（含未购的 course_003），与「已购」不同
    assert snapshot.learning_course_count == 3
    assert snapshot.practice_count == 1
    assert snapshot.graded_answer_count == 2
    assert snapshot.correct_answer_count == 1
    assert snapshot.accuracy_percent == 50
    assert snapshot.last_active_at is not None


def test_repository_snapshot_excludes_empty_papers(session: Session) -> None:
    _seed(session)
    session.add(
        PracticeSession(practice_id="empty", student_id=STUDENT_ID, session_type="chapter_exam")
    )
    session.commit()
    snapshot = SqlLearningRepository(session).get_learning_snapshot(student_id=STUDENT_ID)
    assert snapshot.practice_count == 1


def test_repository_snapshot_is_empty_without_records(session: Session) -> None:
    _seed(session)
    repository = SqlLearningRepository(session)

    snapshot = repository.get_learning_snapshot(student_id="stu_9999")

    assert snapshot.total_study_seconds == 0
    assert snapshot.graded_answer_count == 0
    # 没有判分记录 → 正确率为 None，**不编造 0**
    assert snapshot.accuracy_percent is None
    assert snapshot.last_active_at is None


def test_repository_ignores_other_students_progress(session: Session) -> None:
    _seed(session)
    repository = SqlLearningRepository(session)

    snapshot = repository.get_learning_snapshot(student_id="stu_9999")

    assert snapshot.completed_video_count == 0
    assert snapshot.learning_course_count == 0


# ------------------------------------------------------------------ application


class FakeLearning:
    def __init__(self, page: MyCoursePage | None = None) -> None:
        self.page = page or MyCoursePage(items=(), total=0, page=1, page_size=8)
        self.snapshot = LearningSnapshot()
        self.calls: list[dict] = []

    def list_my_courses(self, **kwargs) -> MyCoursePage:
        self.calls.append(kwargs)
        return self.page

    def get_learning_snapshot(self, *, student_id: str) -> LearningSnapshot:
        self.snapshot = LearningSnapshot(learning_course_count=2, completed_video_count=5)
        return self.snapshot


def test_list_my_courses_use_case_normalizes_page_and_keyword() -> None:
    learning = FakeLearning()

    ListMyCoursesUseCase(learning=learning).execute(
        student_id=STUDENT_ID,
        keyword="   ",
        page=0,
        page_size=999,
    )

    call = learning.calls[0]
    assert call["page"] == 1
    assert call["page_size"] == 24
    assert call["keyword"] is None


def test_list_my_courses_use_case_keeps_keyword() -> None:
    learning = FakeLearning()

    ListMyCoursesUseCase(learning=learning).execute(
        student_id=STUDENT_ID, keyword="  机器学习 ", page=2, page_size=8
    )

    assert learning.calls[0]["keyword"] == "机器学习"
    assert learning.calls[0]["page"] == 2


def test_get_my_profile_use_case_fills_account_and_learning(session: Session) -> None:
    _seed(session)
    learning = FakeLearning()
    accounts = SqlStudentAccountRepository(session)
    accounts.record_login(STUDENT_ID)

    summary = GetMyProfileUseCase(learning=learning, accounts=accounts).execute(STUDENT_ID)

    assert summary.student_id == STUDENT_ID
    assert summary.display_name == "学员 · 张同学"
    assert summary.login_times == 1
    assert summary.last_login_at is not None
    # 手机号展示必须脱敏
    assert summary.mobile == "138****0000"
    # 本地没有这些数据 → 空值，**不编造**
    assert summary.avatar is None
    assert summary.class_id is None
    assert summary.school is None
    assert summary.sid is None
    assert summary.vip_level == 0
    assert summary.snapshot.learning_course_count == 2


def test_get_my_profile_use_case_raises_for_unknown_student(session: Session) -> None:
    _seed(session)
    use_case = GetMyProfileUseCase(
        learning=FakeLearning(), accounts=SqlStudentAccountRepository(session)
    )

    with pytest.raises(NotFoundError) as excinfo:
        use_case.execute("stu_9999")

    assert excinfo.value.code == ErrorCode.STUDENT_NOT_FOUND


def test_jwt_token_service_rejects_invalid_token() -> None:
    secret = "unit-test-secret-key-0123456789abcdef"
    service = JwtTokenService(secret=secret)

    with pytest.raises(AuthTokenInvalidError):
        service.decode("not-a-token")

    with pytest.raises(AuthTokenInvalidError):
        service.decode("")

    # 别的密钥签的令牌也认不出来
    other = JwtTokenService(secret="another-secret-key-0123456789abcdef")
    token = other.issue(student_id=STUDENT_ID, role="student", ttl_seconds=60)
    with pytest.raises(AuthTokenInvalidError):
        service.decode(token)


# ------------------------------------------------------------------ interface


def test_my_courses_requires_login(api: Api) -> None:
    resp = api.client.get(COURSES_URL)

    assert resp.status_code == 401
    assert resp.json()["code"] == int(ErrorCode.AUTH_TOKEN_REQUIRED)


def test_my_courses_rejects_invalid_token(api: Api) -> None:
    resp = api.client.get(COURSES_URL, headers={"Authorization": "Bearer broken-token"})

    assert resp.status_code == 401
    assert resp.json()["code"] == int(ErrorCode.AUTH_TOKEN_INVALID)


def test_my_courses_returns_contract_envelope(api: Api) -> None:
    resp = api.client.get(COURSES_URL, headers=_headers(api))

    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == int(ErrorCode.OK)

    data = body["data"]
    assert set(data) == {"items", "total", "page", "pageSize", "totalPages"}
    assert data["total"] == 2

    item = data["items"][0]
    assert set(item) == {
        "courseId",
        "title",
        "coverUrl",
        "description",
        "subjectLevel1",
        "subjectLevel2",
        "lessonNum",
        "durationSeconds",
        "chapterCount",
        "videoCount",
        "completedVideoCount",
        "progressPercent",
        "lastLearnedAt",
    }


def test_my_courses_filters_by_keyword(api: Api) -> None:
    resp = api.client.get(COURSES_URL, headers=_headers(api), params={"keyword": "Transformer"})

    data = resp.json()["data"]
    assert data["total"] == 1
    assert data["items"][0]["courseId"] == "course_002"


def test_my_courses_rejects_out_of_range_page_size(api: Api) -> None:
    resp = api.client.get(COURSES_URL, headers=_headers(api), params={"pageSize": 999})

    assert resp.status_code == 422
    assert resp.json()["code"] == int(ErrorCode.VALIDATION_ERROR)


def test_my_profile_requires_login(api: Api) -> None:
    resp = api.client.get(PROFILE_URL)

    assert resp.status_code == 401
    assert resp.json()["code"] == int(ErrorCode.AUTH_TOKEN_REQUIRED)


def test_my_profile_returns_account_and_learning(api: Api) -> None:
    resp = api.client.get(PROFILE_URL, headers=_headers(api))

    assert resp.status_code == 200
    data = resp.json()["data"]
    # 学员编号沿用旧字段名 accountId
    assert data["accountId"] == STUDENT_ID
    assert data["studentId"] == STUDENT_ID
    assert data["displayName"] == "学员 · 张同学"
    # 手机号展示必须脱敏
    assert data["mobile"] == "138****0000"
    # 本地没有这些数据 → null（前端显示「未绑定 / 未填写」）
    assert data["classId"] is None
    assert data["school"] is None
    assert data["sid"] is None
    assert data["avatar"] is None
    assert data["vipLevel"] == 0

    learning = data["learning"]
    assert learning["totalStudySeconds"] == 4200
    assert learning["dayStudySeconds"] == 4200
    assert learning["learningCourseCount"] == 3
    assert learning["accuracyPercent"] == 50


def test_my_profile_login_times_increases_after_login(api: Api) -> None:
    before = api.client.get(PROFILE_URL, headers=_headers(api)).json()["data"]["loginTimes"]

    api.client.post(
        "/api/v1/auth/login", json={"mobile": DEMO_MOBILE, "password": DEMO_PASSWORD}
    )

    after = api.client.get(PROFILE_URL, headers=_headers(api)).json()["data"]["loginTimes"]
    assert after == before + 1


def test_student_account_row_starts_without_login_record(session: Session) -> None:
    _seed(session)

    account = SqlStudentAccountRepository(session).find_by_student_id(STUDENT_ID)

    assert account is not None
    assert account.login_times == 0
    assert account.last_login_at is None
    assert account.is_active is True


def test_record_login_updates_count_and_time(session: Session) -> None:
    _seed(session)
    accounts = SqlStudentAccountRepository(session)

    accounts.record_login(STUDENT_ID)

    account = accounts.find_by_student_id(STUDENT_ID)
    assert account is not None
    assert account.login_times == 1
    assert account.last_login_at is not None


def test_my_course_card_serializes_to_camel_case() -> None:
    card = MyCourseCard(
        course_id="course_001",
        title="机器学习入门",
        video_count=3,
        completed_video_count=2,
        progress_percent=67,
        last_learned_at=datetime(2026, 12, 11, 5, 0, 0),
    )

    payload = card.to_api()

    assert payload["courseId"] == "course_001"
    assert payload["completedVideoCount"] == 2
    assert payload["progressPercent"] == 67
    # 时间统一输出成北京时间（带 +08:00 偏移）
    assert payload["lastLearnedAt"].endswith("+08:00")


def test_study_time_window_uses_china_natural_day() -> None:
    """跨天的完成时间按中国自然日切分（不是 UTC 自然日）。"""
    from contexts.platform.infrastructure.learning_repository import _in_period

    today = datetime(2026, 12, 11, 12, 0, 0).date()
    # 库内即北京时间：2026-12-11 01:00 → 属于「今日」
    moment = datetime(2026, 12, 11, 1, 0, 0)

    in_day, in_week, in_month, in_quarter = _in_period(moment, today=today)

    assert in_day is True
    assert in_week is True
    assert in_month is True
    assert in_quarter is True


def test_study_time_window_excludes_previous_day() -> None:
    from contexts.platform.infrastructure.learning_repository import _in_period

    today = datetime(2026, 12, 11, 12, 0, 0).date()
    moment = datetime(2026, 12, 10, 1, 0, 0)  # 北京时间 12-10 01:00，属前一日

    in_day, _, _, _ = _in_period(moment, today=today)

    assert in_day is False


def test_student_account_lookup_by_mobile(session: Session) -> None:
    _seed(session)
    accounts = SqlStudentAccountRepository(session)

    account = accounts.find_by_mobile(DEMO_MOBILE)

    assert account is not None
    assert account.student_id == STUDENT_ID
    assert account.to_api()["studentId"] == STUDENT_ID
    # 手机号展示必须脱敏
    assert account.to_api()["mobile"] == "138****0000"


def test_authenticate_rejects_wrong_password(session: Session) -> None:
    _seed(session)
    accounts = SqlStudentAccountRepository(session)

    assert accounts.authenticate(DEMO_MOBILE, "wrong") is None
    assert accounts.authenticate("13900000000", DEMO_PASSWORD) is None
    assert accounts.authenticate(DEMO_MOBILE, DEMO_PASSWORD) is not None
