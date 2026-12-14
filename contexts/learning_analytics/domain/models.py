"""学情分析领域值对象（纯 Python，不依赖 ORM 或 shared.infrastructure）。

需求依据：FR-022~FR-024（学习画像、掌握度趋势、薄弱点归因）及对话式诊断追问。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime

from shared.common.enums import QuestionType, SessionType


@dataclass(frozen=True, slots=True)
class VideoCatalogItem:
    """已购课程下的视频目录只读快照（用于识别未看视频与个性化诊断建议）。"""

    video_id: str
    chapter_id: str
    course_id: str
    title: str
    sort_order: int = 0


@dataclass(frozen=True, slots=True)
class VideoProgressRecord:
    """单条视频学习进度快照。"""

    course_id: str
    video_id: str
    chapter_id: str
    completed_at: datetime | None


@dataclass(frozen=True, slots=True)
class AnswerRecord:
    """单条作答记录快照（用于统计正确率、主观题均分、章节归属与错题证据提取）。"""

    answer_id: str
    question_id: str
    question_type: QuestionType
    is_correct: bool | None
    score: float | None
    answered_at: datetime
    video_chapter_id: str | None = None
    session_chapter_id: str | None = None
    question_stem: str = ""
    feedback: str | None = None
    session_type: SessionType | None = None
    max_score: float | None = None


@dataclass(frozen=True, slots=True)
class StudentLearningData:
    """仓储为单个学生聚合出的只读原始学情数据集。"""

    student_id: str
    progress_records: tuple[VideoProgressRecord, ...] = ()
    purchased_course_total_videos: int = 0
    answer_records: tuple[AnswerRecord, ...] = ()
    chapter_titles: Mapping[str, str] = field(default_factory=dict)
    course_videos: tuple[VideoCatalogItem, ...] = ()


@dataclass(frozen=True, slots=True)
class StudentProfile:
    """学生学习画像（FR-022）。无数据时相关统计字段为 None，不得填 0。"""

    purchased_course_count: int
    completed_video_count: int
    total_video_count: int
    overall_accuracy: float | None
    subjective_avg_score: float | None
    last_active_at: datetime | None
    practice_accuracy: float | None = None
    exam_accuracy: float | None = None


@dataclass(frozen=True, slots=True)
class TrendPoint:
    """掌握度趋势点：按章节 × 日期聚合（FR-023）。"""

    chapter_id: str
    chapter_title: str
    date: str
    accuracy: float


@dataclass(frozen=True, slots=True)
class WeakPointCandidate:
    """薄弱点候选章节（尚未填充 LLM 归因建议）。"""

    chapter_id: str
    chapter_title: str
    accuracy: float
    correct_count: int
    total_count: int


@dataclass(frozen=True, slots=True)
class WrongAnswerEvidence:
    """单条裁剪后的错题证据（控制真实 LLM Token 预算）。"""

    question_id: str
    question_type: QuestionType
    stem: str
    feedback: str
    answered_at: datetime


@dataclass(frozen=True, slots=True)
class ChapterDiagnosisEvidence:
    """薄弱章节的只读诊断证据包（供薄弱点归因诊断 Agent 生成一句话归因建议）。"""

    student_id: str
    candidate: WeakPointCandidate
    wrong_answers: tuple[WrongAnswerEvidence, ...] = ()
    wrong_type_counts: Mapping[str, int] = field(default_factory=dict)
    unwatched_video_titles: tuple[str, ...] = ()
    trend_direction: str = "insufficient"
    latest_answered_at: datetime | None = None
    practice_accuracy: float | None = None
    exam_accuracy: float | None = None


@dataclass(frozen=True, slots=True)
class WeakPoint:
    """薄弱点归因结果（FR-024）。"""

    chapter_id: str
    chapter_title: str
    accuracy: float
    advice: str


@dataclass(frozen=True, slots=True)
class DimensionStats:
    """单维度（练习 / 考试 / 综合）的学情统计视图。"""

    answered_count: int
    correct_count: int
    accuracy: float | None
    subjective_avg_score: float | None
    trend: tuple[TrendPoint, ...] = ()
    weak_points: tuple[WeakPoint, ...] = ()


@dataclass(frozen=True, slots=True)
class AnalyticsBreakdown:
    """按练习、考试与综合（练习+考试）拆分的学情对比视图。"""

    practice: DimensionStats
    exam: DimensionStats
    overall: DimensionStats


@dataclass(frozen=True, slots=True)
class StudentAnalytics:
    """学情看板完整领域视图。"""

    student_id: str
    profile: StudentProfile
    trend: tuple[TrendPoint, ...]
    weak_points: tuple[WeakPoint, ...]
    breakdown: AnalyticsBreakdown | None = None


@dataclass(frozen=True, slots=True)
class ChatTurn:
    """多轮学情对话中的单条消息快照（纯领域值对象，不依赖 shared.infrastructure.memory）。"""

    role: str
    content: str


@dataclass(frozen=True, slots=True)
class AnalyticsChatContext:
    """供学情对话诊断 Agent 消费的完整确定性事实与对话上下文。"""

    student_id: str
    analytics: StudentAnalytics
    unwatched_videos: tuple[VideoCatalogItem, ...] = ()
    message: str | None = None
    history: tuple[ChatTurn, ...] = ()


@dataclass(frozen=True, slots=True)
class AnalyticsChatReply:
    """学情对话诊断 Agent 的输出视图。"""

    student_id: str
    reply: str
    generated_by: str
    conversation_id: str | None = None
    quick_questions: tuple[str, ...] = ()
    analytics: StudentAnalytics | None = None


__all__ = [
    "AnalyticsBreakdown",
    "AnalyticsChatContext",
    "AnalyticsChatReply",
    "AnswerRecord",
    "ChapterDiagnosisEvidence",
    "ChatTurn",
    "DimensionStats",
    "StudentAnalytics",
    "StudentLearningData",
    "StudentProfile",
    "TrendPoint",
    "VideoCatalogItem",
    "VideoProgressRecord",
    "WeakPoint",
    "WeakPointCandidate",
    "WrongAnswerEvidence",
]
