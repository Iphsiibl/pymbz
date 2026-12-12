"""练习仓储端口（domain 层，只定义 Protocol，不碰 ORM）。

为什么要这一层：application 的图节点需要读写三张表，但不能 import
`shared.infrastructure`；把读写能力抽象成 Port，由 infrastructure 实现、
interface/dependencies.py 注入（决策 D-09 的依赖倒置）。

表模型在 `shared/infrastructure/db/models.py`，**只读不改**；本模块的
`SessionRecord` / `QuestionRecord` 是领域侧只读数据类，ORM 对象不跨层传递。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol, runtime_checkable

from contexts.self_practice.domain.ports import GradeResult, Question
from shared.common.enums import SessionType


@dataclass(frozen=True, slots=True)
class SessionRecord:
    """`practice_session` 的只读投影。"""

    practice_id: str
    student_id: str
    session_type: SessionType
    course_id: str | None
    course_title: str | None
    chapter_id: str | None
    video_ids: list[str]
    started_at: datetime
    submitted_at: datetime | None
    total_score: float | None
    full_score: float | None
    status: str


@dataclass(frozen=True, slots=True)
class QuestionRecord:
    """`practice_question` 的只读投影。"""

    question_id: str
    practice_id: str
    video_id: str | None
    question_type: str
    content: dict[str, Any]
    reference_answer: dict[str, Any]
    explanation: str | None


@dataclass(frozen=True, slots=True)
class AnswerRecord:
    """`practice_answer` 的只读投影（回顾接口用）。"""

    question_id: str
    answer_content: Any
    is_correct: bool | None
    score: float | None
    feedback: str | None


@dataclass(frozen=True, slots=True)
class SessionSummary:
    """历史列表的一条记录（`practice_session` + 作答统计）。"""

    practice_id: str
    session_type: SessionType
    course_title: str | None
    started_at: datetime
    submitted_at: datetime | None
    status: str
    total_score: float | None
    full_score: float | None
    question_count: int
    correct_count: int


@runtime_checkable
class PracticeRepository(Protocol):
    """练习 / 考试三张表的读写端口。"""

    def count_today(
        self,
        *,
        student_id: str,
        session_type: SessionType | str,
        now: datetime | None = None,
    ) -> int:
        """按中国自然日统计已发起的会话数（FR-040 每日限额）。"""
        ...

    def get_video_contents(self, *, video_ids: Sequence[str]) -> dict[str, str]:
        """按 id 批量读 `video.content_md`（D-18 主路径）；缺失 / 空值不放进结果。"""
        ...

    def create_session(
        self,
        *,
        practice_id: str,
        student_id: str,
        session_type: SessionType | str,
        course_id: str | None,
        course_title: str | None,
        chapter_id: str | None,
        video_ids: Sequence[str],
        started_at: datetime | None = None,
    ) -> None:
        """建一条 `practice_session`，状态 `in_progress`。"""
        ...

    def save_questions(self, *, practice_id: str, questions: Sequence[Question]) -> None:
        """批量写 `practice_question`（含参考答案，判分时按 id 读回）。"""
        ...

    def get_session(self, *, practice_id: str) -> SessionRecord | None:
        """读会话；不存在返回 None。"""
        ...

    def list_submitted_sessions(
        self,
        *,
        student_id: str,
        session_type: SessionType | str | None = None,
    ) -> list[SessionSummary]:
        """按学生列已提交会话（时间倒序），并聚合作答统计（契约 §2.10）。"""
        ...

    def get_questions(self, *, practice_id: str) -> list[QuestionRecord]:
        """按 practice_id 读全部题目。"""
        ...

    def get_answers(self, *, practice_id: str) -> list[AnswerRecord]:
        """按 practice_id 读全部作答记录（回顾接口回填 myAnswer 等）。"""
        ...

    def save_answers(
        self,
        *,
        practice_id: str,
        student_id: str,
        answers: Sequence[GradeResult],
        answer_contents: dict[str, Any],
        manual_ids: Sequence[str],
    ) -> None:
        """批量写 `practice_answer`；`manual_ids` 中的题 is_correct / score 落 None。"""
        ...

    def submit_session(
        self, *, practice_id: str, total_score: float, full_score: float, submitted_at: datetime
    ) -> None:
        """更新会话为 `submitted` 并写分数。"""
        ...

    def commit(self) -> None:
        """提交当前事务。

        请求级 session 由 `get_session` 在 finally 里 close（未提交会回滚），
        所以每个写节点结束必须显式提交，否则跨请求读不到数据。
        """
        ...


__all__ = [
    "AnswerRecord",
    "PracticeRepository",
    "QuestionRecord",
    "SessionRecord",
    "SessionSummary",
]
