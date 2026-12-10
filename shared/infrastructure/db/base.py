"""SQLAlchemy 声明式基类。"""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """所有表模型的基类。表模型集中在 shared/infrastructure/db/models.py（决策 D-10）。"""
