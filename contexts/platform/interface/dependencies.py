"""平台门户的依赖注入组装。

数据库 Session 每个请求新建；演示账号与 token 表是进程内单例（演示状态，进程重启即清空）。
"""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.orm import Session

from contexts.platform.application.service import (
    DemoLoginUseCase,
    GetMyProfileUseCase,
    ListCategoriesUseCase,
    ListCoursesUseCase,
    ListDemoAccountsUseCase,
    ListMyCoursesUseCase,
    ResolveSessionUseCase,
)
from contexts.platform.domain.ports import CourseCatalogPort, LearningRepositoryPort
from contexts.platform.infrastructure.course_repository import SqlCourseCatalog
from contexts.platform.infrastructure.demo_accounts import (
    InMemoryDemoAccountRepository,
    InMemoryTokenStore,
)
from contexts.platform.infrastructure.learning_repository import SqlLearningRepository
from shared.infrastructure.db import get_session

_accounts = InMemoryDemoAccountRepository()
_tokens = InMemoryTokenStore()


def get_catalog(session: Session = Depends(get_session)) -> CourseCatalogPort:
    return SqlCourseCatalog(session)


def get_learning(session: Session = Depends(get_session)) -> LearningRepositoryPort:
    return SqlLearningRepository(session)


def get_list_courses_use_case(
    catalog: CourseCatalogPort = Depends(get_catalog),
) -> ListCoursesUseCase:
    return ListCoursesUseCase(catalog=catalog)


def get_list_categories_use_case(
    catalog: CourseCatalogPort = Depends(get_catalog),
) -> ListCategoriesUseCase:
    return ListCategoriesUseCase(catalog=catalog)


def get_login_use_case() -> DemoLoginUseCase:
    return DemoLoginUseCase(accounts=_accounts, tokens=_tokens)


def get_demo_accounts_use_case() -> ListDemoAccountsUseCase:
    return ListDemoAccountsUseCase(accounts=_accounts)


def get_resolve_session_use_case() -> ResolveSessionUseCase:
    return ResolveSessionUseCase(tokens=_tokens)


def get_list_my_courses_use_case(
    learning: LearningRepositoryPort = Depends(get_learning),
) -> ListMyCoursesUseCase:
    return ListMyCoursesUseCase(learning=learning)


def get_get_my_profile_use_case(
    learning: LearningRepositoryPort = Depends(get_learning),
) -> GetMyProfileUseCase:
    return GetMyProfileUseCase(learning=learning, accounts=_accounts)


__all__ = [
    "get_catalog",
    "get_demo_accounts_use_case",
    "get_get_my_profile_use_case",
    "get_learning",
    "get_list_categories_use_case",
    "get_list_courses_use_case",
    "get_list_my_courses_use_case",
    "get_login_use_case",
    "get_resolve_session_use_case",
]
