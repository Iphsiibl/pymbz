"""全部表模型（决策 D-10）。

约定：
1. 表模型集中在本文件，由组长维护，组员**只读不改**；要加字段先在群里说。
2. 本文件只含字段、类型、索引、注释，**不含任何业务方法**（需求书 §6.5.3 :255-257）。
3. 领域层请用自己的 dataclass / 值对象做业务判断，不要把 ORM 对象当业务对象用。
4. 所有 datetime 存 **naive 北京时间**；自然日判断用 today_cn()（见 date_util.py）。
   学员账号相关表（决策 D-19 / D-20：`student` 与 `student_course_purchase`）同样按
   北京时间落库，写用 `date_util.cn_now_naive()`、输出用 `date_util.iso_cn_naive()`。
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
    Connection,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy import (
    Enum as SAEnum,
)
from sqlalchemy.orm import Mapped, mapped_column

from shared.common.enums import (
    LeadFollowStatus,
    MessageRole,
    MessageSource,
    PracticeStatus,
    PurchaseStatus,
    QuestionStatus,
    QuestionType,
    SessionType,
)
from shared.common.util.date_util import cn_now_naive, now_cn_naive
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.vip_defaults import VIP_PLANS_V1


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
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_cn_naive, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_cn_naive, onupdate=now_cn_naive, nullable=False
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
    # [补充] 观看进度三件套（2026-12-14 组长批准，假视频占位联调）：
    # 播放器当前位置 / 累计观看秒数（去重累加）/ 最近一次上报时间。
    # 可空：历史数据没有观看行为，不编造 0。
    last_position_seconds: Mapped[int | None] = mapped_column(Integer)
    total_watch_seconds: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, server_default="0"
    )
    last_watched_at: Mapped[datetime | None] = mapped_column(DateTime)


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
    started_at: Mapped[datetime] = mapped_column(DateTime, default=now_cn_naive, nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)
    total_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    # [补充] §14 未列 full_score，但 FR-020 :452 要求返回满分
    full_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    status: Mapped[PracticeStatus] = mapped_column(
        _enum(PracticeStatus), default=PracticeStatus.IN_PROGRESS, nullable=False
    )
    # [补充] 2026-12-18（决策 D-25）：复用旧卷再次练习 / 考试时记录来源 practice_id；
    # 新出题为 NULL。用于区分次数口径与复用会话判分路径。
    reused_from: Mapped[str | None] = mapped_column(String(64))
    # [补充] 被再次练习 / 考试替换的旧会话归档时间；历史列表过滤已归档记录，
    # 旧会话与原作答保留供学情分析统计。
    archived_at: Mapped[datetime | None] = mapped_column(DateTime)
    # [补充] 自主练习草稿（[{questionId, answer}]）；章节考试不写本列。
    draft_answers: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    # [补充] 最近一次暂存时间（naive 北京时间）。
    draft_saved_at: Mapped[datetime | None] = mapped_column(DateTime)
    # [补充] 2026-12-19（决策 D-26）：后台出题状态 generating/ready/failed；
    # 旧数据与复用旧卷会话为 NULL（按 ready 处理）。
    generation_state: Mapped[str | None] = mapped_column(String(16))
    generation_error: Mapped[str | None] = mapped_column(Text)
    # [补充] 出题警告（如视频暂无讲解内容被跳过），生成完成后随详情返回。
    generation_warnings: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)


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
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_cn_naive, nullable=False)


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
    answered_at: Mapped[datetime] = mapped_column(DateTime, default=now_cn_naive, nullable=False)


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
    create_time: Mapped[datetime] = mapped_column(DateTime, default=now_cn_naive, nullable=False)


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
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_cn_naive, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_cn_naive, onupdate=now_cn_naive, nullable=False
    )


# ---------------------------------------------------------------- 学员账号


class Student(Base):
    """学员账号。[补充] 决策 D-19：需求方要求学员端正式登录后新增（推翻 P-11「不建 student 表」）。

    账号由**本系统自管**（不代理上游登录），手机号 + 密码登录：
    - `mobile` 是唯一登录标识（唯一索引），对外展示必须脱敏（`string_util.mask_phone`）；
    - `password_hash` 存 **bcrypt 哈希**，库里永远不存明文口令；
    - `student_id` 与 `student_video_progress.student_id` / `practice_session.student_id` /
      `practice_answer.student_id` / `conversation_message.user_id` 是同一个字符串口径
      （种子数据为 `stu_1001`），现有学习与练习数据**零迁移**；
    - 时间字段按需求方要求用**中国本地时间（naive，UTC+8）**，与其余表的 naive UTC 不同。
    """

    __tablename__ = "student"

    student_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    # 登录标识：唯一。索引名与唯一性在迁移里手工保持一致（ix_student_mobile）。
    mobile: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    # bcrypt 哈希（$2b$ 开头），不存明文
    password_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="student", nullable=False)
    # 账号状态：active / disabled（停用后不能登录）
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    # 以下是个人档案字段，本地没有数据源时留空（前端显示「未绑定 / 未填写」），不编造
    display_name: Mapped[str | None] = mapped_column(String(64))
    avatar: Mapped[str | None] = mapped_column(String(500))
    sign: Mapped[str | None] = mapped_column(String(255))
    vip_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    class_id: Mapped[str | None] = mapped_column(String(64))
    school: Mapped[str | None] = mapped_column(String(128))
    sid: Mapped[str | None] = mapped_column(String(64))
    age: Mapped[int | None] = mapped_column(Integer)
    login_times: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # 时间字段：中国本地时间（naive，UTC+8）——决策 D-19 的口径例外
    created_at: Mapped[datetime] = mapped_column(DateTime, default=cn_now_naive, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=cn_now_naive, onupdate=cn_now_naive, nullable=False
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)


class StudentCoursePurchase(Base):
    """购课记录（决策 D-20：联调阶段**自助购课**，无支付 / 订单金额 / 订单号）。

    - 按 `student_id` 记录该学员购了哪门课；练习页 / 章节考试页 / 「我的课程」
      以**本表 `status = active`** 为「已购」口径（需求书 FR-010 / FR-036「学生选择已购课程」）；
    - **退课是软删除**：行保留，`status` 翻成 `cancelled` 并记 `cancelled_at`，
      不动 `student_video_progress` 与练习 / 考试记录；
    - `uq_purchase_student_course` 保证同一学生同一课程**只有一行**——再次购课把原行
      翻回 `active`（更新 `purchased_at`、清空 `cancelled_at`），**不会出现两条有效记录**；
    - `student_id` / `course_id` 不加外键（与 `practice_session` 同一口径，避免种子清库时
      的删除顺序问题），字符串口径与 `student.student_id` / `course.course_id` 一致；
    - 时间字段与 `student` 表一致，用**中国本地时间（naive，UTC+8）**（决策 D-20 例外）。
    """

    __tablename__ = "student_course_purchase"
    __table_args__ = (
        UniqueConstraint("student_id", "course_id", name="uq_purchase_student_course"),
        Index("ix_purchase_student_status", "student_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(String(64), nullable=False)
    course_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # active = 已购（有效）；cancelled = 已退课（软删除标记）
    status: Mapped[PurchaseStatus] = mapped_column(
        _enum(PurchaseStatus), default=PurchaseStatus.ACTIVE, nullable=False
    )
    # 最近一次购课时间（退课后再次购课会刷新）
    purchased_at: Mapped[datetime] = mapped_column(DateTime, default=cn_now_naive, nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime)
    # 时间字段：中国本地时间（naive，UTC+8）——决策 D-20 的口径例外（与 student 表一致）
    created_at: Mapped[datetime] = mapped_column(DateTime, default=cn_now_naive, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=cn_now_naive, onupdate=cn_now_naive, nullable=False
    )


class StudentLessonNote(Base):
    """课时学习笔记（2026-12-15 组长批准，功能：学习页富文本笔记 + 个人中心「我的笔记」）。

    - **每一小节一条**：`uq_note_student_video` 保证 (student_id, video_id) 唯一，
      保存即 upsert（清空内容等价于删除笔记语义，仓储里把空串落成 NULL）；
    - `content_md` 存 **Markdown 源文本**：前端富文本编辑器（Tiptap）双向转换，
      存储即导出格式（个人中心「导出 Markdown」直接下载本字段），不存 HTML；
    - **登录即可读写**（决策 D-24）：笔记只认登录令牌里的 student_id，
      **不查购课 / VIP**——VIP 到期或退课后课程不能看，但历史笔记仍可在
      个人中心查看与导出；
    - `chapter_id` 冗余一份便于按章节聚合，口径同 `student_video_progress`；
    - `student_id` 不加外键（与 `practice_session` / `student_course_purchase` 同口径，
      避免种子清库时的删除顺序问题）；时间字段用**中国本地时间（naive，UTC+8）**
      ——与 student / purchase 表一致。
    """

    __tablename__ = "student_lesson_note"
    __table_args__ = (
        UniqueConstraint("student_id", "video_id", name="uq_note_student_video"),
        Index("ix_note_student_updated", "student_id", "updated_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    video_id: Mapped[str] = mapped_column(String(64), ForeignKey("video.video_id"), nullable=False)
    chapter_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # Markdown 源文本；空内容落 NULL（无笔记）
    content_md: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=cn_now_naive, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=cn_now_naive, onupdate=cn_now_naive, nullable=False
    )


class VipPlan(Base):
    __tablename__ = "vip_plan"

    code: Mapped[str] = mapped_column(String(24), primary_key=True)
    name: Mapped[str] = mapped_column(String(40))
    months: Mapped[int] = mapped_column(Integer)
    price_fen: Mapped[int] = mapped_column(Integer)
    recurring: Mapped[bool] = mapped_column(Boolean)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    position: Mapped[int] = mapped_column(Integer)


@event.listens_for(VipPlan.__table__, "after_create")
def _seed_vip_plans(target: Table, connection: Connection, **kwargs: Any) -> None:
    connection.execute(target.insert(), VIP_PLANS_V1)


class VipSubscription(Base):
    """测试权益记录。保存开通时的方案快照，不代表支付流水。"""

    __tablename__ = "vip_subscription"
    __table_args__ = (UniqueConstraint("student_id", "current_slot", name="uq_vip_current"),)

    subscription_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("student.student_id"))
    plan_code: Mapped[str] = mapped_column(ForeignKey("vip_plan.code"))
    plan_name: Mapped[str] = mapped_column(String(40))
    price_fen: Mapped[int] = mapped_column(Integer)
    months: Mapped[int] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(DateTime)
    # 连续方案未取消前无最终到期时间，按开通日推算当前周期。
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime)
    # 每人仅一条当前记录占用 1，历史记录置 NULL。
    current_slot: Mapped[int | None] = mapped_column(Integer)


class AdminUser(Base):
    """独立管理端账号（FR-025），不与学员身份互换。"""

    __tablename__ = "admin_user"
    admin_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_cn_naive, nullable=False)


__all__ = [
    "AdminUser",
    "Chapter",
    "ConversationMessage",
    "Course",
    "Lead",
    "PracticeAnswer",
    "PracticeQuestion",
    "PracticeSession",
    "Student",
    "StudentCoursePurchase",
    "StudentLessonNote",
    "StudentVideoProgress",
    "Video",
    "VipPlan",
    "VipSubscription",
]
