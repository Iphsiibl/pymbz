"""shared.infrastructure：LLM、记忆、数据库、工具注册、响应封装。"""

from __future__ import annotations

import logging

import pytest
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from shared.common.exception import ErrorCode
from shared.infrastructure.db import session as db_session
from shared.infrastructure.db.base import Base
from shared.infrastructure.llm import FakeLLMAdapter, LLMPort, get_llm
from shared.infrastructure.memory import InMemoryMemory, MemoryPort
from shared.infrastructure.observability import configure_logging, get_logger
from shared.infrastructure.tool_registry import ToolRegistry
from shared.infrastructure.web.response import fail, ok


# ------------------------------------------------------------------ LLM


def test_fake_llm_returns_default_json() -> None:
    llm = FakeLLMAdapter(default_json={"ok": True})
    assert llm.complete_json("随便什么提示") == {"ok": True}
    assert llm.call_count == 1


def test_fake_llm_walks_responses_in_order() -> None:
    llm = FakeLLMAdapter(responses=['{"n": 1}', '{"n": 2}'])
    assert llm.complete_json("p") == {"n": 1}
    assert llm.complete_json("p") == {"n": 2}
    assert llm.complete_json("p") == {"n": 2}  # 用完后重复最后一条


def test_fake_llm_retries_once_on_invalid_json() -> None:
    """需求书 :784 —— LLM 输出非 JSON 时重试一次。"""
    llm = FakeLLMAdapter(responses=["不是 JSON", '{"n": 2}'])
    assert llm.complete_json("p") == {"n": 2}
    assert llm.call_count == 2


def test_fake_llm_raises_when_retry_also_fails() -> None:
    from shared.common.util.json_util import JsonParseError

    llm = FakeLLMAdapter(responses=["不是 JSON", "还是不是"])
    with pytest.raises(JsonParseError):
        llm.complete_json("p")


def test_fake_llm_complete_returns_raw_text() -> None:
    llm = FakeLLMAdapter(responses=["纯文本回答"])
    assert llm.complete("p") == "纯文本回答"


def test_fake_llm_satisfies_port() -> None:
    assert isinstance(FakeLLMAdapter(), LLMPort)


def test_get_llm_defaults_to_fake(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert isinstance(get_llm(), FakeLLMAdapter)


def test_get_llm_rejects_unimplemented_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "nope")
    with pytest.raises(NotImplementedError):
        get_llm()


# ------------------------------------------------------------------ 记忆


def test_in_memory_memory_roundtrip() -> None:
    memory = InMemoryMemory()
    assert memory.history("c1") == []
    memory.append("c1", "user", "问题")
    memory.append("c1", "assistant", "回答")
    history = memory.history("c1")
    assert [(m.role, m.content) for m in history] == [("user", "问题"), ("assistant", "回答")]
    memory.clear("c1")
    assert memory.history("c1") == []


def test_in_memory_memory_satisfies_port() -> None:
    assert isinstance(InMemoryMemory(), MemoryPort)


# ------------------------------------------------------------------ 工具注册


def test_tool_registry() -> None:
    registry = ToolRegistry()
    registry.register("echo", lambda x: x)
    assert registry.names() == ["echo"]
    assert registry.get("echo")("hi") == "hi"
    with pytest.raises(ValueError):
        registry.register("echo", lambda x: x)
    with pytest.raises(KeyError):
        registry.get("missing")


# ------------------------------------------------------------------ 响应 / 日志


def test_ok_and_fail_shape() -> None:
    assert ok({"a": 1}) == {"code": 0, "message": "ok", "data": {"a": 1}}
    assert ok()["data"] is None
    assert fail(ErrorCode.NOT_FOUND, "没有") == {
        "code": int(ErrorCode.NOT_FOUND),
        "message": "没有",
        "data": None,
    }


def test_configure_logging_is_idempotent() -> None:
    configure_logging("DEBUG")
    configure_logging()
    assert isinstance(get_logger("x"), logging.Logger)


# ------------------------------------------------------------------ 数据库


def test_metadata_has_expected_tables() -> None:
    """表模型集中在 models.py，包含独立的 VIP 套餐和订阅记录。"""
    assert set(Base.metadata.tables) == {
        "vip_plan",
        "vip_subscription",
        "course",
        "chapter",
        "video",
        "student",
        "student_course_purchase",
        "admin_user",
        "student_lesson_note",
        "student_video_progress",
        "practice_session",
        "practice_question",
        "practice_answer",
        "conversation_message",
        "lead",
    }


def test_database_url_is_configurable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./custom.db")
    assert db_session.get_database_url() == "sqlite:///./custom.db"


def test_default_database_url_points_to_data_dir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    # 本地 .env 的占位 MYSQL_PASSWORD 会经 api.main 的 load_dotenv 泄入进程环境，
    # 触发 url.py 的 MySQL 拼装优先级；测"默认回退 SQLite"必须把它一并隔离。
    monkeypatch.delenv("MYSQL_PASSWORD", raising=False)
    assert db_session.get_database_url() == "sqlite:///./data/mbz.db"


def test_create_engine_creates_missing_sqlite_dir(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """文件型 SQLite 的父目录不存在时自动创建。"""
    db_file = tmp_path / "nested" / "test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    engine = db_session.create_engine_from_env()
    try:
        assert (tmp_path / "nested").is_dir()
    finally:
        engine.dispose()


def test_create_engine_skips_memory_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """:memory: 不触发目录创建，也不带 check_same_thread 以外的额外行为。"""
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    engine = db_session.create_engine_from_env()
    try:
        assert engine.url.database is None or engine.url.database == ":memory:"
    finally:
        engine.dispose()


def test_init_db_creates_tables() -> None:
    db_session.init_db()
    tables = inspect(db_session.engine).get_table_names()
    assert "practice_session" in tables


def test_get_session_yields_and_closes() -> None:
    generator = db_session.get_session()
    db = next(generator)
    assert isinstance(db, Session)
    generator.close()
