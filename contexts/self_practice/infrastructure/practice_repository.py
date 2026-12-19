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

from sqlalchemy import and_, case, delete, func, or_, select, update
from sqlalchemy.orm import Session

from contexts.self_practice.domain.ports import GradeResult, Question
from contexts.self_practice.domain.repositories import (
    AnswerRecord,
    QuestionRecord,
    SessionRecord,
    SessionSummary,
)
from shared.common.enums import (
    GenerationStatus,
    PracticeStatus,
    QuestionStatus,
    QuestionType,
    SessionType,
)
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
        """按中国自然日统计已消耗次数的会话（决策 D-25 / D-26），忽略历史空卷与失败任务。"""
        start = datetime.combine(today_cn(now), time.min)
        end = start + timedelta(days=1)
        has_questions = (
            select(PracticeQuestion.question_id)
            .where(PracticeQuestion.practice_id == PracticeSession.practice_id)
            .exists()
        )
        # 新出题：当天发起即预占（generating 或已生成题目）；失败任务不占次数。
        new_generated = and_(
            PracticeSession.reused_from.is_(None),
            PracticeSession.started_at >= start,
            PracticeSession.started_at < end,
        )
        reused_submitted = and_(
            PracticeSession.reused_from.is_not(None),
            PracticeSession.status == PracticeStatus.SUBMITTED,
            PracticeSession.submitted_at >= start,
            PracticeSession.submitted_at < end,
        )
        counted = or_(
            has_questions,
            PracticeSession.generation_state == GenerationStatus.GENERATING.value,
        )
        not_failed = or_(
            PracticeSession.generation_state.is_(None),
            PracticeSession.generation_state != GenerationStatus.FAILED.value,
        )
        return self._session.scalar(
            select(func.count())
            .select_from(PracticeSession)
            .where(
                PracticeSession.student_id == student_id,
                PracticeSession.session_type == SessionType(session_type),
                counted,
                not_failed,
                or_(new_generated, reused_submitted),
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
        reused_from: str | None = None,
        generation_state: str | None = None,
        generation_warnings: Sequence[dict[str, Any]] | None = None,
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
                reused_from=reused_from,
                generation_state=str(generation_state) if generation_state is not None else None,
                generation_warnings=(
                    [dict(item) for item in generation_warnings]
                    if generation_warnings is not None
                    else None
                ),
            )
        )
        self._session.flush()

    def update_generation_state(
        self, *, practice_id: str, state: str, error: str | None = None
    ) -> None:
        row = self._session.get(PracticeSession, practice_id)
        if row is None:
            return
        row.generation_state = str(state)
        row.generation_error = error
        self._session.flush()

    def find_generating_session(
        self, *, student_id: str, session_type: SessionType | str
    ) -> SessionRecord | None:
        row = self._session.scalars(
            select(PracticeSession)
            .where(
                PracticeSession.student_id == student_id,
                PracticeSession.session_type == SessionType(session_type),
                PracticeSession.archived_at.is_(None),
                PracticeSession.generation_state == GenerationStatus.GENERATING.value,
            )
            .order_by(PracticeSession.started_at.desc(), PracticeSession.practice_id.desc())
            .limit(1)
        ).first()
        return self._to_session_record(row) if row is not None else None

    def fail_stale_generations(self, *, error: str) -> int:
        result = self._session.execute(
            update(PracticeSession)
            .where(PracticeSession.generation_state == GenerationStatus.GENERATING.value)
            .values(
                generation_state=GenerationStatus.FAILED.value,
                generation_error=error,
            )
        )
        self._session.flush()
        return int(result.rowcount or 0)

    def clone_questions(
        self,
        *,
        source_practice_id: str,
        target_practice_id: str,
        new_question_ids: Sequence[str],
    ) -> None:
        """按源题顺序复制题目；新 question_id 保证与源会话互不冲突。"""
        source_questions = self._session.scalars(
            select(PracticeQuestion)
            .where(PracticeQuestion.practice_id == source_practice_id)
            .order_by(PracticeQuestion.created_at, PracticeQuestion.question_id)
        ).all()
        ids = list(new_question_ids)
        if len(ids) != len(source_questions):
            raise ValueError("new_question_ids 数量必须与源题目一致")
        if not source_questions:
            return
        base_time = source_questions[0].created_at
        for index, (source, new_id) in enumerate(zip(source_questions, ids, strict=True)):
            self._session.add(
                PracticeQuestion(
                    question_id=new_id,
                    practice_id=target_practice_id,
                    video_id=source.video_id,
                    question_type=source.question_type,
                    content=dict(source.content or {}),
                    reference_answer=dict(source.reference_answer or {}),
                    explanation=source.explanation,
                    status=QuestionStatus.ACTIVE,
                    # 顺序递增，保证 get_questions 的排序与源题一致
                    created_at=base_time + timedelta(microseconds=index),
                )
            )
        self._session.flush()

    def archive_session(self, *, practice_id: str, archived_at: datetime) -> bool:
        """条件归档：仅未归档的记录能更新成功（防并发重复再次练习）。"""
        row = self._session.get(PracticeSession, practice_id)
        if row is None or row.archived_at is not None:
            return False
        result = self._session.execute(
            update(PracticeSession)
            .where(
                PracticeSession.practice_id == practice_id,
                PracticeSession.archived_at.is_(None),
            )
            .values(archived_at=archived_at)
        )
        self._session.expire(row)
        self._session.flush()
        return bool(result.rowcount)

    def save_draft(
        self,
        *,
        practice_id: str,
        student_id: str,
        answers: list[dict[str, Any]],
        saved_at: datetime,
    ) -> None:
        row = self._session.get(PracticeSession, practice_id)
        if row is None or row.student_id != student_id:
            return
        row.draft_answers = [dict(item) for item in answers]
        row.draft_saved_at = saved_at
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
        return self._to_session_record(row) if row is not None else None

    @staticmethod
    def _to_session_record(row: PracticeSession) -> SessionRecord:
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
            reused_from=row.reused_from,
            archived_at=row.archived_at,
            draft_answers=(
                [dict(item) for item in row.draft_answers]
                if row.draft_answers is not None
                else None
            ),
            draft_saved_at=row.draft_saved_at,
            generation_state=row.generation_state,
            generation_error=row.generation_error,
            generation_warnings=(
                [dict(item) for item in row.generation_warnings]
                if row.generation_warnings is not None
                else None
            ),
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

    def list_history_sessions(
        self,
        *,
        student_id: str,
        session_type: SessionType | str | None = None,
    ) -> list[SessionSummary]:
        """契约 §2.10（决策 D-25 / D-26）：未归档已提交 + 已暂存练习草稿
        + 新流程未归档的 generating/ready/failed 会话。"""
        draft_only = and_(
            PracticeSession.session_type == SessionType.PRACTICE,
            PracticeSession.status == PracticeStatus.IN_PROGRESS,
            PracticeSession.draft_saved_at.is_not(None),
        )
        # 决策 D-26：新流程（generation_state 非空）的未提交会话也要进入历史，
        # 包括出题中、待作答（含考试）与出题失败；旧孤儿 in_progress 仍不展示。
        generated_open = and_(
            PracticeSession.status == PracticeStatus.IN_PROGRESS,
            PracticeSession.generation_state.is_not(None),
        )
        stmt = (
            select(PracticeSession)
            .where(
                PracticeSession.student_id == student_id,
                PracticeSession.archived_at.is_(None),
                or_(
                    PracticeSession.status == PracticeStatus.SUBMITTED,
                    draft_only,
                    generated_open,
                ),
            )
            .order_by(PracticeSession.started_at.desc(), PracticeSession.practice_id.desc())
        )
        if session_type is not None:
            stmt = stmt.where(PracticeSession.session_type == SessionType(session_type))
        rows = self._session.scalars(stmt).all()
        if not rows:
            return []

        ids = [row.practice_id for row in rows]
        stats = self._session.execute(
            select(
                PracticeAnswer.practice_id,
                func.count(PracticeAnswer.answer_id),
                func.sum(case((PracticeAnswer.is_correct.is_(True), 1), else_=0)),
            )
            .where(PracticeAnswer.practice_id.in_(ids))
            .group_by(PracticeAnswer.practice_id)
        ).all()
        counts = {
            practice_id: (int(total), int(correct or 0))
            for practice_id, total, correct in stats
        }
        question_stats = self._session.execute(
            select(PracticeQuestion.practice_id, func.count(PracticeQuestion.question_id))
            .where(PracticeQuestion.practice_id.in_(ids))
            .group_by(PracticeQuestion.practice_id)
        ).all()
        question_counts = {practice_id: int(total) for practice_id, total in question_stats}
        summaries: list[SessionSummary] = []
        for row in rows:
            answer_total, correct = counts.get(row.practice_id, (0, 0))
            if str(row.status) == PracticeStatus.SUBMITTED.value:
                question_count = answer_total if answer_total else question_counts.get(
                    row.practice_id, 0
                )
            else:
                question_count = question_counts.get(row.practice_id, 0)
            summaries.append(
                SessionSummary(
                    practice_id=row.practice_id,
                    session_type=row.session_type,
                    course_title=row.course_title,
                    started_at=row.started_at,
                    submitted_at=row.submitted_at,
                    status=str(row.status),
                    total_score=float(row.total_score) if row.total_score is not None else None,
                    full_score=float(row.full_score) if row.full_score is not None else None,
                    question_count=question_count,
                    correct_count=correct,
                    draft_saved_at=row.draft_saved_at,
                    generation_state=row.generation_state,
                    generation_error=row.generation_error,
                )
            )
        return summaries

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
        row.status = PracticeStatus.SUBMITTED
        row.draft_answers = None
        row.draft_saved_at = None
        self._session.flush()

    def commit(self) -> None:
        self._session.commit()

    def rollback(self) -> None:
        self._session.rollback()


__all__ = ["SqlPracticeRepository"]
