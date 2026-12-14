"""购课记录仓储（决策 D-20：联调阶段自助购课，读写 `student_course_purchase` 表）。

- **幂等购课**：已购直接返回现有记录；已退课把原记录翻回 `active`
  （同一学生同一课程只有一行，不会出现两条有效记录）；
- **退课是软删除**：`status` 翻 `cancelled` + 记 `cancelled_at`，行保留；
  只动购课表，**不动** `student_video_progress` 与练习 / 考试记录；
- 课程存在性在这里校验（`course` 表查不到返回 `None`，由应用层转 404）；
- 时间字段与 `student` 表一致，用**中国本地时间**（`cn_now_naive`，决策 D-20）；
- 写操作自行 `commit`（与 `SqlStudentAccountRepository.record_login` 同一模式）。
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from contexts.platform.domain.models import CoursePurchase
from contexts.platform.infrastructure import membership
from shared.common.enums import PurchaseStatus
from shared.common.util.date_util import cn_now_naive
from shared.infrastructure.db.models import Course as CourseModel
from shared.infrastructure.db.models import StudentCoursePurchase as PurchaseModel

__all__ = ["SqlCoursePurchaseRepository"]


def _to_domain(row: PurchaseModel) -> CoursePurchase:
    """ORM 行 -> 领域对象（不外传 ORM 对象，决策 D-10）。"""
    return CoursePurchase(
        course_id=row.course_id,
        status=str(row.status),
        purchased_at=row.purchased_at,
        cancelled_at=row.cancelled_at,
    )


class SqlCoursePurchaseRepository:
    """`CoursePurchasePort` 的本地表实现。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def vip_covers(self, student_id: str, course_id: str) -> bool:
        course = self._session.get(CourseModel, course_id)
        return bool(course and course.listed and membership.has_vip(self._session, student_id))

    def _find_row(self, *, student_id: str, course_id: str) -> PurchaseModel | None:
        return (
            self._session.query(PurchaseModel)
            .filter(
                PurchaseModel.student_id == student_id,
                PurchaseModel.course_id == course_id,
            )
            .one_or_none()
        )

    def get_purchase(self, *, student_id: str, course_id: str) -> CoursePurchase | None:
        row = self._find_row(student_id=student_id, course_id=course_id)
        return _to_domain(row) if row is not None else None

    def purchase(self, *, student_id: str, course_id: str) -> CoursePurchase | None:
        cleaned = (course_id or "").strip()
        if not cleaned:
            return None
        if self._session.get(CourseModel, cleaned) is None:
            return None  # 课程不存在，由应用层转 404

        row = self._find_row(student_id=student_id, course_id=cleaned)
        now = cn_now_naive()
        if row is None:
            row = PurchaseModel(
                student_id=student_id,
                course_id=cleaned,
                status=PurchaseStatus.ACTIVE,
                purchased_at=now,
            )
            self._session.add(row)
            try:
                self._session.commit()
            except IntegrityError:
                # 另一个请求可能在查重后先提交；只复用已存在且有效的同一笔购课。
                self._session.rollback()
                existing = self._find_row(student_id=student_id, course_id=cleaned)
                if existing is None or existing.status != PurchaseStatus.ACTIVE:
                    raise
                return _to_domain(existing)
            return _to_domain(row)
        if row.status != PurchaseStatus.ACTIVE:
            # 退课后再购：把同一条记录翻回有效，不插入新行
            row.status = PurchaseStatus.ACTIVE
            row.purchased_at = now
            row.cancelled_at = None
            row.updated_at = now
        # 已是 active → 幂等，什么都不改
        self._session.commit()
        return _to_domain(row)

    def cancel_purchase(self, *, student_id: str, course_id: str) -> CoursePurchase | None:
        row = self._find_row(student_id=student_id, course_id=(course_id or "").strip())
        if row is None or row.status != PurchaseStatus.ACTIVE:
            return None
        now = cn_now_naive()
        row.status = PurchaseStatus.CANCELLED
        row.cancelled_at = now
        row.updated_at = now
        self._session.commit()
        return _to_domain(row)

    def list_purchased_course_ids(self, *, student_id: str) -> list[str]:
        rows = self._session.execute(
            select(PurchaseModel.course_id).where(
                PurchaseModel.student_id == student_id,
                PurchaseModel.status == PurchaseStatus.ACTIVE,
            )
        ).scalars()
        return sorted(set(rows))
