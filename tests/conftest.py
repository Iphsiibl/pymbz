"""pytest 公共夹具。"""

from __future__ import annotations

import os

# 必须在导入 shared.infrastructure.db.session 之前设置（engine 在导入时创建）
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("LLM_PROVIDER", "fake")

import pytest  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from api.handlers import register_exception_handlers  # noqa: E402
from api.main import app  # noqa: E402
from shared.infrastructure.db.base import Base  # noqa: E402


@pytest.fixture
def client() -> TestClient:
    """真实应用（api.main:app）的测试客户端。"""
    return TestClient(app)


@pytest.fixture
def error_app() -> FastAPI:
    """只装了异常处理器的小应用，用于验证统一错误响应。"""
    application = FastAPI()
    register_exception_handlers(application)
    return application


@pytest.fixture
def session() -> Session:
    """独立的内存库 Session，每个测试一份干净 schema。"""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    with Session(engine) as db_session:
        yield db_session
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
