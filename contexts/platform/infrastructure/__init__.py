"""infrastructure 层：端口实现（repository / adapter）。

可以 import domain 与 shared.infrastructure；**不得**被 application 直接 import。
"""

from __future__ import annotations

from contexts.platform.infrastructure.auth_tokens import JwtAuthTokenAdapter
from contexts.platform.infrastructure.course_repository import SqlCourseCatalog
from contexts.platform.infrastructure.demo_accounts import build_demo_student_row
from contexts.platform.infrastructure.student_repository import SqlStudentAccountRepository

__all__ = [
    "JwtAuthTokenAdapter",
    "SqlCourseCatalog",
    "SqlStudentAccountRepository",
    "build_demo_student_row",
]
