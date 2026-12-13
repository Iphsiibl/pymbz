from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from contexts.admin_console.domain.access import Operator
from contexts.admin_console.infrastructure.accounts import verify
from shared.common.exception import AuthTokenRequiredError
from shared.infrastructure.db import get_session

Database = Annotated[Session, Depends(get_session)]


def current_operator(
    db: Database,
    auth: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))],
) -> Operator:
    if auth is None:
        raise AuthTokenRequiredError()
    return verify(db, auth.credentials)


Current = Annotated[Operator, Depends(current_operator)]
