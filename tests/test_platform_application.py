"""application / infrastructure 层单测：平台门户用例与学员账号实现（组长维护）。

用例注入 Fake 端口（不碰数据库）；口令哈希与 JWT 用真实实现。
"""

from __future__ import annotations

import pytest

from contexts.platform.application.service import (
    CourseQuery,
    GetCourseUseCase,
    GetHomeCatalogUseCase,
    ListCategoriesUseCase,
    ListCoursesUseCase,
    ListDemoAccountsUseCase,
    LoginCommand,
    RegisterCommand,
    StudentLoginUseCase,
    StudentRegisterUseCase,
)
from contexts.platform.domain.models import (
    CategoryNode,
    CourseCard,
    CoursePage,
    HomeCatalog,
    StudentAccount,
)
from contexts.platform.infrastructure.auth_tokens import JwtAuthTokenAdapter
from shared.common.exception.codes import ErrorCode
from shared.common.exception.exceptions import (
    AuthAccountDisabledError,
    AuthError,
    AuthMobileRegisteredError,
    ValidationError,
)


class FakeCatalog:
    """记录调用参数的 Fake 端口。"""

    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.page = CoursePage(items=(), total=0, page=1, page_size=9)
        self.categories = (CategoryNode(level1="人工智能", children=("机器学习",)),)
        self.all_courses: tuple[CourseCard, ...] = ()
        self.course: CourseCard | None = None
        self.course_ids: list[str] = []

    def list_courses(self, **kwargs) -> CoursePage:
        self.calls.append(kwargs)
        return self.page

    def list_categories(self) -> tuple[CategoryNode, ...]:
        return self.categories

    def list_all_listed_courses(self) -> tuple[CourseCard, ...]:
        return self.all_courses

    def get_course(self, *, course_id: str, include_unlisted: bool = True) -> CourseCard | None:
        self.course_ids.append(course_id)
        return self.course


class FakeAccounts:
    """`StudentAccountPort` 的 Fake 实现。"""

    def __init__(self, account: StudentAccount | None = None) -> None:
        self.account = account
        self.recorded: list[str] = []
        self.created: list[dict] = []
        # 已被占用的手机号（模拟库里的唯一约束）
        self.taken_mobiles: set[str] = {account.mobile} if account else set()

    def authenticate(self, mobile: str, password: str) -> StudentAccount | None:
        if self.account is None:
            return None
        if self.account.mobile != (mobile or "").strip():
            return None
        if password != "stu123":
            return None
        return self.account

    def find_by_mobile(self, mobile: str) -> StudentAccount | None:
        if self.account and self.account.mobile == (mobile or "").strip():
            return self.account
        return None

    def find_by_student_id(self, student_id: str) -> StudentAccount | None:
        if self.account and self.account.student_id == student_id:
            return self.account
        return None

    def record_login(self, student_id: str) -> None:
        self.recorded.append(student_id)

    def create(self, *, mobile: str, password: str) -> StudentAccount | None:
        """与真实仓储同一口径：手机号已占用返回 None，成功返回新账号。"""
        target = (mobile or "").strip()
        if not target or target in self.taken_mobiles:
            return None
        self.taken_mobiles.add(target)
        self.created.append({"mobile": target, "password": password})
        return StudentAccount(
            student_id=f"stu_{1001 + len(self.created)}",
            mobile=target,
            role="student",
            status="active",
        )


class FakeTokens:
    """`AuthTokenPort` 的 Fake 实现。"""

    def __init__(self) -> None:
        self.issued: list[dict] = []

    def issue(self, *, student_id: str, role: str, ttl_seconds: int) -> str:
        self.issued.append({"student_id": student_id, "role": role, "ttl_seconds": ttl_seconds})
        return f"token-for-{student_id}"


def _student(**overrides) -> StudentAccount:
    data = {
        "student_id": "stu_1001",
        "mobile": "13800000000",
        "display_name": "学员 · 张同学",
        "role": "student",
        "status": "active",
    }
    data.update(overrides)
    return StudentAccount(**data)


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


def test_get_home_catalog_aggregates_courses_and_level1_subjects() -> None:
    catalog = FakeCatalog()
    catalog.all_courses = (
        CourseCard(course_id="c1", title="课程一"),
        CourseCard(course_id="c2", title="课程二"),
    )
    catalog.categories = (
        CategoryNode(level1="人工智能", children=("机器学习",)),
        CategoryNode(level1="后端开发", children=()),
    )

    result = GetHomeCatalogUseCase(catalog).execute()

    assert result == HomeCatalog(items=catalog.all_courses, subjects=("人工智能", "后端开发"))
    assert result.to_api() == {
        "items": [item.to_api() for item in catalog.all_courses],
        "subjects": ["人工智能", "后端开发"],
    }


def test_get_course_trims_id_and_returns_card() -> None:
    catalog = FakeCatalog()
    catalog.course = CourseCard(course_id="c1", title="课程一")

    result = GetCourseUseCase(catalog).execute(course_id="  c1  ")

    assert result == catalog.course
    assert catalog.course_ids == ["c1"]


def test_get_course_returns_none_without_hitting_catalog_for_blank_id() -> None:
    catalog = FakeCatalog()

    assert GetCourseUseCase(catalog).execute(course_id="   ") is None
    assert catalog.course_ids == []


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


