from __future__ import annotations

import hmac
from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from contexts.admin_console.domain.access import MODULES, Operator
from shared.common.exception import AuthError, AuthTokenInvalidError
from shared.infrastructure.auth.config import secret_key
from shared.infrastructure.auth.passwords import DUMMY_PASSWORD_HASH, verify_password
from shared.infrastructure.db.models import AdminUser

AUDIENCE = "mbz-admin"


def _key() -> bytes:
    return hmac.digest(secret_key().encode(), AUDIENCE.encode(), "sha256")


def authenticate(db: Session, username: str, password: str) -> dict[str, object]:
    user = db.scalar(select(AdminUser).where(AdminUser.username == username))
    hashed = user.password_hash if user else DUMMY_PASSWORD_HASH
    if (
        len(password.encode()) > 72
        or not verify_password(password, hashed)
        or not user
        or not user.enabled
        or user.role not in MODULES
    ):
        raise AuthError()
    operator = Operator(user.admin_id, user.username, user.role)
    token = jwt.encode(
        {
            "sub": operator.admin_id,
            "role": operator.role,
            "aud": AUDIENCE,
            "exp": datetime.now(UTC) + timedelta(hours=4),
        },
        _key(),
        algorithm="HS256",
    )
    return {"token": token, **operator.profile()}


def verify(db: Session, token: str) -> Operator:
    try:
        claims = jwt.decode(
            token,
            _key(),
            algorithms=["HS256"],
            audience=AUDIENCE,
            options={"require": ["exp", "sub", "role"]},
        )
    except jwt.InvalidTokenError as exc:
        raise AuthTokenInvalidError() from exc
    user = db.get(AdminUser, claims["sub"])
    if not user or not user.enabled or user.role not in MODULES or user.role != claims["role"]:
        raise AuthTokenInvalidError()
    return Operator(user.admin_id, user.username, user.role)
