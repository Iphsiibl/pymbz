"""FastAPI 应用入口。

启动（开发）：uvicorn api.main:app --reload
健康检查：GET /api/v1/health
接口文档：GET /docs

路由前缀统一 /api/v1（规划 :49）。各领域的 router 由组长在 Day 6 统一聚合
（规划 :174「组长聚合路由」），见 api/routes/<领域>.py 里的注释。
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from dotenv import load_dotenv

load_dotenv()  # .env 中的 DATABASE_URL / LLM_* 必须在任何 shared 导入前生效

from fastapi import Depends, FastAPI  # noqa: E402

from api import APP_VERSION  # noqa: E402
from api.handlers import register_exception_handlers  # noqa: E402
from api.routes import admin, analytics, auth, catalog, health, me, practice, sales, teaching  # noqa: E402
from shared.infrastructure.auth.config import secret_key  # noqa: E402
from shared.infrastructure.auth.dependencies import require_student  # noqa: E402
from shared.infrastructure.observability import configure_logging, get_logger  # noqa: E402

logger = get_logger(__name__)


@asynccontextmanager
async def _lifespan(_: FastAPI):
    """启动恢复残留出题任务；退出时关闭后台线程池（决策 D-26）。"""
    try:
        from contexts.self_practice.interface.dependencies import (  # noqa: PLC0415
            recover_stale_generations,
        )

        recover_stale_generations()
    except Exception as exc:  # 表尚未建好等场景不阻断启动
        logger.warning("启动恢复出题任务跳过：%s", exc)
    try:
        yield
    finally:
        try:
            from contexts.self_practice.interface.dependencies import (  # noqa: PLC0415
                shutdown_generation_runner,
            )

            shutdown_generation_runner()
        except Exception as exc:
            logger.warning("关闭出题线程池失败：%s", exc)


def create_app() -> FastAPI:
    configure_logging()
    # 决策 D-19：启动即确定 JWT 签名密钥——设置了 AUTH_SECRET_KEY 就用它；
    # 未设置则此刻生成进程内随机密钥并在启动日志打 WARNING 提示
    # （而不是等第一个请求才提示）。服务器部署未设置时由容器入口自动生成并
    # 持久化（scripts/docker-entrypoint.sh），不会走到这条回退路径。
    secret_key()
    app = FastAPI(
        title="码帮智 · 教育智能体平台",
        version=APP_VERSION,
        description="DDD 限界上下文 + Ports & Adapters 的模块化单体",
        docs_url="/docs",
        openapi_url="/openapi.json",
        lifespan=_lifespan,
    )
    register_exception_handlers(app)

    app.include_router(admin.router, prefix="/api/v1/admin", tags=["admin"])
    app.include_router(health.router, prefix="/api/v1", tags=["health"])
    app.include_router(sales.router, prefix="/api/v1/sales", tags=["sales"])
    # 智能助教：领域 router 自带 `/teaching` 前缀与 tags，这里只挂 `/api/v1`，
    # 最终路径 /api/v1/teaching/ask（契约 §2.4）
    app.include_router(teaching.router, prefix="/api/v1")
    # 决策 D-19：练习 / 学情 / 我的课程 / 个人中心是**受保护接口**，
    # 学员 id 从令牌取；未带令牌 401，令牌里的学员与请求里的 studentId 不一致 403。
    # 鉴权依赖挂在**组合根**（api/main.py）上，不改各领域自己的 router，
    # 组员的领域代码与测试都不受影响。
    app.include_router(
        practice.router,
        prefix="/api/v1/practice",
        tags=["practice"],
        dependencies=[Depends(require_student)],
    )
    app.include_router(
        analytics.router,
        prefix="/api/v1/analytics",
        tags=["analytics"],
        dependencies=[Depends(require_student)],
    )
    # 平台门户（组长维护）：课程目录只读 + 学员登录 + 我的课程 / 个人中心
    app.include_router(catalog.router, prefix="/api/v1/catalog", tags=["catalog"])
    app.include_router(auth.router, prefix="/api/v1/auth", tags=["auth"])
    app.include_router(
        me.router,
        prefix="/api/v1/me",
        tags=["me"],
        dependencies=[Depends(require_student)],
    )
    return app


app = create_app()
