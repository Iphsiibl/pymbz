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


class LLMTimeoutError(LLMUnavailableError):
    """LLM 单次请求超时。

    继承 `LLMUnavailableError`，现有 `except LLMUnavailableError` 不受影响；
    前端可据 `30003` 区分「响应超时」与「服务不可用」，给出不同提示。
    """

    code = ErrorCode.LLM_TIMEOUT
    http_status = 504
    message = "智能服务响应超时，请稍后重试"


class LLMRateLimitedError(LLMUnavailableError):
    """上游限流（HTTP 429）。

    继承 `LLMUnavailableError`；与练习每日限额（`20001`）同为 429，但 code 不同，
    前端可区分「模型繁忙」与「今日次数用完」。
    """

    code = ErrorCode.LLM_RATE_LIMITED
    http_status = 429
    message = "智能服务繁忙，请稍后重试"


class PracticeGenerationEmptyError(AppError):
    """出题结果为空（未扣除每日次数）。

    所有视频都失败或未产出有效题目时抛出；不继承 `LLMUnavailableError`，
    以便与「服务不可用」区分开（`20008`）。
    """

    code = ErrorCode.PRACTICE_GENERATION_EMPTY
    http_status = 503
    message = "本次未生成有效题目，未扣除出题次数，请稍后重试"


class AuthError(AppError):
    """登录失败（手机号或口令不对）。

    决策 D-19：账号由本系统自管，密码走 bcrypt 校验。
    **错误文案不区分"账号不存在"与"口令错误"**，避免被用来探测账号是否存在。
    """

    code = ErrorCode.AUTH_INVALID_CREDENTIALS
    http_status = 401
    message = "账号或密码不正确"


class AuthTokenRequiredError(AppError):
    """受保护接口没带令牌。"""

    code = ErrorCode.AUTH_TOKEN_REQUIRED
    http_status = 401
    message = "请先登录"


class AuthTokenInvalidError(AppError):
    """令牌无效、被篡改或已过期。"""

    code = ErrorCode.AUTH_TOKEN_INVALID
    http_status = 401
    message = "登录状态已失效，请重新登录"


class AuthStudentMismatchError(AppError):
    """请求里的学员 id 与令牌里的不是同一个人。"""

    code = ErrorCode.AUTH_STUDENT_MISMATCH
    http_status = 403
    message = "无权访问其他学员的数据"


class AuthAccountDisabledError(AppError):
    """账号被停用。"""

    code = ErrorCode.AUTH_ACCOUNT_DISABLED
    http_status = 403
    message = "账号已被停用，请联系客服"


class AuthMobileRegisteredError(AppError):
    """注册手机号已被占用（决策 D-21：学员自助注册）。

    与登录不同——注册**必须**明确告知"手机号已注册"（否则用户无法区分
    该换手机号还是该去登录），因此这里不套用登录的"不泄露账号存在性"口径。
    """

    code = ErrorCode.AUTH_MOBILE_REGISTERED
    http_status = 409
    message = "该手机号已注册，请直接登录"


class LLMInvalidJsonError(AppError):
    """LLM 输出非 JSON 且重试后仍失败（需求书 :784）。"""

    code = ErrorCode.LLM_INVALID_JSON
    http_status = 502
    message = "智能服务输出异常，已丢弃本次结果"
