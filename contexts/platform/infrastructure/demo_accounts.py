"""演示学员账号（决策 D-19）。

演示学员就是 `student` 表里的 `stu_1001`：

- 库里存的是 **bcrypt 哈希**，明文口令永远不进库；
- 明文口令（`stu123`）只存在于 domain 常量与 `/api/v1/auth/demo-accounts`
  这个**演示专用**接口里，给登录页一键填充用；
  **正式上线前必须下线该接口或加开关**（决策 D-19 的遗留风险）。
"""

from __future__ import annotations

from datetime import datetime

from contexts.platform.domain.models import (
    DEMO_STUDENT_DISPLAY_NAME,
    DEMO_STUDENT_ID,
    DEMO_STUDENT_MOBILE,
    DEMO_STUDENT_PASSWORD,
)
from shared.common.util.date_util import cn_now_naive
from shared.infrastructure.auth.passwords import hash_password
from shared.infrastructure.db.models import Student

__all__ = [
    "DEMO_STUDENT_DISPLAY_NAME",
    "DEMO_STUDENT_ID",
    "DEMO_STUDENT_MOBILE",
    "DEMO_STUDENT_PASSWORD",
    "build_demo_student_row",
]


def build_demo_student_row(*, now: datetime | None = None) -> Student:
    """构造演示学员的 `student` 行（口令已转成 bcrypt 哈希）。

    给 `scripts/seed.py` 用；时间字段按需求方要求用**中国本地时间**。
    """
    moment = now or cn_now_naive()
    return Student(
        student_id=DEMO_STUDENT_ID,
        mobile=DEMO_STUDENT_MOBILE,
        password_hash=hash_password(DEMO_STUDENT_PASSWORD),
        role="student",
        status="active",
        display_name=DEMO_STUDENT_DISPLAY_NAME,
        vip_level=0,
        login_times=0,
        created_at=moment,
        updated_at=moment,
    )
