"""shared.infrastructure.db：数据库基类、会话与表模型。"""

from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models import (
    Chapter,
    ConversationMessage,
    Course,
    Lead,
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    Student,
    StudentVideoProgress,
    Video,
)
from shared.infrastructure.db.session import (
    SessionLocal,
    create_engine_from_env,
    engine,
    get_database_url,
    get_session,
    init_db,
)

__all__ = [
    "Base",
    "Chapter",
    "ConversationMessage",
    "Course",
    "Lead",
    "PracticeAnswer",
    "PracticeQuestion",
    "PracticeSession",
    "SessionLocal",
    "Student",
    "StudentVideoProgress",
    "Video",
    "create_engine_from_env",
    "engine",
    "get_database_url",
    "get_session",
    "init_db",
]
