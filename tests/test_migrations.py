"""Alembic 迁移集成测试（G-11）。

upgrade head 必须能在全新空库建出全部项目表 + alembic_version；
downgrade base 必须可逆。这是"上线切 MySQL"前的硬门槛（数据库层等价物）。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command
from shared.infrastructure.db.base import Base

INI = Path(__file__).resolve().parents[1] / "alembic.ini"

EXPECTED_TABLES = {
    "vip_plan",
    "vip_subscription",
    "course",
    "chapter",
    "video",
    "student",
    "student_lesson_note",
    "student_course_purchase",
    "admin_user",
    "student_video_progress",
    "practice_session",
    "practice_question",
    "practice_answer",
    "conversation_message",
    "lead",
}


def _make_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Config, Path]:
    cfg = Config(str(INI))
    cfg.set_main_option("script_location", str(INI.parent / "alembic"))
    db_file = tmp_path / "migration_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    return cfg, db_file


def _tables(db_file: Path) -> set[str]:
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_upgrade_head_creates_all_tables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg, db_file = _make_config(tmp_path, monkeypatch)
    command.upgrade(cfg, "head")
    assert set(Base.metadata.tables) == EXPECTED_TABLES
    assert _tables(db_file) == EXPECTED_TABLES | {"alembic_version"}


def test_upgrade_head_is_idempotent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg, db_file = _make_config(tmp_path, monkeypatch)
    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")  # 已在 head，再次 upgrade 不应报错
    assert _tables(db_file) == EXPECTED_TABLES | {"alembic_version"}


def test_downgrade_base_is_reversible(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg, db_file = _make_config(tmp_path, monkeypatch)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    assert _tables(db_file) == {"alembic_version"}
