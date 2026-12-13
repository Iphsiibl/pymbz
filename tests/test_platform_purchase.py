"""自助购课 / 退课单测（决策 D-20，组长维护）。

覆盖三层：
- infrastructure：购课仓储（幂等购课、软删除退课、唯一约束、已购课程 id 列表）；
- application：用例（课程不存在 / 无有效购课记录的错误归一）；
- interface：购课状态 / 购课 / 退课三个接口的鉴权与契约字段。
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.handlers import register_exception_handlers
from contexts.platform.application.service import (
    CancelPurchaseUseCase,
    GetPurchaseStatusUseCase,
    PurchaseCourseUseCase,
)
from contexts.platform.infrastructure.purchase_repository import SqlCoursePurchaseRepository
from contexts.platform.interface.routes import auth_router, me_router
from contexts.platform.domain.models import CoursePurchase
from shared.common.enums import PurchaseStatus
from shared.common.exception.codes import ErrorCode
from shared.common.exception.exceptions import NotFoundError
from shared.infrastructure.auth.passwords import hash_password
from shared.infrastructure.db import get_session
from shared.infrastructure.db.models import (
    Course,
    Student,
    StudentCoursePurchase,
    StudentVideoProgress,
)

STUDENT_ID = "stu_1001"
OTHER_STUDENT_ID = "stu_2002"
DEMO_MOBILE = "13800000000"
DEMO_PASSWORD = "stu123"
DEMO_PASSWORD_HASH = hash_password(DEMO_PASSWORD)

PURCHASE_URL = "/api/v1/me/courses/course_001/purchase"


@dataclass
class Api:
    client: TestClient
    app: FastAPI
    session: Session
    token: str


def _seed(session: Session) -> None:
    session.add_all(
        [
            Course(
                course_id="course_001",
                title="机器学习入门",
                listed=False,  # 联调课程不上主页，但可以购（种子预置的就是它）
            ),
            Course(course_id="course_002", title="JavaSE 零基础", listed=True),
        ]
    )
    # 已有学习记录的课：退课不应影响它
    session.add(
        StudentVideoProgress(
            student_id=STUDENT_ID,
            video_id="vid_01",
            chapter_id="chap_001",
            completed_at=None,
        )
    )
    session.add(
        Student(
            student_id=STUDENT_ID,
            mobile=DEMO_MOBILE,
            password_hash=DEMO_PASSWORD_HASH,
            role="student",
            status="active",
            login_times=0,
        )
    )
    session.commit()


@pytest.fixture
def repo(session: Session) -> SqlCoursePurchaseRepository:
    _seed(session)
    return SqlCoursePurchaseRepository(session)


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


# ------------------------------------------------------------------ infrastructure


def test_purchase_creates_one_active_row(repo: SqlCoursePurchaseRepository) -> None:
    outcome = repo.purchase(student_id=STUDENT_ID, course_id="course_001")

    assert outcome is not None
    assert outcome.course_id == "course_001"
    assert outcome.is_active is True
    assert outcome.purchased_at is not None
    # 时间口径与 student 表一致：中国本地时间 naive（决策 D-20）
    assert outcome.purchased_at.tzinfo is None
    assert outcome.cancelled_at is None


def test_purchase_is_idempotent(repo: SqlCoursePurchaseRepository, session: Session) -> None:
    first = repo.purchase(student_id=STUDENT_ID, course_id="course_001")
    second = repo.purchase(student_id=STUDENT_ID, course_id="course_001")

    assert second == first
    rows = session.query(StudentCoursePurchase).all()
    assert len(rows) == 1  # 重复点击不会产生第二条记录


def test_simultaneous_purchase_returns_existing_record(
    repo: SqlCoursePurchaseRepository, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 模拟两个请求都先读到空结果，再由另一个请求抢先插入唯一记录。
    key = {"student_id": STUDENT_ID, "course_id": "course_002"}
    winner = repo.purchase(**key)
    find_row = repo._find_row

    def stale_read(**kwargs: str) -> None:
        monkeypatch.setattr(repo, "_find_row", find_row)
        return None

    monkeypatch.setattr(repo, "_find_row", stale_read)
    assert repo.purchase(**key) == winner
    assert session.query(StudentCoursePurchase).filter_by(**key).count() == 1


def test_purchase_unknown_course_returns_none(repo: SqlCoursePurchaseRepository) -> None:
    assert repo.purchase(student_id=STUDENT_ID, course_id="course_999") is None


def test_cancel_purchase_is_soft_delete(
    repo: SqlCoursePurchaseRepository, session: Session
) -> None:
    repo.purchase(student_id=STUDENT_ID, course_id="course_001")

    outcome = repo.cancel_purchase(student_id=STUDENT_ID, course_id="course_001")

    assert outcome is not None
    assert outcome.is_active is False
    assert outcome.cancelled_at is not None
    # 软删除：行还在，只是标记失效
    row = (
        session.query(StudentCoursePurchase)
        .filter(StudentCoursePurchase.course_id == "course_001")
        .one()
    )
    assert row.status == PurchaseStatus.CANCELLED
    # 退课只动购课表：学习记录不受影响
    assert session.query(StudentVideoProgress).count() == 1


def test_cancel_without_purchase_returns_none(repo: SqlCoursePurchaseRepository) -> None:
    assert repo.cancel_purchase(student_id=STUDENT_ID, course_id="course_001") is None


def test_repurchase_after_cancel_reuses_the_same_row(
    repo: SqlCoursePurchaseRepository, session: Session
) -> None:
    """退课后再购课：同一条记录翻回有效，**不会出现两条有效记录**。"""
    repo.purchase(student_id=STUDENT_ID, course_id="course_001")
    repo.cancel_purchase(student_id=STUDENT_ID, course_id="course_001")
    again = repo.purchase(student_id=STUDENT_ID, course_id="course_001")

    assert again is not None
    assert again.is_active is True
    assert again.cancelled_at is None
    rows = session.query(StudentCoursePurchase).all()
    assert len(rows) == 1
    assert rows[0].status == PurchaseStatus.ACTIVE


def test_unique_constraint_blocks_two_rows_for_same_course(
    session: Session,
) -> None:
    """数据库层的兜底：同一 (student_id, course_id) 插两行直接违反唯一约束。"""
    _seed(session)
    session.add_all(
        [
            StudentCoursePurchase(
                student_id=STUDENT_ID,
                course_id="course_002",
                status=PurchaseStatus.ACTIVE,
            ),
            StudentCoursePurchase(
                student_id=STUDENT_ID,
                course_id="course_002",
                status=PurchaseStatus.ACTIVE,
            ),
        ]
    )
    with pytest.raises(IntegrityError):
        session.commit()


def test_list_purchased_course_ids_only_active(repo: SqlCoursePurchaseRepository) -> None:
    repo.purchase(student_id=STUDENT_ID, course_id="course_001")
    repo.purchase(student_id=STUDENT_ID, course_id="course_002")
    repo.cancel_purchase(student_id=STUDENT_ID, course_id="course_002")

    ids = repo.list_purchased_course_ids(student_id=STUDENT_ID)

    assert ids == ["course_001"]


def test_purchase_is_scoped_by_student(repo: SqlCoursePurchaseRepository) -> None:
    """按学员隔离：别人的购课记录互不可见。"""
    repo.purchase(student_id=STUDENT_ID, course_id="course_001")

    assert repo.list_purchased_course_ids(student_id=OTHER_STUDENT_ID) == []
    assert repo.get_purchase(student_id=OTHER_STUDENT_ID, course_id="course_001") is None


# ------------------------------------------------------------------ application


class FakePurchases:
    def __init__(self, purchase_result=None, cancel_result=None, get_result=None) -> None:
        self._purchase_result = purchase_result
        self._cancel_result = cancel_result
        self._get_result = get_result
        self.calls: list[dict] = []

    def purchase(self, **kwargs):
        self.calls.append(kwargs)
        return self._purchase_result

    def cancel_purchase(self, **kwargs):
        self.calls.append(kwargs)
        return self._cancel_result

    def get_purchase(self, **kwargs):
        self.calls.append(kwargs)
        return self._get_result


def test_purchase_use_case_raises_when_course_missing() -> None:
    use_case = PurchaseCourseUseCase(purchases=FakePurchases(purchase_result=None))

    with pytest.raises(NotFoundError) as excinfo:
        use_case.execute(student_id=STUDENT_ID, course_id="course_999")

    assert excinfo.value.code == ErrorCode.COURSE_NOT_FOUND


def test_purchase_use_case_normalizes_course_id() -> None:
    fake = FakePurchases(
        purchase_result=CoursePurchase(
            course_id="course_001",
            status="active",
            purchased_at=None,
            cancelled_at=None,
        )
    )
    PurchaseCourseUseCase(purchases=fake).execute(student_id=STUDENT_ID, course_id="  course_001 ")

    assert fake.calls[0]["course_id"] == "course_001"


def test_cancel_use_case_raises_without_active_purchase() -> None:
    use_case = CancelPurchaseUseCase(purchases=FakePurchases(cancel_result=None))

    with pytest.raises(NotFoundError) as excinfo:
        use_case.execute(student_id=STUDENT_ID, course_id="course_001")

    assert excinfo.value.code == ErrorCode.PURCHASE_NOT_FOUND


def test_status_use_case_passes_through_none() -> None:
    fake = FakePurchases(get_result=None)

    assert GetPurchaseStatusUseCase(purchases=fake).execute(
        student_id=STUDENT_ID, course_id="course_001"
    ) is None


# ------------------------------------------------------------------ interface


def test_purchase_endpoints_require_login(api: Api) -> None:
    assert api.client.get(PURCHASE_URL).status_code == 401
    assert api.client.post(PURCHASE_URL).status_code == 401
    assert api.client.delete(PURCHASE_URL).status_code == 401


def test_purchase_status_is_false_when_never_purchased(api: Api) -> None:
    resp = api.client.get(PURCHASE_URL, headers=_headers(api))

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data == {
        "courseId": "course_001",
        "status": None,
        "purchased": False,
        "purchasedAt": None,
        "cancelledAt": None,
    }


def test_purchase_then_cancel_full_flow(api: Api) -> None:
    headers = _headers(api)

    # 购课
    resp = api.client.post(PURCHASE_URL, headers=headers)
    assert resp.status_code == 200
    purchased = resp.json()["data"]
    assert purchased["courseId"] == "course_001"
    assert purchased["purchased"] is True
    assert purchased["purchasedAt"].endswith("+08:00")  # 中国时间口径
    assert purchased["cancelledAt"] is None

    # 幂等：再点一次还是已购
    resp = api.client.post(PURCHASE_URL, headers=headers)
    assert resp.json()["data"]["purchased"] is True

    # 状态查询
    resp = api.client.get(PURCHASE_URL, headers=headers)
    assert resp.json()["data"]["purchased"] is True

    # 退课（软删除）
    resp = api.client.delete(PURCHASE_URL, headers=headers)
    assert resp.status_code == 200
    cancelled = resp.json()["data"]
    assert cancelled["purchased"] is False
    assert cancelled["status"] == "cancelled"
    assert cancelled["cancelledAt"] is not None

    # 退课后状态查询恢复 purchased=false
    resp = api.client.get(PURCHASE_URL, headers=headers)
    assert resp.json()["data"]["purchased"] is False

    # 没有有效记录时再退课 → 404
    resp = api.client.delete(PURCHASE_URL, headers=headers)
    assert resp.status_code == 404
    assert resp.json()["code"] == int(ErrorCode.PURCHASE_NOT_FOUND)


def test_purchase_unknown_course_returns_404(api: Api) -> None:
    resp = api.client.post("/api/v1/me/courses/course_999/purchase", headers=_headers(api))

    assert resp.status_code == 404
    assert resp.json()["code"] == int(ErrorCode.COURSE_NOT_FOUND)


def test_purchase_record_serializes_to_camel_case() -> None:
    from contexts.platform.domain.models import CoursePurchase

    payload = CoursePurchase(
        course_id="course_001",
        status="active",
        purchased_at=None,
        cancelled_at=None,
    ).to_api()

    assert set(payload) == {
        "courseId",
        "status",
        "purchased",
        "purchasedAt",
        "cancelledAt",
    }
    assert payload["purchased"] is True
