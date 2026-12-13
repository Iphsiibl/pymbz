from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field, SecretStr

from contexts.admin_console.application.privacy import redact
from contexts.admin_console.domain.access import MODULES
from contexts.admin_console.infrastructure import records
from contexts.admin_console.infrastructure.accounts import authenticate
from contexts.admin_console.interface.security import Current, Database
from shared.common.enums import LeadFollowStatus, MessageSource, QuestionStatus, QuestionType
from shared.common.exception import ValidationError
from shared.infrastructure.web.response import ok


def private(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(dependencies=[Depends(private)])
Page = Annotated[int, Query(ge=1, le=1000000)]
Text = Annotated[str, Query(max_length=120)]
Data = dict[str, Any]


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: SecretStr


class QuestionChange(BaseModel):
    status: QuestionStatus


class LeadChange(BaseModel):
    status: LeadFollowStatus
    remark: str | None = Field(None, max_length=1000)


@router.post("/login")
def login(body: Login, db: Database) -> Data:
    return ok(authenticate(db, body.username.strip(), body.password.get_secret_value()))


@router.get("/me")
def me(user: Current) -> Data:
    return ok(user.profile())


@router.get("/courses")
def courses(
    user: Current,
    db: Database,
    page: Page = 1,
    q: Text = "",
    direction: Text = "",
    subject: Text = "",
) -> Data:
    user.require("courses")
    return ok(redact(records.courses(db, page, q, direction, subject)))


@router.get("/courses/{key}")
def course(user: Current, db: Database, key: str) -> Data:
    user.require("courses")
    return ok(redact(records.course_detail(db, key)))


@router.get("/questions")
def questions(
    user: Current,
    db: Database,
    page: Page = 1,
    q: Text = "",
    kind: QuestionType | None = None,
    status: QuestionStatus | None = None,
) -> Data:
    user.require("questions")
    return ok(redact(records.questions(db, page, q, kind, status)))


@router.patch("/questions/{key}")
def change_question(user: Current, db: Database, key: str, body: QuestionChange) -> Data:
    user.require("questions")
    return ok(redact(records.change_question(db, key, body.status)))


@router.get("/leads")
def leads(
    user: Current,
    db: Database,
    page: Page = 1,
    q: Text = "",
    source: Text = "",
    status: LeadFollowStatus | None = None,
    vip: bool | None = None,
) -> Data:
    user.require("leads")
    return ok(redact(records.leads(db, page, q, source, status, vip)))


@router.patch("/leads/{key}")
def follow(user: Current, db: Database, key: str, body: LeadChange) -> Data:
    user.require("leads")
    return ok(redact(records.follow(db, key, body.status, body.remark)))


@router.get("/conversations")
def conversations(
    user: Current,
    db: Database,
    page: Page = 1,
    q: Text = "",
    source: MessageSource | None = None,
    start: date | None = None,
    end: date | None = None,
) -> Data:
    user.require("conversations", source)
    if start and end and start > end:
        raise ValidationError("结束日期不能早于开始日期")
    if user.role == "sales":
        source = MessageSource.SALES
    return ok(redact(records.conversations(db, page, q, source, start, end)))


@router.get("/conversations/by-message/{anchor}")
def messages_by_anchor(
    user: Current, db: Database, anchor: str, source: MessageSource, page: Page = 1
) -> Data:
    user.require("conversations", source)
    return ok(redact(records.messages_by_anchor(db, anchor, source, page)))


@router.get("/conversations/{key}")
def messages(user: Current, db: Database, key: str, source: MessageSource, page: Page = 1) -> Data:
    user.require("conversations", source)
    return ok(redact(records.messages(db, key, source, page)))


@router.get("/summary")
def summary(user: Current, db: Database) -> Data:
    return ok(records.summary(db, MODULES[user.role], user.role == "sales"))
