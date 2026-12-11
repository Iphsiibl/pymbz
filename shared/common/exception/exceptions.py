"""业务异常。

约定：领域/应用层只抛 AppError 的子类，interface 层不写 try/except，
统一由 api/handlers.py 转成 {code, message, data} 响应（需求书 §11.3 :766-771：隐藏内部错误）。
"""

from __future__ import annotations

from shared.common.exception.codes import ErrorCode


class AppError(Exception):
    """所有业务异常的基类。"""

    code: ErrorCode = ErrorCode.INTERNAL_ERROR
    http_status: int = 500
    message: str = "服务内部错误"

    def __init__(self, message: str | None = None, *, code: ErrorCode | None = None) -> None:
        self.message = message or self.message
        if code is not None:
            self.code = code
        super().__init__(self.message)


class ValidationError(AppError):
    code = ErrorCode.VALIDATION_ERROR
    http_status = 422
    message = "请求参数不合法"


class NotFoundError(AppError):
    code = ErrorCode.NOT_FOUND
    http_status = 404
    message = "资源不存在"


class ConflictError(AppError):
    code = ErrorCode.CONFLICT
    http_status = 409
    message = "资源状态冲突"


class DailyLimitExceededError(AppError):
    """每日出题限额（需求书 FR-040 :656）。"""

    code = ErrorCode.PRACTICE_DAILY_LIMIT_EXCEEDED
    http_status = 429
    message = "今日出题次数已达上限"


class LLMUnavailableError(AppError):
    """LLM 不可用（需求书 §11.1 :749-757：重试一次后降级）。"""

    code = ErrorCode.LLM_UNAVAILABLE
    http_status = 503
    message = "智能服务暂时不可用，请稍后重试"


class AuthError(AppError):
    """演示登录失败（账号或口令不对）。

    演示登录**不是安全方案**：没有密码哈希、没有 JWT，口令是明文常量。
    """

    code = ErrorCode.AUTH_INVALID_CREDENTIALS
    http_status = 401
    message = "账号或密码不正确"


class LLMInvalidJsonError(AppError):
    """LLM 输出非 JSON 且重试后仍失败（需求书 :784）。"""

    code = ErrorCode.LLM_INVALID_JSON
    http_status = 502
    message = "智能服务输出异常，已丢弃本次结果"
