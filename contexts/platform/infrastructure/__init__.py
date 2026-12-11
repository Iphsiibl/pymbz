"""infrastructure 层：端口实现（repository / adapter）。

可以 import domain 与 shared.infrastructure；**不得**被 application 直接 import。
"""

from __future__ import annotations

from contexts.platform.infrastructure.course_repository import SqlCourseCatalog
from contexts.platform.infrastructure.demo_accounts import (
    DEMO_ACCOUNTS,
    InMemoryDemoAccountRepository,
    InMemoryTokenStore,
)

__all__ = [
    "DEMO_ACCOUNTS",
    "InMemoryDemoAccountRepository",
    "InMemoryTokenStore",
    "SqlCourseCatalog",
]
