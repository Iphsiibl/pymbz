"""数据库 URL 的解析与拼装（部署时密码可含特殊字符）。

优先级（与 `alembic/env.py`、`shared/infrastructure/db/session.py` 共用同一份实现）：

1. 环境变量 `DATABASE_URL`——显式指定时直接使用（开发/CI 覆盖用）。
2. 环境变量 `MYSQL_USER` / `MYSQL_PASSWORD` / `MYSQL_HOST` / `MYSQL_PORT` / `MYSQL_DATABASE`
   ——Docker 部署用 compose 注入的这组变量现场拼装。
3. 都没有 → 返回 None，由调用方回退到本地默认值（SQLite）。

为什么要第 2 条：docker-compose 里直接插值 `mysql+pymysql://mbz:${MYSQL_PASSWORD}@mysql:3306/mbz`
时，密码若含 `@` `:` `/` `#` `%` 等字符，URL 会被解析错位
（例：密码 `pyjiaoliu@123` 会被解析成 host=`123@mysql`），连不上库。
这里统一用 `urllib.parse.quote` 做百分号编码。

放在本模块而不是各处分头拼，是为了保证 alembic 迁移、应用连接、
`docker compose exec backend python -m scripts.seed` 三条路径得到同一个库。
"""

from __future__ import annotations

import os
from urllib.parse import quote

DEFAULT_DATABASE_URL = "sqlite:///./data/mbz.db"


def build_mysql_url(
    user: str,
    password: str,
    host: str,
    port: str,
    database: str,
) -> str:
    """拼装 MySQL 连接 URL，密码等字段做百分号编码。"""
    return "mysql+pymysql://%s:%s@%s:%s/%s?charset=utf8mb4" % (
        quote(user, safe=""),
        quote(password, safe=""),
        host,
        port,
        quote(database, safe=""),
    )


def database_url_from_env() -> str | None:
    """按上述优先级算出数据库 URL；无法判断时返回 None。"""
    explicit = os.getenv("DATABASE_URL")
    if explicit:
        return explicit

    password = os.getenv("MYSQL_PASSWORD")
    if not password:
        return None

    return build_mysql_url(
        user=os.getenv("MYSQL_USER", "mbz"),
        password=password,
        host=os.getenv("MYSQL_HOST", "mysql"),
        port=os.getenv("MYSQL_PORT", "3306"),
        database=os.getenv("MYSQL_DATABASE", "mbz"),
    )
