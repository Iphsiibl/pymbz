"""学员账号仓储（决策 D-19）：读 `student` 表 + bcrypt 口令校验。

- 口令**只比对哈希**，明文不进库、不进日志；
- 账号不存在时也跑一次哈希校验（拉平耗时），并且返回同样的 `None`——
  调用方据此回同一句提示，不泄露账号是否存在；
- 自助注册（决策 D-21）：`create` 在这里做哈希与唯一性兜底，撞唯一约束
  一律按「手机号已注册」处理（返回 `None`），不把 IntegrityError 泄露给调用方。
"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from contexts.platform.domain.models import StudentAccount
from contexts.platform.infrastructure.membership import has_vip
from shared.common.exception import ErrorCode, NotFoundError
from shared.common.util.date_util import cn_now_naive, iso_cn_naive
from shared.infrastructure.auth.passwords import (
    DUMMY_PASSWORD_HASH,
    hash_password,
    verify_password,
)
from shared.infrastructure.db.models import Student

__all__ = ["SqlStudentAccountRepository", "student_avatar"]


def student_avatar(
    session: Session, student_id: str, *, selection: str | None = None
) -> dict[str, str | None]:
    """只存站内头像编号，未选择的账号保留空值，默认图由界面展示。"""
    row = session.get(Student, student_id)
    if row is None:
        raise NotFoundError("未找到学员", code=ErrorCode.STUDENT_NOT_FOUND)
    if selection is not None and row.avatar != selection:
        row.avatar = selection
        row.updated_at = cn_now_naive()
        session.commit()
    return {
        "studentId": row.student_id,
        "avatar": row.avatar,
        "updatedAt": iso_cn_naive(row.updated_at),
    }


def _to_domain(row: Student, session: Session) -> StudentAccount:
    """ORM 行 -> 领域对象（不外传 ORM 对象，决策 D-10）。"""
    return StudentAccount(
        student_id=row.student_id,
        mobile=row.mobile,
        role=row.role,
        status=row.status,
        display_name=row.display_name,
        avatar=row.avatar,
        sign=row.sign,
        vip_level=int(has_vip(session, row.student_id)),
        class_id=row.class_id,
        school=row.school,
        sid=row.sid,
        age=row.age,
        login_times=row.login_times,
        created_at=row.created_at,
        updated_at=row.updated_at,
        last_login_at=row.last_login_at,
    )


class SqlStudentAccountRepository:
    """`StudentAccountPort` 的实现。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def authenticate(self, mobile: str, password: str) -> StudentAccount | None:
        """手机号 + 口令都正确才返回账号。"""
        target = (mobile or "").strip()
        row = (
            self._session.query(Student).filter(Student.mobile == target).one_or_none()
        )
        if row is None:
            # 账号不存在：照样做一次哈希校验，让两种失败的耗时接近
            verify_password(password, DUMMY_PASSWORD_HASH)
            return None
        if not verify_password(password, row.password_hash):
            return None
        return _to_domain(row, self._session)

    def find_by_mobile(self, mobile: str) -> StudentAccount | None:
        """按手机号查账号。"""
        target = (mobile or "").strip()
        if not target:
            return None
        row = (
            self._session.query(Student).filter(Student.mobile == target).one_or_none()
        )
        return _to_domain(row, self._session) if row is not None else None

    def find_by_student_id(self, student_id: str) -> StudentAccount | None:
        """按学员 id 查账号。"""
        target = (student_id or "").strip()
        if not target:
            return None
        row = (
            self._session.query(Student)
            .filter(Student.student_id == target)
            .one_or_none()
        )
        return _to_domain(row, self._session) if row is not None else None

    def record_login(self, student_id: str) -> None:
        """登录成功：次数 +1、最近登录时间更新（中国本地时间）。"""
        row = (
            self._session.query(Student)
            .filter(Student.student_id == student_id)
            .one_or_none()
        )
        if row is None:
            return
        now = cn_now_naive()
        row.login_times = (row.login_times or 0) + 1
        row.last_login_at = now
        row.updated_at = now
        self._session.commit()

    def create(self, *, mobile: str, password: str) -> StudentAccount | None:
        """创建学员账号（决策 D-21）：bcrypt 哈希入库，手机号唯一。

        学员 id 沿用 `stu_` 前缀递增（种子数据 `stu_1001` 之后从 `stu_1002` 起），
        与学习 / 练习数据的 `student_id` 字符串口径一致；档案字段（昵称 / 班级 /
        学校 / VIP）注册时一律留空，**不编造**；时间字段交给表模型默认值
        （`cn_now_naive`，中国本地时间）。
        """
        target = (mobile or "").strip()
        if not target or not password:
            return None
        existing = (
            self._session.query(Student).filter(Student.mobile == target).one_or_none()
        )
        if existing is not None:
            return None
        row = Student(
            student_id=self._next_student_id(),
            mobile=target,
            # 明文口令只在这里转哈希；库里与日志里永远不出现明文
            password_hash=hash_password(password),
            role="student",
            status="active",
            login_times=0,
        )
        self._session.add(row)
        try:
            self._session.commit()
        except IntegrityError:
            # 并发兜底：撞 mobile / student_id 唯一约束时按「已注册」处理
            self._session.rollback()
            return None
        return _to_domain(row, self._session)

    def _next_student_id(self) -> str:
        """下一个学员 id：现有 `stu_数字` 的最大号 +1（无账号时从 stu_1001 起）。"""
        max_num = 1000
        for (sid,) in self._session.query(Student.student_id).all():
            suffix = sid[4:] if sid.startswith("stu_") else ""
            if suffix.isdigit():
                max_num = max(max_num, int(suffix))
        return f"stu_{max_num + 1}"
