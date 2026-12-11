"""domain 层：纯业务模型与端口定义。

**不得** import application / infrastructure / interface / shared.infrastructure。
只能 import shared.common（零依赖工具）与本包内模块。
"""

from __future__ import annotations

from contexts.platform.domain.models import (
    PREFERRED_LEVEL1_ORDER,
    CategoryNode,
    CourseCard,
    CoursePage,
    DemoAccount,
    LoginSession,
)
from contexts.platform.domain.ports import (
    CourseCatalogPort,
    DemoAccountPort,
    TokenStorePort,
)

__all__ = [
    "PREFERRED_LEVEL1_ORDER",
    "CategoryNode",
    "CourseCard",
    "CourseCatalogPort",
    "CoursePage",
    "DemoAccount",
    "DemoAccountPort",
    "LoginSession",
    "TokenStorePort",
]
