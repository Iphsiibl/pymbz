"""演示账号与 token 存储（进程内，**不是**安全方案）。

- 演示账号只保留**学员**一个（2026-12-11 用户决定：不做老师端和管理端的演示账号）；
- 口令明文写在代码里，并**故意**通过 `/auth/demo-accounts` 公开给登录页做一键填充；
- token 是随机串 + 进程内映射 + 过期时间，没有签名也没有持久化，进程重启即失效。

需求方明确要求：只为页面完整和演示观感，**不当安全方案**，
不新建学员表，也不引入密码哈希 / JWT 之类的新依赖。
"""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable
from datetime import datetime

from contexts.platform.domain.models import DemoAccount, LoginStat
from shared.common.util.date_util import utc_now_naive

DEMO_ACCOUNTS: tuple[DemoAccount, ...] = (
    DemoAccount(
        account_id="acc_stu_1001",
        username="stu_1001",
        display_name="学员 · 张同学",
        role="student",
        password="stu123",
        # 本地没有学员表，这里把演示账号映射到本地学习数据用的学员 id
        student_id="stu_1001",
    ),
)


class InMemoryDemoAccountRepository:
    """`DemoAccountPort` 的实现：固定的学员演示账号 + 进程内登录统计。"""

    def __init__(self) -> None:
        self._login_times: dict[str, int] = {}
        self._last_login_at: dict[str, datetime] = {}

    def authenticate(self, username: str, password: str) -> DemoAccount | None:
        target = username.strip()
        for account in DEMO_ACCOUNTS:
            if account.username != target:
                continue
            # 口令比较用 compare_digest，避免逐字符比较的时序差异
            if secrets.compare_digest(account.password, password):
                return account
            return None
        return None

    def list_accounts(self) -> tuple[DemoAccount, ...]:
        return DEMO_ACCOUNTS

    def record_login(self, account_id: str) -> None:
        self._login_times[account_id] = self._login_times.get(account_id, 0) + 1
        self._last_login_at[account_id] = utc_now_naive()

    def login_stat(self, account_id: str) -> LoginStat:
        return LoginStat(
            times=self._login_times.get(account_id, 0),
            last_login_at=self._last_login_at.get(account_id),
        )


class InMemoryTokenStore:
    """`TokenStorePort` 的实现：进程内 token 表。"""

    def __init__(self, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._tokens: dict[str, tuple[DemoAccount, float]] = {}

    def issue(self, account: DemoAccount, *, ttl_seconds: int) -> str:
        token = secrets.token_urlsafe(32)
        self._tokens[token] = (account, self._clock() + ttl_seconds)
        return token

    def resolve(self, token: str) -> DemoAccount | None:
        entry = self._tokens.get(token)
        if entry is None:
            return None
        account, expires_at = entry
        if self._clock() >= expires_at:
            self._tokens.pop(token, None)
            return None
        return account


__all__ = [
    "DEMO_ACCOUNTS",
    "InMemoryDemoAccountRepository",
    "InMemoryTokenStore",
]
