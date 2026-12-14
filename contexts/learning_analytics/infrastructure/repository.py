"""学情分析只读仓储实现（LA-09 + 落点 1/2 富证据采集）。

硬性约束：
- 只做 SELECT 查询，不对任何表执行写操作（决策 D-09）。
- 只读取 shared/infrastructure/db/models.py 的共享表模型，绝不 import self_practice。
- 将 ORM 行转换为 domain 值对象后返回，不把 ORM 实例透传给上层。
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from contexts.learning_analytics.domain.models import (
    AnswerRecord,
    StudentLearningData,
    VideoCatalogItem,
    VideoProgressRecord,
)
from shared.common.enums import QuestionType
from shared.infrastructure.db.models import (
    Chapter,
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    StudentVideoProgress,
    Video,
)


def _extract_stem(content: Any) -> str:
    if isinstance(content, dict):
        stem = content.get("stem")
        if isinstance(stem, str):
            return stem
    return ""


def _infer_session_max_scores(session_rows: list[Any]) -> dict[str, float | None]:
    """根据会话总满分与题型组成推导单题满分（供主观题百分制折算）。"""
    if not session_rows:
        return {}
    raw_full = session_rows[0].session_full_score
    if raw_full is None:
        return {}
    full_score = float(raw_full)
    if full_score <= 0:
        return {}

    n_total = len(session_rows)
    if abs(full_score - float(n_total)) < 1e-6:
        return {row.answer_id: 1.0 for row in session_rows}

    n_essay = sum(1 for row in session_rows if row.question_type is QuestionType.ESSAY)
    n_scenario = sum(1 for row in session_rows if row.question_type is QuestionType.SCENARIO)
    n_obj = n_total - n_essay - n_scenario
    demo_expected = n_obj * 2.0 + n_essay * 10.0 + n_scenario * 15.0
    if abs(full_score - demo_expected) < 1e-6:
        mapping: dict[str, float | None] = {}
        for row in session_rows:
            if row.question_type is QuestionType.ESSAY:
                mapping[row.answer_id] = 10.0
            elif row.question_type is QuestionType.SCENARIO:
                mapping[row.answer_id] = 15.0
            else:
                mapping[row.answer_id] = 2.0
        return mapping
    return {}


class SqlAlchemyAnalyticsRepository:
    """基于 SQLAlchemy 的学情只读仓储（实现 AnalyticsRepositoryPort）。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_student_learning_data(self, student_id: str) -> StudentLearningData:
        progress_records = self._fetch_progress_records(student_id)
        purchased_course_ids = {record.course_id for record in progress_records}
        course_videos = self._fetch_course_videos(purchased_course_ids)
        answer_records = self._fetch_answer_records(student_id)

        chapter_ids = {
            cid
            for record in answer_records
            for cid in (record.video_chapter_id, record.session_chapter_id)
            if cid
        }
        chapter_ids.update(video.chapter_id for video in course_videos)
        chapter_titles = self._fetch_chapter_titles(chapter_ids)

        return StudentLearningData(
            student_id=student_id,
            progress_records=progress_records,
            purchased_course_total_videos=len(course_videos),
            answer_records=answer_records,
            chapter_titles=chapter_titles,
            course_videos=course_videos,
        )

    def _fetch_progress_records(self, student_id: str) -> tuple[VideoProgressRecord, ...]:
        stmt = (
            select(
                Video.course_id,
                StudentVideoProgress.video_id,
                StudentVideoProgress.chapter_id,
                StudentVideoProgress.completed_at,
            )
            .join(Video, Video.video_id == StudentVideoProgress.video_id)
            .where(StudentVideoProgress.student_id == student_id)
        )
        rows = self._session.execute(stmt).all()
        return tuple(
            VideoProgressRecord(
                course_id=row.course_id,
                video_id=row.video_id,
                chapter_id=row.chapter_id,
                completed_at=row.completed_at,
            )
            for row in rows
        )

    def _fetch_course_videos(self, course_ids: set[str]) -> tuple[VideoCatalogItem, ...]:
        if not course_ids:
            return ()
        stmt = (
            select(
                Video.video_id,
                Video.chapter_id,
                Video.course_id,
                Video.title,
                Video.sort_order,
            )
            .where(Video.course_id.in_(course_ids))
            .order_by(Video.course_id, Video.chapter_id, Video.sort_order, Video.video_id)
        )
        rows = self._session.execute(stmt).all()
        return tuple(
            VideoCatalogItem(
                video_id=row.video_id,
                chapter_id=row.chapter_id,
                course_id=row.course_id,
                title=row.title,
                sort_order=row.sort_order,
            )
            for row in rows
        )

    def _fetch_answer_records(self, student_id: str) -> tuple[AnswerRecord, ...]:
        # outerjoin Video：章节考试题的 practice_question.video_id 为空，
        # 需保留记录并由 domain 层回退到 practice_session.chapter_id（决策 D-16）。
        stmt = (
            select(
                PracticeAnswer.answer_id,
                PracticeAnswer.practice_id,
                PracticeAnswer.question_id,
                PracticeQuestion.question_type,
                PracticeQuestion.content,
                PracticeAnswer.is_correct,
                PracticeAnswer.score,
                PracticeAnswer.feedback,
                PracticeAnswer.answered_at,
                Video.chapter_id.label("video_chapter_id"),
                PracticeSession.chapter_id.label("session_chapter_id"),
                PracticeSession.session_type.label("session_type"),
                PracticeSession.full_score.label("session_full_score"),
            )
            .join(PracticeQuestion, PracticeQuestion.question_id == PracticeAnswer.question_id)
            .join(PracticeSession, PracticeSession.practice_id == PracticeAnswer.practice_id)
            .outerjoin(Video, Video.video_id == PracticeQuestion.video_id)
            .where(PracticeAnswer.student_id == student_id)
        )
        rows = self._session.execute(stmt).all()
        by_session: dict[str, list[Any]] = defaultdict(list)
        for row in rows:
            by_session[row.practice_id].append(row)
        max_score_map: dict[str, float | None] = {}
        for session_rows in by_session.values():
            max_score_map.update(_infer_session_max_scores(session_rows))
        return tuple(
            AnswerRecord(
                answer_id=row.answer_id,
                question_id=row.question_id,
                question_type=row.question_type,
                is_correct=row.is_correct,
                score=float(row.score) if row.score is not None else None,
                answered_at=row.answered_at,
                video_chapter_id=row.video_chapter_id,
                session_chapter_id=row.session_chapter_id,
                question_stem=_extract_stem(row.content),
                feedback=row.feedback,
                session_type=row.session_type,
                max_score=max_score_map.get(row.answer_id),
            )
            for row in rows
        )

    def _fetch_chapter_titles(self, chapter_ids: set[str]) -> dict[str, str]:
        if not chapter_ids:
            return {}
        stmt = select(Chapter.chapter_id, Chapter.title).where(
            Chapter.chapter_id.in_(chapter_ids)
        )
        return {
            chapter_id: title for chapter_id, title in self._session.execute(stmt).all()
        }


__all__ = ["SqlAlchemyAnalyticsRepository"]
