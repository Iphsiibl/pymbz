"""FastAPI 应用入口。

启动（开发）：uvicorn api.main:app --reload
健康检查：GET /api/v1/health
接口文档：GET /docs

路由前缀统一 /api/v1（规划 :49）。各领域的 router 由组长在 Day 6 统一聚合
（规划 :174「组长聚合路由」），见 api/routes/<领域>.py 里的注释。
"""

from __future__ import annotations

from dotenv import load_dotenv

load_dotenv()  # .env 中的 DATABASE_URL / LLM_* 必须在任何 shared 导入前生效

from fastapi import FastAPI  # noqa: E402

from api import APP_VERSION
from api.handlers import register_exception_handlers
from api.routes import analytics, auth, catalog, health, me, practice, sales, teaching
from shared.infrastructure.observability import configure_logging


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(
        title="码帮智 · 教育智能体平台",
        version=APP_VERSION,
        description="DDD 限界上下文 + Ports & Adapters 的模块化单体",
        docs_url="/docs",
        openapi_url="/openapi.json",
    )
    register_exception_handlers(app)

    app.include_router(health.router, prefix="/api/v1", tags=["health"])
    app.include_router(sales.router, prefix="/api/v1/sales", tags=["sales"])
    app.include_router(teaching.router, prefix="/api/v1/teaching", tags=["teaching"])
    app.include_router(practice.router, prefix="/api/v1/practice", tags=["practice"])
    app.include_router(analytics.router, prefix="/api/v1/analytics", tags=["analytics"])
    # 平台门户（组长维护）：课程目录只读 + 演示账号登录 + 我的课程 / 个人中心
    app.include_router(catalog.router, prefix="/api/v1/catalog", tags=["catalog"])
    app.include_router(auth.router, prefix="/api/v1/auth", tags=["auth"])
    app.include_router(me.router, prefix="/api/v1/me", tags=["me"])
    return app


app = create_app()
