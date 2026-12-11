"""shared.common.exception：错误码与异常类型。"""

from shared.common.exception.codes import ErrorCode
from shared.common.exception.exceptions import (
    AppError,
    AuthError,
    ConflictError,
    DailyLimitExceededError,
    LLMInvalidJsonError,
    LLMUnavailableError,
    NotFoundError,
    ValidationError,
)

__all__ = [
    "AppError",
    "AuthError",
    "ConflictError",
    "DailyLimitExceededError",
    "ErrorCode",
    "LLMInvalidJsonError",
    "LLMUnavailableError",
    "NotFoundError",
    "ValidationError",
]
