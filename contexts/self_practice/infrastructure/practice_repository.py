"""练习仓储实现（SQLAlchemy，注入 session）。

只实现 `domain/repositories.py` 的 Protocol；表模型来自
`shared.infrastructure.db.models`（只读不改），ORM 对象不跨层传递，
统一转成 `SessionRecord` / `QuestionRecord` 只读数据类。

依赖方向：infrastructure → domain + shared.infrastructure，符合四层契约。
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Sequence
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import case, delete, func, select
from sqlalchemy.orm import Session

from contexts.self_practice.domain.ports import GradeResult, Question
from contexts.self_practice.domain.repositories import (
    AnswerRecord,
    QuestionRecord,
    SessionRecord,
    SessionSummary,
)
from shared.common.enums import PracticeStatus, QuestionType, SessionType
from shared.common.util.date_util import today_cn, utc_now_naive
from shared.infrastructure.db.models import PracticeAnswer, PracticeQuestion, PracticeSession, Video


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _answer_id(practice_id: str, question_id: str) -> str:
    """确定性作答主键：同一会话同一题重复写入落到同一行（主键上限 64）。"""
    raw = f"ans_{practice_id}_{question_id}"
    if len(raw) <= 64:
        return raw
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]
    return f"ans_{digest}"


class SqlPracticeRepository:
    """`PracticeRepository` 的 SQLAlchemy 实现；`session` 由请求注入。"""

    def __init__(self, *, session: Session) -> None:
        self._session = session

    def count_today(
        self,
        *,
        student_id: str,
        session_type: SessionType | str,
        now: datetime | None = None,
    ) -> int:
        """按中国自然日统计有题目的会话（FR-040），忽略历史空卷。"""
        start = datetime.combine(today_cn(now), time.min)
        has_questions = (
            select(PracticeQuestion.question_id)
            .where(PracticeQuestion.practice_id == PracticeSession.practice_id)
            .exists()
        )
        return self._session.scalar(
            select(func.count()).select_from(PracticeSession).where(
                PracticeSession.student_id == student_id,
                PracticeSession.session_type == SessionType(session_type),
                PracticeSession.started_at >= start,
                PracticeSession.started_at < start + timedelta(days=1),
                has_questions,
            )
        ) or 0

    def get_video_contents(self, *, video_ids: Sequence[str]) -> dict[str, str]:
        """按 id 读 `video.content_md`；缺失 / 空字符串不返回（D-18）。"""
        if not video_ids:
            return {}
        rows = self._session.scalars(select(Video).where(Video.video_id.in_(video_ids))).all()
        return {
            video.video_id: video.content_md
            for video in rows
            if isinstance(video.content_md, str) and video.content_md.strip()
        }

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
        self._session.add(
            PracticeSession(
                practice_id=practice_id,
                student_id=student_id,
                course_id=course_id,
                course_title=course_title,
                chapter_id=chapter_id,
                video_ids=list(video_ids),
                session_type=SessionType(session_type),
                started_at=started_at or utc_now_naive(),
            )
        )
        self._session.flush()

    def save_questions(self, *, practice_id: str, questions: Sequence[Question]) -> None:
        for question in questions:
            self._session.add(
                PracticeQuestion(
                    question_id=question.question_id,
                    practice_id=practice_id,
                    video_id=question.video_id,
                    question_type=QuestionType(question.question_type),
                    content=dict(question.content),
                    reference_answer=dict(question.reference_answer),
                    explanation=question.explanation or None,
                )
            )
        self._session.flush()

    def get_session(self, *, practice_id: str) -> SessionRecord | None:
        row = self._session.get(PracticeSession, practice_id)
        if row is None:
            return None
        return SessionRecord(
            practice_id=row.practice_id,
            student_id=row.student_id,
            session_type=row.session_type,
            course_id=row.course_id,
            course_title=row.course_title,
            chapter_id=row.chapter_id,
            video_ids=list(row.video_ids or []),
            started_at=row.started_at,
            submitted_at=row.submitted_at,
            total_score=float(row.total_score) if row.total_score is not None else None,
            full_score=float(row.full_score) if row.full_score is not None else None,
            status=str(row.status),
        )

    def get_questions(self, *, practice_id: str) -> list[QuestionRecord]:
        rows = self._session.scalars(
            select(PracticeQuestion)
            .where(PracticeQuestion.practice_id == practice_id)
            .order_by(PracticeQuestion.created_at, PracticeQuestion.question_id)
        ).all()
        return [
            QuestionRecord(
                question_id=row.question_id,
                practice_id=row.practice_id,
                video_id=row.video_id,
                question_type=str(row.question_type),
                content=dict(row.content or {}),
                reference_answer=dict(row.reference_answer or {}),
                explanation=row.explanation,
            )
            for row in rows
        ]

    def list_submitted_sessions(
        self,
        *,
        student_id: str,
        session_type: SessionType | str | None = None,
    ) -> list[SessionSummary]:
        """契约 §2.10：只返回已提交，按发起时间倒序，一次批量聚合作答统计。"""
        stmt = (
            select(PracticeSession)
            .where(
                PracticeSession.student_id == student_id,
                PracticeSession.status == PracticeStatus.SUBMITTED,
            )
            .order_by(PracticeSession.started_at.desc(), PracticeSession.practice_id.desc())
        )
        if session_type is not None:
            stmt = stmt.where(PracticeSession.session_type == SessionType(session_type))
        rows = self._session.scalars(stmt).all()
        if not rows:
            return []

        stats = self._session.execute(
            select(
                PracticeAnswer.practice_id,
                func.count(PracticeAnswer.answer_id),
                func.sum(case((PracticeAnswer.is_correct.is_(True), 1), else_=0)),
            )
            .where(PracticeAnswer.practice_id.in_([row.practice_id for row in rows]))
            .group_by(PracticeAnswer.practice_id)
        ).all()
        counts = {
            practice_id: (int(total), int(correct or 0))
            for practice_id, total, correct in stats
        }
        return [
            SessionSummary(
                practice_id=row.practice_id,
                session_type=row.session_type,
                course_title=row.course_title,
                started_at=row.started_at,
                submitted_at=row.submitted_at,
                status=str(row.status),
                total_score=float(row.total_score) if row.total_score is not None else None,
                full_score=float(row.full_score) if row.full_score is not None else None,
                question_count=counts.get(row.practice_id, (0, 0))[0],
                correct_count=counts.get(row.practice_id, (0, 0))[1],
            )
            for row in rows
        ]

    def get_answers(self, *, practice_id: str) -> list[AnswerRecord]:
        rows = self._session.scalars(
            select(PracticeAnswer).where(PracticeAnswer.practice_id == practice_id)
        ).all()
        return [
            AnswerRecord(
                question_id=row.question_id,
                answer_content=row.answer_content,
                is_correct=row.is_correct,
                score=float(row.score) if row.score is not None else None,
                feedback=row.feedback,
            )
            for row in rows
        ]

    def save_answers(
        self,
        *,
        practice_id: str,
        student_id: str,
        answers: Sequence[GradeResult],
        answer_contents: dict[str, Any],
        manual_ids: Sequence[str],
    ) -> None:
        manual = set(manual_ids)
        # 幂等：重复提交（前端超时重试）先清掉旧作答，再批量写，避免同一题两条记录
        self._session.execute(
            delete(PracticeAnswer).where(PracticeAnswer.practice_id == practice_id)
        )
        for result in answers:
            is_manual = result.question_id in manual
            self._session.add(
                PracticeAnswer(
                    # 确定性主键：同一 (practice_id, question_id) 重复写入也不会出现两条
                    answer_id=_answer_id(practice_id, result.question_id),
                    practice_id=practice_id,
                    question_id=result.question_id,
                    student_id=student_id,
                    answer_content=answer_contents.get(result.question_id),
                    is_correct=None if is_manual else result.is_correct,
                    score=None if is_manual else Decimal(str(result.score)),
                    feedback=result.feedback,
                )
            )
        self._session.flush()

    def submit_session(
        self, *, practice_id: str, total_score: float, full_score: float, submitted_at: datetime
    ) -> None:
        row = self._session.get(PracticeSession, practice_id)
        if row is None:
            return
        row.total_score = Decimal(str(total_score))
        row.full_score = Decimal(str(full_score))
        row.submitted_at = submitted_at
        from shared.common.enums import PracticeStatus

        row.status = PracticeStatus.SUBMITTED
        self._session.flush()

    def commit(self) -> None:
        self._session.commit()


__all__ = ["SqlPracticeRepository"]
