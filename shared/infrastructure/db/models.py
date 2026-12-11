"""全部表模型（决策 D-10）。

约定：
1. 表模型集中在本文件，由组长维护，组员**只读不改**；要加字段先在群里说。
2. 本文件只含字段、类型、索引、注释，**不含任何业务方法**（需求书 §6.5.3 :255-257）。
3. 领域层请用自己的 dataclass / 值对象做业务判断，不要把 ORM 对象当业务对象用。
4. 所有 datetime 存 **naive UTC**；按中国自然日的判断先 to_cn()（见 shared/common/util/date_util.py）。
5. 字段来源标注：[§14] 需求书 §14 数据需求；[补充] 组长补充，理由写在注释里。

字段说明与读写归属见 docs/契约/数据模型.md。
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from shared.common.enums import (
    LeadFollowStatus,
    MessageRole,
    MessageSource,
    PracticeStatus,
    QuestionStatus,
    QuestionType,
    SessionType,
)
from shared.common.util.date_util import utc_now_naive
from shared.infrastructure.db.base import Base


def _enum(enum_cls: type) -> SAEnum:
    """统一枚举列：存字符串值 + CHECK 约束，SQLite 与 MySQL 行为一致。"""
    return SAEnum(
        enum_cls,
        native_enum=False,
        values_callable=lambda e: [m.value for m in e],
        length=32,
    )


# ---------------------------------------------------------------- 课程 / 章节 / 视频


class Course(Base):
    """课程。[补充] 来自 FR-026 :544 的 course 同步缓存表；一级/二级分类来自 FR-001 :347。"""

    __tablename__ = "course"

    course_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    subject_level1: Mapped[str | None] = mapped_column(String(100))  # 一级分类
    subject_level2: Mapped[str | None] = mapped_column(String(100))  # 二级分类
    description: Mapped[str | None] = mapped_column(Text)
    # [补充] 首页课程卡片要封面：存静态资源相对路径（如 /covers/ai-ml.jpg），前端直接用。
    cover_url: Mapped[str | None] = mapped_column(String(500))
    # [补充] 上游课程快照字段（决策 D-14 档位 A：一次性导入，运行时只读本地库）。
    # 课时数与时长**如实入库**，没有就留空——不要为了凑数从章节/视频编造。
    lesson_num: Mapped[int | None] = mapped_column(Integer)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    # [补充] 是否在主页课程列表展示：联调用课程（course_001）置 False，只留在库里给
    # 学情 / 练习演示用，不出现在主页。
    listed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utc_now_naive, onupdate=utc_now_naive, nullable=False
    )


class Chapter(Base):
    """章节。[§14 :886-894]"""

    __tablename__ = "chapter"

    chapter_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    course_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("course.course_id"), index=True, nullable=False
    )
    document_id: Mapped[str | None] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content_md: Mapped[str | None] = mapped_column(Text)  # 整章 Markdown
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class Video(Base):
    """视频 + 讲解内容。[§14 :896-908]"""

    __tablename__ = "video"

    video_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    chapter_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("chapter.chapter_id"), index=True, nullable=False
    )
    # [补充] 需求书 Video 只有 chapterId；章节考试要按 courseId 拉全部视频（FR-036 :621-626），
    # 冗余一份 course_id 避免每次 join。
    course_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("course.course_id"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    mp4_url: Mapped[str | None] = mapped_column(String(500))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    content_md: Mapped[str | None] = mapped_column(Text)  # 教研人工复制的讲解片段
    summary: Mapped[str | None] = mapped_column(Text)  # 知识点摘要，章节考试出题上下文


class StudentVideoProgress(Base):
    """学习进度。[§14 :910-918] completed_at 非空表示已学完。"""

    __tablename__ = "student_video_progress"
    __table_args__ = (
        UniqueConstraint("student_id", "video_id", name="uq_progress_student_video"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    video_id: Mapped[str] = mapped_column(String(64), ForeignKey("video.video_id"), nullable=False)
    chapter_id: Mapped[str] = mapped_column(String(64), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)


# ---------------------------------------------------------------- 练习 / 考试


class PracticeSession(Base):
    """练习 / 考试会话。[§14 :950-964] 练习与章节考试共用本表，用 session_type 区分（FR-038 :644）。"""

    __tablename__ = "practice_session"
    __table_args__ = (
        # 每日限额（FR-040 :656）与历史列表（FR-021/039）都按这个组合查
        Index("ix_session_student_type_started", "student_id", "session_type", "started_at"),
    )

    practice_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    student_id: Mapped[str] = mapped_column(String(64), nullable=False)
    course_id: Mapped[str | None] = mapped_column(String(64))
    course_title: Mapped[str | None] = mapped_column(String(200))
    # [补充] FR-037 :631 的入参带 chapterId，章节考试需要落库以便回顾
    chapter_id: Mapped[str | None] = mapped_column(String(64))
    video_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    session_type: Mapped[SessionType] = mapped_column(_enum(SessionType), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive, nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)
    total_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    # [补充] §14 未列 full_score，但 FR-020 :452 要求返回满分
    full_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    status: Mapped[PracticeStatus] = mapped_column(
        _enum(PracticeStatus), default=PracticeStatus.IN_PROGRESS, nullable=False
    )


class PracticeQuestion(Base):
    """题目 + 参考答案。[§14 :920-932]"""

    __tablename__ = "practice_question"
    __table_args__ = (Index("ix_question_practice", "practice_id"),)

    question_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    practice_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("practice_session.practice_id"), nullable=False
    )
    video_id: Mapped[str | None] = mapped_column(String(64))  # 题目来源视频，支撑溯源
    question_type: Mapped[QuestionType] = mapped_column(_enum(QuestionType), nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)  # 题干/选项/代码片段
    reference_answer: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text)
    status: Mapped[QuestionStatus] = mapped_column(
        _enum(QuestionStatus), default=QuestionStatus.ACTIVE, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive, nullable=False)


class PracticeAnswer(Base):
    """作答记录。[§14 :934-948] 学情分析（FR-022~024）只读本表。"""

    __tablename__ = "practice_answer"
    __table_args__ = (
        Index("ix_answer_practice", "practice_id"),
        Index("ix_answer_student", "student_id"),
    )

    answer_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    practice_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("practice_session.practice_id"), nullable=False
    )
    question_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("practice_question.question_id"), nullable=False
    )
    student_id: Mapped[str] = mapped_column(String(64), nullable=False)
    answer_content: Mapped[Any] = mapped_column(JSON, nullable=False)  # 自然作答格式
    is_correct: Mapped[bool | None] = mapped_column(Boolean)
    score: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    feedback: Mapped[str | None] = mapped_column(Text)
    answered_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive, nullable=False)


# ---------------------------------------------------------------- 会话 / 线索


class ConversationMessage(Base):
    """客服与助教会话记录。[§14 :966-977] 统一存储，按 source 区分来源（FR-006 :383）。"""

    __tablename__ = "conversation_message"
    __table_args__ = (
        Index("ix_conv_conversation", "conversation_id"),
        Index("ix_conv_source_time", "source", "create_time"),
    )

    message_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(String(64), nullable=False)  # 前端生成
    user_id: Mapped[str | None] = mapped_column(String(64))  # teaching 存 studentId，游客可空
    role: Mapped[MessageRole] = mapped_column(_enum(MessageRole), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[MessageSource] = mapped_column(_enum(MessageSource), nullable=False)
    # [补充] §14 未列，但 FR-009 :402 要求 assistant 记录携带溯源 sources
    sources: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    create_time: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive, nullable=False)


class Lead(Base):
    """销售线索。[补充] 来自 FR-005 :371-376 与 FR-028 :553-558；§14 未列。"""

    __tablename__ = "lead"

    lead_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    phone: Mapped[str | None] = mapped_column(String(32))  # 展示必须脱敏（§12.3 :807-814）
    wechat: Mapped[str | None] = mapped_column(String(64))
    intent_direction: Mapped[str | None] = mapped_column(String(100))
    remark: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(32), default="sales_chat", nullable=False)
    follow_status: Mapped[LeadFollowStatus] = mapped_column(
        _enum(LeadFollowStatus), default=LeadFollowStatus.NEW, nullable=False
    )
    is_vip_reported: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utc_now_naive, onupdate=utc_now_naive, nullable=False
    )


__all__ = [
    "Chapter",
    "ConversationMessage",
    "Course",
    "Lead",
    "PracticeAnswer",
    "PracticeQuestion",
    "PracticeSession",
    "StudentVideoProgress",
    "Video",
]
