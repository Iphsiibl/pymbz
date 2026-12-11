"""平台门户的用例。

- 课程列表：分类（一级 / 二级）+ 关键词搜索 + 分页；
- 分类导航：给首页的分类胶囊；
- 演示登录：校验演示账号口令并签发一个简单 token；
- 我的课程 / 个人中心：按当前登录账号读本地学习数据（只读本地表）。

用例只做编排与边界归一（页码 / 每页条数 / 关键词空白），
真正的查询在 infrastructure 的端口实现里。
"""

from __future__ import annotations

from dataclasses import dataclass

from contexts.platform.domain.models import (
    CategoryNode,
    CoursePage,
    DemoAccount,
    LearningSnapshot,
    LoginSession,
    MyCoursePage,
    ProfileSummary,
)
from contexts.platform.domain.ports import (
    CourseCatalogPort,
    DemoAccountPort,
    LearningRepositoryPort,
    TokenStorePort,
)
from shared.common.exception.exceptions import AuthError


@dataclass(frozen=True, slots=True)
class CourseQuery:
    """课程列表查询条件。"""

    level1: str | None = None
    level2: str | None = None
    keyword: str | None = None
    page: int = 1
    page_size: int = 9


class ListCoursesUseCase:
    """课程列表（分类 + 搜索 + 分页）。"""

    MAX_PAGE_SIZE = 24

    def __init__(self, catalog: CourseCatalogPort) -> None:
        self._catalog = catalog

    def execute(self, query: CourseQuery) -> CoursePage:
        page = max(1, query.page)
        page_size = min(max(1, query.page_size), self.MAX_PAGE_SIZE)
        keyword = (query.keyword or "").strip() or None
        return self._catalog.list_courses(
            level1=query.level1,
            level2=query.level2,
            keyword=keyword,
            page=page,
            page_size=page_size,
        )


class ListCategoriesUseCase:
    """分类导航。"""

    def __init__(self, catalog: CourseCatalogPort) -> None:
        self._catalog = catalog

    def execute(self) -> tuple[CategoryNode, ...]:
        return self._catalog.list_categories()


@dataclass(frozen=True, slots=True)
class LoginCommand:
    """登录入参。"""

    username: str
    password: str


class DemoLoginUseCase:
    """演示账号登录。

    口令错误时抛 `AuthError`（401 / `70001`），由 api/handlers.py 转成统一信封。
    """

    DEFAULT_TTL_SECONDS = 24 * 3600

    def __init__(
        self,
        accounts: DemoAccountPort,
        tokens: TokenStorePort,
        *,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
    ) -> None:
        self._accounts = accounts
        self._tokens = tokens
        self._ttl = ttl_seconds

    def execute(self, command: LoginCommand) -> LoginSession:
        account = self._accounts.authenticate(command.username.strip(), command.password)
        if account is None:
            raise AuthError("账号或密码不正确")
        # 累计登录次数 / 最近登录日期：进程内计数，个人中心要展示
        self._accounts.record_login(account.account_id)
        token = self._tokens.issue(account, ttl_seconds=self._ttl)
        return LoginSession(token=token, account=account, expires_in=self._ttl)


class ListDemoAccountsUseCase:
    """演示账号清单（登录页的快捷入口）。"""

    def __init__(self, accounts: DemoAccountPort) -> None:
        self._accounts = accounts

    def execute(self) -> tuple[DemoAccount, ...]:
        return self._accounts.list_accounts()


class ResolveSessionUseCase:
    """按 token 解析当前登录账号。

    token 无效或已过期时抛 `AuthError`（401 / `70001`），
    由 api/handlers.py 转成统一信封。
    """

    def __init__(self, tokens: TokenStorePort) -> None:
        self._tokens = tokens

    def execute(self, token: str) -> DemoAccount:
        cleaned = (token or "").strip()
        if not cleaned:
            raise AuthError("请先登录")
        account = self._tokens.resolve(cleaned)
        if account is None:
            raise AuthError("登录状态已失效，请重新登录")
        return account


class ListMyCoursesUseCase:
    """「我的课程」：该学员有学习记录的课程。"""

    MAX_PAGE_SIZE = 24

    def __init__(self, learning: LearningRepositoryPort) -> None:
        self._learning = learning

    def execute(
        self,
        *,
        student_id: str,
        keyword: str | None = None,
        page: int = 1,
        page_size: int = 8,
    ) -> MyCoursePage:
        normalized_page = max(1, page)
        normalized_size = min(max(1, page_size), self.MAX_PAGE_SIZE)
        cleaned_keyword = (keyword or "").strip() or None
        return self._learning.list_my_courses(
            student_id=student_id,
            keyword=cleaned_keyword,
            page=normalized_page,
            page_size=normalized_size,
        )


class GetMyProfileUseCase:
    """「个人中心」：账号信息 + 本地学习事实。

    上游 `getMemberInfo` 里的手机号 / 班级 / 学校学号 / VIP / 头像等字段，
    本地**没有数据源**，一律给 None（前端显示「未绑定 / 未填写」），
    不编造。学习时长与进度来自 `LearningRepositoryPort`。
    """

    def __init__(self, learning: LearningRepositoryPort, accounts: DemoAccountPort) -> None:
        self._learning = learning
        self._accounts = accounts

    def execute(self, account: DemoAccount) -> ProfileSummary:
        student_id = account.student_id
        snapshot = (
            self._learning.get_learning_snapshot(student_id=student_id)
            if student_id
            else LearningSnapshot()
        )
        login_stat = self._accounts.login_stat(account.account_id)
        return ProfileSummary(
            account_id=account.account_id,
            username=account.username,
            display_name=account.display_name,
            role=account.role,
            student_id=student_id,
            mobile=None,
            avatar=None,
            sign=None,
            vip_level=0,
            class_id=None,
            school=None,
            sid=None,
            age=None,
            disabled=False,
            login_times=login_stat.times,
            last_login_at=login_stat.last_login_at,
            joined_at=None,
            updated_at=login_stat.last_login_at,
            snapshot=snapshot,
        )
