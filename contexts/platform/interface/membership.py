"""VIP 测试订阅与学习权限。"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from contexts.platform.application.service import GetCourseUseCase, ListKnowledgePointsUseCase
from contexts.platform.domain.membership import study_source
from contexts.platform.domain.ports import CoursePurchasePort
from contexts.platform.infrastructure import membership
from contexts.platform.infrastructure.course_access import Purpose, Scope, learning_courses
from contexts.platform.interface.dependencies import (
    get_course_use_case,
    get_list_knowledge_points_use_case,
    get_purchases,
)
from shared.infrastructure.auth.dependencies import require_student
from shared.infrastructure.auth.tokens import AuthClaims
from shared.infrastructure.db import get_session
from shared.infrastructure.web.response import ok

catalog = APIRouter()
me = APIRouter()
Database = Annotated[Session, Depends(get_session)]
User = Annotated[AuthClaims, Depends(require_student)]
Data = dict[str, Any]


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    planCode: str = Field(min_length=1, max_length=24)


@catalog.get("/vip/plans")
def list_plans(db: Database) -> Data:
    return ok({"plans": membership.plans(db), "mode": "test"})


@me.get("/vip")
def read_vip(db: Database, user: User) -> Data:
    return ok(membership.status(db, user.student_id))


@me.post("/vip")
def open_vip(body: Selection, db: Database, user: User) -> Data:
    return ok(membership.subscribe(db, user.student_id, body.planCode))


@me.delete("/vip/{subscription_id}/renewal")
def cancel_renewal(subscription_id: str, db: Database, user: User) -> Data:
    return ok(membership.stop_renewal(db, user.student_id, subscription_id))


@me.delete("/vip/{subscription_id}")
def cancel_test_subscription(subscription_id: str, db: Database, user: User) -> Data:
    return ok(membership.end_test_membership(db, user.student_id, subscription_id))


@me.get("/learning-courses")
def list_learning_courses(
    db: Database,
    user: User,
    scope: Scope = "all",
    purpose: Purpose = "study",
    keyword: str = Query("", max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, alias="pageSize", ge=1, le=24),
) -> Data:
    return ok(
        learning_courses(db, user.student_id, scope, purpose, keyword.strip(), page, page_size)
    )


@me.get("/courses/{course_id}/study")
def course_study(
    course_id: str,
    db: Database,
    user: User,
    purchases: CoursePurchasePort = Depends(get_purchases),
    lessons: ListKnowledgePointsUseCase = Depends(get_list_knowledge_points_use_case),
    course_use_case: GetCourseUseCase = Depends(get_course_use_case),
) -> Data:
    source = study_source(purchases, user.student_id, course_id)
    if not source:
        return ok({"source": None, "lessons": None})
    vip = membership.entitlement(db, user.student_id) if source == "vip" else None
    if vip and not vip["active"]:
        return ok({"source": None, "lessons": None})
    course = course_use_case.execute(course_id=course_id)
    return ok(
        {
            "source": source,
            "vip": vip,
            "course": course.to_api() if course is not None else None,
            "lessons": lessons.execute(course_id=course_id).to_api(),
        }
    )