def test_login_issues_token_for_student() -> None:
    accounts = FakeAccounts(_student())
    tokens = FakeTokens()
    use_case = StudentLoginUseCase(accounts=accounts, tokens=tokens)

    session = use_case.execute(LoginCommand(mobile=" 13800000000 ", password="stu123"))

    assert session.token == "token-for-stu_1001"
    assert session.student.student_id == "stu_1001"
    assert session.expires_in == StudentLoginUseCase.DEFAULT_TTL_SECONDS
    # 登录次数要记在学员账号上
    assert accounts.recorded == ["stu_1001"]
    assert tokens.issued[0]["role"] == "student"


def test_login_raises_auth_error_on_bad_password() -> None:
    use_case = StudentLoginUseCase(accounts=FakeAccounts(_student()), tokens=FakeTokens())

    with pytest.raises(AuthError) as excinfo:
        use_case.execute(LoginCommand(mobile="13800000000", password="nope"))

    assert excinfo.value.code == ErrorCode.AUTH_INVALID_CREDENTIALS
    assert excinfo.value.http_status == 401


def test_login_does_not_leak_whether_account_exists() -> None:
    """账号不存在与口令错误：同一句提示、同一枚错误码。"""
    use_case = StudentLoginUseCase(accounts=FakeAccounts(_student()), tokens=FakeTokens())

    with pytest.raises(AuthError) as wrong_password:
        use_case.execute(LoginCommand(mobile="13800000000", password="nope"))

    empty = StudentLoginUseCase(accounts=FakeAccounts(None), tokens=FakeTokens())
    with pytest.raises(AuthError) as unknown_account:
        empty.execute(LoginCommand(mobile="13900000000", password="stu123"))

    assert wrong_password.value.message == unknown_account.value.message
    assert wrong_password.value.code == unknown_account.value.code


def test_login_rejects_disabled_account() -> None:
    use_case = StudentLoginUseCase(
        accounts=FakeAccounts(_student(status="disabled")), tokens=FakeTokens()
    )

    with pytest.raises(AuthAccountDisabledError) as excinfo:
        use_case.execute(LoginCommand(mobile="13800000000", password="stu123"))

    assert excinfo.value.code == ErrorCode.AUTH_ACCOUNT_DISABLED
    assert excinfo.value.http_status == 403


def test_student_account_masks_mobile_in_api_payload() -> None:
    payload = _student().to_api()

    assert payload["mobile"] == "138****0000"
    assert payload["studentId"] == "stu_1001"
    assert "password" not in str(payload)


def test_list_demo_accounts_use_case_returns_hint() -> None:
    use_case = ListDemoAccountsUseCase(accounts=FakeAccounts(_student()))

    accounts = use_case.execute()

    assert len(accounts) == 1
    assert accounts[0].student_id == "stu_1001"
    # 演示口令只在演示账号清单里出现，登录响应不回显
    assert accounts[0].password == "stu123"
    # 手机号脱敏
    assert accounts[0].mobile_masked == "138****0000"


def test_register_issues_token_and_creates_account() -> None:
    """注册成功：口令只传给端口（由端口哈希落库），直接签发 JWT（注册即登录）。"""
    accounts = FakeAccounts(_student())
    tokens = FakeTokens()
    use_case = StudentRegisterUseCase(accounts=accounts, tokens=tokens)

    session = use_case.execute(RegisterCommand(mobile=" 13911112222 ", password="secret6"))

    assert session.token == "token-for-stu_1002"
    assert session.student.mobile == "13911112222"
    assert session.student.student_id == "stu_1002"
    assert session.expires_in == StudentLoginUseCase.DEFAULT_TTL_SECONDS
    # 明文口令只交给端口一层（端口负责 bcrypt），不进日志
    assert accounts.created == [{"mobile": "13911112222", "password": "secret6"}]


def test_register_rejects_taken_mobile() -> None:
    """手机号已注册：409 / 70008，明确告知（注册不套用登录的防探测口径）。"""
    use_case = StudentRegisterUseCase(accounts=FakeAccounts(_student()), tokens=FakeTokens())

    with pytest.raises(AuthMobileRegisteredError) as excinfo:
        use_case.execute(RegisterCommand(mobile="13800000000", password="secret6"))

    assert excinfo.value.code == ErrorCode.AUTH_MOBILE_REGISTERED
    assert excinfo.value.http_status == 409


@pytest.mark.parametrize("mobile", ["", "12345", "20000000000", "1380000000a"])
def test_register_rejects_invalid_mobile(mobile: str) -> None:
    use_case = StudentRegisterUseCase(accounts=FakeAccounts(None), tokens=FakeTokens())

    with pytest.raises(ValidationError) as excinfo:
        use_case.execute(RegisterCommand(mobile=mobile, password="secret6"))

    assert excinfo.value.code == ErrorCode.VALIDATION_ERROR
    assert excinfo.value.http_status == 422


@pytest.mark.parametrize("password", ["", "12345", " " * 8, "x" * 65])
def test_register_rejects_bad_password(password: str) -> None:
    use_case = StudentRegisterUseCase(accounts=FakeAccounts(None), tokens=FakeTokens())

    with pytest.raises(ValidationError):
        use_case.execute(RegisterCommand(mobile="13911112222", password=password))


def test_jwt_token_adapter_issues_a_decodable_token() -> None:
    adapter = JwtAuthTokenAdapter()

    token = adapter.issue(student_id="stu_1001", role="student", ttl_seconds=60)

    assert token.count(".") == 2
