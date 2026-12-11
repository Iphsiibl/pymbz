"""平台门户 REST 路由。

挂载点：`api/routes/catalog.py` 把 `catalog_router` 挂到 `/api/v1/catalog` 下，
`api/routes/auth.py` 把 `auth_router` 挂到 `/api/v1/auth` 下，
`api/routes/me.py` 把 `me_router` 挂到 `/api/v1/me` 下（组长聚合）。

完整路径：
- `GET  /api/v1/catalog/courses`   课程列表（分类 + 关键词 + 分页）
- `GET  /api/v1/catalog/categories` 分类导航
- `POST /api/v1/auth/login`         演示账号登录
- `GET  /api/v1/auth/demo-accounts` 演示账号清单（登录页一键填充）
- `GET  /api/v1/me/courses`         我的课程（该学员有学习记录的课程）
- `GET  /api/v1/me/profile`         个人中心（账号信息 + 本地学习事实）

路由层不写 try/except，异常统一由 api/handlers.py 转成 {code, message, data}。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, Query

from contexts.platform.application.service import (
    CourseQuery,
    DemoLoginUseCase,
    GetMyProfileUseCase,
    ListCategoriesUseCase,
    ListCoursesUseCase,
    ListDemoAccountsUseCase,
    ListMyCoursesUseCase,
    LoginCommand,
    ResolveSessionUseCase,
)
from contexts.platform.interface.dependencies import (
    get_demo_accounts_use_case,
    get_get_my_profile_use_case,
    get_list_categories_use_case,
    get_list_courses_use_case,
    get_list_my_courses_use_case,
    get_login_use_case,
    get_resolve_session_use_case,
)
from contexts.platform.interface.schemas import LoginRequest
from shared.infrastructure.web.response import ok

catalog_router = APIRouter()
auth_router = APIRouter()
me_router = APIRouter()


@catalog_router.get("/courses")
def list_courses(
    level1: str | None = Query(default=None, max_length=100, description="一级分类"),
    level2: str | None = Query(default=None, max_length=100, description="二级分类"),
    keyword: str | None = Query(default=None, max_length=100, description="标题/简介关键词"),
    page: int = Query(default=1, ge=1, le=1000, description="页码，从 1 开始"),
    page_size: int = Query(default=9, ge=1, le=24, alias="pageSize", description="每页条数"),
    use_case: ListCoursesUseCase = Depends(get_list_courses_use_case),
) -> dict[str, Any]:
    """课程列表：分类 + 关键词 + 分页。只读本地 course / chapter / video。"""
    outcome = use_case.execute(
        CourseQuery(
            level1=level1,
            level2=level2,
            keyword=keyword,
            page=page,
            page_size=page_size,
        )
    )
    return ok(outcome.to_api())


@catalog_router.get("/categories")
def list_categories(
    use_case: ListCategoriesUseCase = Depends(get_list_categories_use_case),
) -> dict[str, Any]:
    """分类导航：一级分类 + 各自的二级分类。"""
    categories = [node.to_api() for node in use_case.execute()]
    return ok({"categories": categories})


@auth_router.post("/login")
def login(
    payload: LoginRequest,
    use_case: DemoLoginUseCase = Depends(get_login_use_case),
) -> dict[str, Any]:
    """演示账号登录：账号口令正确则发一个简单 token。

    口令错误返回 401 + `70001 AUTH_INVALID_CREDENTIALS`。
    """
    outcome = use_case.execute(
        LoginCommand(username=payload.username, password=payload.password)
    )
    return ok(outcome.to_api())


@auth_router.get("/demo-accounts")
def demo_accounts(
    use_case: ListDemoAccountsUseCase = Depends(get_demo_accounts_use_case),
) -> dict[str, Any]:
    """演示账号清单（含明文口令，登录页一键填充用；仅演示环境）。"""
    accounts = [account.to_api() for account in use_case.execute()]
    return ok({"accounts": accounts})


def _bearer_token(authorization: str | None) -> str:
    """从 `Authorization: Bearer <token>` 里取出 token。"""
    raw = (authorization or "").strip()
    if not raw:
        return ""
    if raw.lower().startswith("bearer "):
        return raw[7:].strip()
    return raw


@me_router.get("/courses")
def my_courses(
    authorization: str | None = Header(default=None, description="Bearer <token>"),
    keyword: str | None = Query(default=None, max_length=100, description="课程名关键词"),
    page: int = Query(default=1, ge=1, le=1000, description="页码，从 1 开始"),
    page_size: int = Query(default=8, ge=1, le=24, alias="pageSize", description="每页条数"),
    session_use_case: ResolveSessionUseCase = Depends(get_resolve_session_use_case),
    use_case: ListMyCoursesUseCase = Depends(get_list_my_courses_use_case),
) -> dict[str, Any]:
    """我的课程：当前登录账号**有学习记录**的课程（本地没有订单表）。

    未登录 / token 失效返回 401（`70001`）。
    """
    account = session_use_case.execute(_bearer_token(authorization))
    student_id = account.student_id
    if not student_id:
        return ok(MyCoursePage(items=(), total=0, page=page, page_size=page_size).to_api())
    outcome = use_case.execute(
        student_id=student_id,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )
    return ok(outcome.to_api())


@me_router.get("/profile")
def my_profile(
    authorization: str | None = Header(default=None, description="Bearer <token>"),
    session_use_case: ResolveSessionUseCase = Depends(get_resolve_session_use_case),
    use_case: GetMyProfileUseCase = Depends(get_get_my_profile_use_case),
) -> dict[str, Any]:
    """个人中心：账号信息 + 本地学习事实。

    手机号 / 班级 / 学校学号 / VIP 等本地没有数据源，字段给 null，
    前端显示「未绑定 / 未填写」，**不编造**。
    """
    account = session_use_case.execute(_bearer_token(authorization))
    return ok(use_case.execute(account).to_api())


__all__ = ["auth_router", "catalog_router", "me_router"]
