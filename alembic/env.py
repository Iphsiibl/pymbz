"""Alembic 迁移环境。

URL 优先级：环境变量 DATABASE_URL > alembic.ini 的 sqlalchemy.url
（默认 sqlite:///./data/mbz.db，与 shared/infrastructure/db/session.py 的默认一致）。

target_metadata 来自 shared.infrastructure.db.Base——导入即注册全部 9 张表模型
（决策 D-10：表模型集中在 shared/infrastructure/db/models.py，迁移由 autogenerate 生成）。
"""

from __future__ import annotations

import os
import sys
from logging.config import fileConfig
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # .env 中的 DATABASE_URL 需在 shared 导入前生效

from alembic import context  # noqa: E402
from sqlalchemy import engine_from_config, pool  # noqa: E402

# 双保险：alembic.ini 已设 prepend_sys_path = .，这里再按 ini 位置补一次
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.infrastructure.db import Base  # noqa: E402
from shared.infrastructure.db.url import database_url_from_env  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

_database_url = database_url_from_env()
if _database_url:
    # alembic 的 config 用 ConfigParser(BasicInterpolation)，URL 里的 % 会被当成占位符
    # （密码经 URL 编码后含 %40 等），写入时需转义为 %%，读出来时才会还原成单个 %
    config.set_main_option("sqlalchemy.url", _database_url.replace("%", "%%"))

target_metadata = Base.metadata


def _ensure_sqlite_parent_dir(url: str) -> None:
    """文件型 SQLite 不会自动建父目录，与 session.py 同口径补上。"""
    prefix = "sqlite:///"
    if not url.startswith(prefix):
        return
    path = url[len(prefix):]
    if not path or path == ":memory:":
        return
    parent = os.path.dirname(os.path.normpath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)


def run_migrations_offline() -> None:
    """离线模式：只生成 SQL，不连库。"""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    url = config.get_main_option("sqlalchemy.url") or ""
    _ensure_sqlite_parent_dir(url)
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        # render_as_batch：SQLite 不支持大部分 ALTER，batch 模式让后续改表迁移可执行；
        # 对 MySQL 无副作用。
        context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
