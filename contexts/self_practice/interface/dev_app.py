"""独立开发服务器（N-04）：只装配练习接口，不 import `api/`。

为什么独立：`.importlinter` 禁止 contexts → api，但前端联调需要一个能单独
启动的 FastAPI（端口 8001），自带 CORS 与统一异常处理。生产环境由
`api/main.py` 的 `api/routes/practice.py` 聚合同一份 router。

启动：
    uvicorn contexts.self_practice.interface.dev_app:app --port 8001 --reload

注意：不能依赖 `api/main.py` 调 `load_dotenv()`，本模块必须自己调一次，
否则 `.env` 的 LLM_* / DATABASE_URL 不生效（见开发规划 §6.1）。
"""

from __future__ import annotations

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.encoders import jsonable_encoder  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402

from contexts.self_practice.interface.routes import router  # noqa: E402
from shared.common.exception import AppError, ErrorCode  # noqa: E402
from shared.infrastructure.observability import configure_logging  # noqa: E402
from shared.infrastructure.web.response import fail  # noqa: E402

app = FastAPI(title="码帮智 · 练习服务（dev）", version="0.1.0")
configure_logging()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def _handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.http_status, content=fail(exc.code, exc.message))


@app.exception_handler(RequestValidationError)
async def _handle_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=fail(
            ErrorCode.VALIDATION_ERROR, "请求参数不合法", jsonable_encoder(exc.errors())
        ),
    )


app.include_router(router, prefix="/api/v1/practice", tags=["practice"])


@app.get("/api/v1/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "practice"}


__all__ = ["app"]
