"""application / infrastructure 层单测：平台门户用例与演示账号实现。

用例注入 Fake 端口（不碰数据库），演示账号与 token 用内存实现。
"""

from __future__ import annotations

import pytest

from contexts.platform.application.service import (
    CourseQuery,
    DemoLoginUseCase,
    ListCategoriesUseCase,
    ListCoursesUseCase,
    ListDemoAccountsUseCase,
    LoginCommand,
)
from contexts.platform.domain.models import CategoryNode, CourseCard, CoursePage
from contexts.platform.infrastructure.demo_accounts import (
    DEMO_ACCOUNTS,
    InMemoryDemoAccountRepository,
    InMemoryTokenStore,
)
from shared.common.exception.codes import ErrorCode
from shared.common.exception.exceptions import AuthError


class FakeCatalog:
    """记录调用参数的 Fake 端口。"""

    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.page = CoursePage(items=(), total=0, page=1, page_size=9)
        self.categories = (CategoryNode(level1="人工智能", children=("机器学习",)),)

    def list_courses(self, **kwargs) -> CoursePage:
        self.calls.append(kwargs)
        return self.page

    def list_categories(self) -> tuple[CategoryNode, ...]:
        return self.categories


def test_list_courses_clamps_page_and_page_size() -> None:
    catalog = FakeCatalog()
    use_case = ListCoursesUseCase(catalog)

    use_case.execute(CourseQuery(page=0, page_size=999))

    assert catalog.calls[0]["page"] == 1
    assert catalog.calls[0]["page_size"] == ListCoursesUseCase.MAX_PAGE_SIZE


def test_list_courses_strips_blank_keyword() -> None:
    catalog = FakeCatalog()
    use_case = ListCoursesUseCase(catalog)

    use_case.execute(CourseQuery(keyword="   "))

    assert catalog.calls[0]["keyword"] is None


def test_list_categories_use_case_returns_catalog_categories() -> None:
    catalog = FakeCatalog()

    assert ListCategoriesUseCase(catalog).execute() == catalog.categories


def test_course_page_total_pages_rounds_up() -> None:
    page = CoursePage(
        items=(CourseCard(course_id="c1", title="课程"),),
        total=7,
        page=1,
        page_size=3,
    )

    assert page.total_pages == 3
    assert page.to_api()["totalPages"] == 3
    assert page.to_api()["items"][0]["courseId"] == "c1"


def test_demo_login_issues_token() -> None:
    accounts = InMemoryDemoAccountRepository()
    tokens = InMemoryTokenStore()
    use_case = DemoLoginUseCase(accounts=accounts, tokens=tokens)

    session = use_case.execute(LoginCommand(username=" stu_1001 ", password="stu123"))

    assert session.token
    assert session.account.username == "stu_1001"
    assert session.expires_in == DemoLoginUseCase.DEFAULT_TTL_SECONDS
    assert tokens.resolve(session.token) == accounts.authenticate("stu_1001", "stu123")


def test_demo_login_raises_auth_error_on_bad_credentials() -> None:
    use_case = DemoLoginUseCase(
        accounts=InMemoryDemoAccountRepository(), tokens=InMemoryTokenStore()
    )

    with pytest.raises(AuthError) as excinfo:
        use_case.execute(LoginCommand(username="stu_1001", password="nope"))

    assert excinfo.value.code == ErrorCode.AUTH_INVALID_CREDENTIALS
    assert excinfo.value.http_status == 401


def test_demo_account_repository_lists_only_student_account() -> None:
    accounts = InMemoryDemoAccountRepository()

    assert accounts.list_accounts() == DEMO_ACCOUNTS
    assert len(DEMO_ACCOUNTS) == 1
    assert DEMO_ACCOUNTS[0].username == "stu_1001"
    # 已移除的教师 / 管理员演示账号不能再通过认证
    assert accounts.authenticate("tea_1001", "tea123") is None
    assert accounts.authenticate("adm_1001", "adm123") is None


def test_token_store_expires_token() -> None:
    clock = {"now": 0.0}
    store = InMemoryTokenStore(clock=lambda: clock["now"])
    account = DEMO_ACCOUNTS[0]

    token = store.issue(account, ttl_seconds=10)
    assert store.resolve(token) == account

    clock["now"] = 11.0
    assert store.resolve(token) is None


def test_list_demo_accounts_use_case_returns_accounts() -> None:
    use_case = ListDemoAccountsUseCase(accounts=InMemoryDemoAccountRepository())

    accounts = use_case.execute()

    assert [account.username for account in accounts] == ["stu_1001"]
    # 演示口令只在演示账号清单里出现，登录响应不回显
    assert accounts[0].password == "stu123"
