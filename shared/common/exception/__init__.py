"""shared.common.exception：错误码与异常类型。"""

from shared.common.exception.codes import ErrorCode
from shared.common.exception.exceptions import (
    AppError,
    AuthAccountDisabledError,
    AuthError,
    AuthStudentMismatchError,
    AuthTokenInvalidError,
    AuthTokenRequiredError,
    ConflictError,
    DailyLimitExceededError,
    LLMInvalidJsonError,
    LLMUnavailableError,
    NotFoundError,
    ValidationError,
)

__all__ = [
    "AppError",
    "AuthAccountDisabledError",
    "AuthError",
    "AuthStudentMismatchError",
    "AuthTokenInvalidError",
    "AuthTokenRequiredError",
    "ConflictError",
    "DailyLimitExceededError",
    "ErrorCode",
    "LLMInvalidJsonError",
    "LLMUnavailableError",
    "NotFoundError",
    "ValidationError",
]
