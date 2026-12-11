"""平台门户的端口（依赖倒置的接口侧）。

application 层只依赖这里的 Protocol，具体实现放 infrastructure；
这样用例可以用 Fake 端口做单测，不碰数据库（决策 D-06）。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from contexts.platform.domain.models import (
    CategoryNode,
    CoursePage,
    DemoAccount,
    LearningSnapshot,
    LoginStat,
    MyCoursePage,
)


@runtime_checkable
class CourseCatalogPort(Protocol):
    """本地课程目录（只读 `course` / `chapter` / `video`）。"""

    def list_courses(
        self,
        *,
        level1: str | None = None,
        level2: str | None = None,
        keyword: str | None = None,
        page: int = 1,
        page_size: int = 9,
    ) -> CoursePage:
        """按分类 + 关键词分页查课程。

        分类与关键词条件**下推到 SQL**，不要整表捞出后在应用层过滤；
        无匹配时返回空列表，不抛异常。
        """
        ...

    def list_categories(self) -> tuple[CategoryNode, ...]:
        """分类导航：一级分类去重 + 各自的二级分类去重。"""
        ...


@runtime_checkable
class DemoAccountPort(Protocol):
    """演示账号源。"""

    def authenticate(self, username: str, password: str) -> DemoAccount | None:
        """账号口令正确时返回账号，否则返回 `None`（不抛异常）。"""
        ...

    def list_accounts(self) -> tuple[DemoAccount, ...]:
        """全部演示账号（登录页展示用）。"""
        ...

    def record_login(self, account_id: str) -> None:
        """记录一次成功登录（累计登录次数 / 最近登录日期）。"""
        ...

    def login_stat(self, account_id: str) -> LoginStat:
        """账号的登录统计；没有记录时返回空统计（次数 0、无最近登录时间）。"""
        ...


@runtime_checkable
class LearningRepositoryPort(Protocol):
    """本地学习数据（只读 `student_video_progress` / `video` / `course` /
    `practice_session` / `practice_answer`）。

    「我的课程」与「个人中心」的全部数字都从这里来——**没有订单表**，
    所以「已购课程」的口径是「该学员有学习记录的课程」。
    """

    def list_my_courses(
        self,
        *,
        student_id: str,
        keyword: str | None = None,
        page: int = 1,
        page_size: int = 8,
    ) -> MyCoursePage:
        """该学员有学习记录的课程（分页 + 关键词）。没有记录时返回空列表，不抛异常。"""
        ...

    def get_learning_snapshot(self, *, student_id: str) -> LearningSnapshot:
        """该学员的学习事实汇总（进度 / 时长 / 练习 / 活跃时间）。"""
        ...


@runtime_checkable
class TokenStorePort(Protocol):
    """登录 token 的签发与解析。

    演示实现是进程内字典：无签名、无持久化，重启即失效——**不是安全方案**。
    """

    def issue(self, account: DemoAccount, *, ttl_seconds: int) -> str:
        """签发 token。"""
        ...

    def resolve(self, token: str) -> DemoAccount | None:
        """解析 token；不存在或已过期返回 `None`。"""
        ...
