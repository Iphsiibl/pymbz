"""数据库会话：DB URL 可配置（规划 :71、:249）。

开发默认 SQLite，文件在 `./data/mbz.db`（目录不存在会自动创建），
上线用环境变量切 MySQL 8：

    DATABASE_URL=mysql+pymysql://user:pass@host:3306/mbz?charset=utf8mb4

切库步骤见 docs/契约/数据模型.md 与部署手册。
"""

from __future__ import annotations

import os
from collections.abc import Generator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from shared.infrastructure.db.base import Base

DEFAULT_DATABASE_URL = "sqlite:///./data/mbz.db"


def get_database_url() -> str:
    return os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)


def _ensure_sqlite_parent_dir(url: str) -> None:
    """文件型 SQLite 不会自动创建缺失的父目录，这里补上。

    `sqlite:///:memory:`（测试）与无目录的相对路径跳过。
    """
    prefix = "sqlite:///"
    if not url.startswith(prefix):
        return
    path = url[len(prefix):]
    if not path or path == ":memory:":
        return
    parent = os.path.dirname(os.path.normpath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)


def create_engine_from_env() -> Engine:
    url = get_database_url()
    _ensure_sqlite_parent_dir(url)
    kwargs: dict = {"future": True, "pool_pre_ping": True}
    if url.startswith("sqlite"):
        # SQLite 单文件库在多线程（uvicorn workers / TestClient）下需要关掉线程检查
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


engine: Engine = create_engine_from_env()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def init_db() -> None:
    """按 ORM 模型建表。

    开发期用这个；上线走 Alembic 迁移（alembic upgrade head），不要混用。
    """
    from shared.infrastructure import db as _db  # noqa: F401  确保 models 被导入

    Base.metadata.create_all(bind=engine)


def get_session() -> Generator[Session, None, None]:
    """FastAPI 依赖注入用：每个请求一个 Session。"""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
