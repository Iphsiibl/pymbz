"""统一异常处理。

需求书 §11.3（:766-771）：隐藏内部错误，返回用户可理解的提示。
领域/应用层只抛 AppError 子类，路由里不要写 try/except。
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from shared.common.exception import AppError, ErrorCode
from shared.infrastructure.observability import get_logger
from shared.infrastructure.web.response import fail

logger = get_logger(__name__)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        logger.info("业务异常 %s %s -> %s", request.method, request.url.path, exc.code)
        return JSONResponse(
            status_code=exc.http_status,
            content=fail(exc.code, exc.message),
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=fail(
                ErrorCode.VALIDATION_ERROR,
                "请求参数不合法",
                # 只保留字段位置和错误分类，Pydantic 的 input/ctx 可能包含整个登录请求。
                data=[{"loc": issue["loc"], "type": issue["type"]} for issue in exc.errors()],
            ),
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        # 内部细节只进日志，不进响应体
        logger.exception("未预期异常 %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content=fail(ErrorCode.INTERNAL_ERROR, "服务内部错误，请稍后重试"),
        )
