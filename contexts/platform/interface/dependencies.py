"""平台门户的依赖注入组装。

数据库 Session 每个请求新建；令牌签发走 `shared.infrastructure.auth` 的 JWT 服务。
"""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.orm import Session

from contexts.platform.application.service import (
    CancelPurchaseUseCase,
    GetCourseUseCase,
    GetHomeCatalogUseCase,
    GetLessonNoteUseCase,
    GetMyProfileUseCase,
    GetPurchaseStatusUseCase,
    ListCategoriesUseCase,
    ListCoursesUseCase,
    ListCourseVideosUseCase,
    ListDemoAccountsUseCase,
    ListKnowledgePointsUseCase,
    ListMyCoursesUseCase,
    ListMyNotesUseCase,
    ListPracticeRecordsUseCase,
    PurchaseCourseUseCase,
    SaveLessonNoteUseCase,
    SaveVideoProgressUseCase,
    StudentLoginUseCase,
    StudentRegisterUseCase,
)
from contexts.platform.domain.ports import (
    AuthTokenPort,
    CourseCatalogPort,
    CoursePurchasePort,
    LearningRepositoryPort,
    StudentAccountPort,
)
from contexts.platform.infrastructure.auth_tokens import JwtAuthTokenAdapter
from contexts.platform.infrastructure.course_repository import SqlCourseCatalog
from contexts.platform.infrastructure.learning_repository import SqlLearningRepository
from contexts.platform.infrastructure.purchase_repository import SqlCoursePurchaseRepository
from contexts.platform.infrastructure.student_repository import SqlStudentAccountRepository
from shared.infrastructure.db import get_session


def get_catalog(session: Session = Depends(get_session)) -> CourseCatalogPort:
    return SqlCourseCatalog(session)


def get_learning(session: Session = Depends(get_session)) -> LearningRepositoryPort:
    return SqlLearningRepository(session)


def get_accounts(session: Session = Depends(get_session)) -> StudentAccountPort:
    return SqlStudentAccountRepository(session)


def get_purchases(session: Session = Depends(get_session)) -> CoursePurchasePort:
    return SqlCoursePurchaseRepository(session)


def get_tokens() -> AuthTokenPort:
    return JwtAuthTokenAdapter()


def get_list_courses_use_case(
    catalog: CourseCatalogPort = Depends(get_catalog),
) -> ListCoursesUseCase:
    return ListCoursesUseCase(catalog=catalog)


def get_list_categories_use_case(
    catalog: CourseCatalogPort = Depends(get_catalog),
) -> ListCategoriesUseCase:
    return ListCategoriesUseCase(catalog=catalog)


def get_course_use_case(
    catalog: CourseCatalogPort = Depends(get_catalog),
) -> GetCourseUseCase:
    return GetCourseUseCase(catalog=catalog)


def get_home_catalog_use_case(
    catalog: CourseCatalogPort = Depends(get_catalog),
) -> GetHomeCatalogUseCase:
    return GetHomeCatalogUseCase(catalog=catalog)


def get_list_knowledge_points_use_case(
    catalog: CourseCatalogPort = Depends(get_catalog),
) -> ListKnowledgePointsUseCase:
    return ListKnowledgePointsUseCase(catalog=catalog)


def get_list_practice_records_use_case(
    learning: LearningRepositoryPort = Depends(get_learning),
) -> ListPracticeRecordsUseCase:
    return ListPracticeRecordsUseCase(learning=learning)


def get_login_use_case(
    accounts: StudentAccountPort = Depends(get_accounts),
    tokens: AuthTokenPort = Depends(get_tokens),
) -> StudentLoginUseCase:
    return StudentLoginUseCase(accounts=accounts, tokens=tokens)


def get_register_use_case(
    accounts: StudentAccountPort = Depends(get_accounts),
    tokens: AuthTokenPort = Depends(get_tokens),
) -> StudentRegisterUseCase:
    return StudentRegisterUseCase(accounts=accounts, tokens=tokens)


def get_demo_accounts_use_case(
    accounts: StudentAccountPort = Depends(get_accounts),
) -> ListDemoAccountsUseCase:
    return ListDemoAccountsUseCase(accounts=accounts)


def get_list_my_courses_use_case(
    learning: LearningRepositoryPort = Depends(get_learning),
) -> ListMyCoursesUseCase:
    return ListMyCoursesUseCase(learning=learning)


def get_purchase_course_use_case(
    purchases: CoursePurchasePort = Depends(get_purchases),
) -> PurchaseCourseUseCase:
    return PurchaseCourseUseCase(purchases=purchases)


def get_cancel_purchase_use_case(
    purchases: CoursePurchasePort = Depends(get_purchases),
) -> CancelPurchaseUseCase:
    return CancelPurchaseUseCase(purchases=purchases)


def get_purchase_status_use_case(
    purchases: CoursePurchasePort = Depends(get_purchases),
) -> GetPurchaseStatusUseCase:
    return GetPurchaseStatusUseCase(purchases=purchases)


def get_get_my_profile_use_case(
    learning: LearningRepositoryPort = Depends(get_learning),
    accounts: StudentAccountPort = Depends(get_accounts),
) -> GetMyProfileUseCase:
    return GetMyProfileUseCase(learning=learning, accounts=accounts)


def get_list_course_videos_use_case(
    catalog: CourseCatalogPort = Depends(get_catalog),
    learning: LearningRepositoryPort = Depends(get_learning),
    purchases: CoursePurchasePort = Depends(get_purchases),
) -> ListCourseVideosUseCase:
    return ListCourseVideosUseCase(catalog=catalog, learning=learning, purchases=purchases)


def get_save_video_progress_use_case(
    learning: LearningRepositoryPort = Depends(get_learning),
    purchases: CoursePurchasePort = Depends(get_purchases),
) -> SaveVideoProgressUseCase:
    return SaveVideoProgressUseCase(learning=learning, purchases=purchases)


def get_get_lesson_note_use_case(
    learning: LearningRepositoryPort = Depends(get_learning),
) -> GetLessonNoteUseCase:
    return GetLessonNoteUseCase(learning=learning)


def get_save_lesson_note_use_case(
    learning: LearningRepositoryPort = Depends(get_learning),
) -> SaveLessonNoteUseCase:
    return SaveLessonNoteUseCase(learning=learning)


def get_list_my_notes_use_case(
    learning: LearningRepositoryPort = Depends(get_learning),
) -> ListMyNotesUseCase:
    return ListMyNotesUseCase(learning=learning)


__all__ = [
    "get_accounts",
    "get_cancel_purchase_use_case",
    "get_catalog",
    "get_course_use_case",
    "get_demo_accounts_use_case",
    "get_get_lesson_note_use_case",
    "get_get_my_profile_use_case",
    "get_home_catalog_use_case",
    "get_learning",
    "get_list_categories_use_case",
    "get_list_course_videos_use_case",
    "get_list_courses_use_case",
    "get_list_knowledge_points_use_case",
    "get_list_my_courses_use_case",
    "get_list_my_notes_use_case",
    "get_list_practice_records_use_case",
    "get_login_use_case",
    "get_purchase_course_use_case",
    "get_purchase_status_use_case",
    "get_purchases",
    "get_register_use_case",
    "get_save_lesson_note_use_case",
    "get_save_video_progress_use_case",
    "get_tokens",
]
