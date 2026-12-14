"""导航栏和个人中心共用的学员头像与实时会员标识。"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from contexts.platform.infrastructure.membership import entitlement
from contexts.platform.infrastructure.student_repository import student_avatar
from shared.infrastructure.auth.dependencies import require_student
from shared.infrastructure.auth.tokens import AuthClaims
from shared.infrastructure.db import get_session
from shared.infrastructure.web.response import ok

router = APIRouter()
Database = Annotated[Session, Depends(get_session)]
User = Annotated[AuthClaims, Depends(require_student)]


class AvatarSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    avatar: Literal["fox", "bot", "penguin", "cat"]


@router.get("/avatar")
def read_avatar(db: Database, user: User) -> dict[str, Any]:
    profile = student_avatar(db, user.student_id)
    return ok({**profile, "vip": entitlement(db, user.student_id)})


@router.put("/avatar")
def change_avatar(body: AvatarSelection, db: Database, user: User) -> dict[str, Any]:
    return ok(student_avatar(db, user.student_id, selection=body.avatar))
