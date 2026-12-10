"""表模型读写（决策 D-10）。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from shared.common.enums import (
    MessageRole,
    MessageSource,
    PracticeStatus,
    QuestionStatus,
    QuestionType,
    SessionType,
)
from shared.infrastructure.db.models import (
    Chapter,
    ConversationMessage,
    Course,
    Lead,
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    StudentVideoProgress,
    Video,
)


def _seed_course(session: Session) -> tuple[Course, Chapter, Video]:
    course = Course(course_id="course_001", title="机器学习入门", subject_level1="人工智能")
    chapter = Chapter(chapter_id="chap_001", course_id="course_001", title="第 1 章", sort_order=1)
    video = Video(
        video_id="vid_01",
        chapter_id="chap_001",
        course_id="course_001",
        title="1.1 什么是机器学习",
        duration_seconds=1800,
        sort_order=1,
        content_md="# 什么是机器学习\n\n讲解内容……",
        summary="监督学习与无监督学习的区别",
    )
    session.add_all([course, chapter, video])
    session.flush()
    return course, chapter, video


def test_course_chapter_video_roundtrip(session: Session) -> None:
    _seed_course(session)
    video = session.get(Video, "vid_01")
    assert video is not None
    assert video.course_id == "course_001"
    assert video.duration_seconds == 1800


def test_progress_unique_per_student_video(session: Session) -> None:
    _, _, video = _seed_course(session)
    session.add(
        StudentVideoProgress(
            student_id="stu_1001", video_id=video.video_id, chapter_id="chap_001"
        )
    )
    session.flush()
    session.add(
        StudentVideoProgress(
            student_id="stu_1001", video_id=video.video_id, chapter_id="chap_001"
        )
    )
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_practice_session_question_answer_roundtrip(session: Session) -> None:
    _seed_course(session)
    session.add(
        PracticeSession(
            practice_id="pr_001",
            student_id="stu_1001",
            course_id="course_001",
            course_title="机器学习入门",
            chapter_id="chap_001",
            video_ids=["vid_01"],
            session_type=SessionType.CHAPTER_EXAM,
        )
    )
    session.add(
        PracticeQuestion(
            question_id="q1",
            practice_id="pr_001",
            video_id="vid_01",
            question_type=QuestionType.INDEFINITE,
            content={"stem": "下列哪些属于监督学习？", "options": [{"label": "A", "text": "分类"}]},
            reference_answer={"answer": [0]},
            explanation="分类有标签",
        )
    )
    session.add(
        PracticeAnswer(
            answer_id="a1",
            practice_id="pr_001",
            question_id="q1",
            student_id="stu_1001",
            answer_content=[0],
            is_correct=True,
            score=Decimal("1.00"),
            feedback="正确",
        )
    )
    session.commit()

    loaded = session.get(PracticeSession, "pr_001")
    assert loaded is not None
    assert loaded.session_type is SessionType.CHAPTER_EXAM  # 枚举按值存取
    assert loaded.status is PracticeStatus.IN_PROGRESS
    assert loaded.video_ids == ["vid_01"]  # JSON 往返

    question = session.get(PracticeQuestion, "q1")
    assert question is not None
    assert question.question_type is QuestionType.INDEFINITE
    assert question.status is QuestionStatus.ACTIVE
    assert question.content["options"][0]["label"] == "A"

    answer = session.get(PracticeAnswer, "a1")
    assert answer is not None
    assert answer.is_correct is True
    assert answer.score == Decimal("1.00")


def test_conversation_message_keeps_sources(session: Session) -> None:
    session.add_all(
        [
            ConversationMessage(
                message_id="m1",
                conversation_id="conv_1",
                role=MessageRole.USER,
                message="问题",
                source=MessageSource.TEACHING,
                user_id="stu_1001",
            ),
            ConversationMessage(
                message_id="m2",
                conversation_id="conv_1",
                role=MessageRole.ASSISTANT,
                message="回答",
                source=MessageSource.TEACHING,
                sources=[{"chapterId": "chap_001", "anchor": "# 什么是机器学习"}],
            ),
        ]
    )
    session.commit()
    rows = session.scalars(
        select(ConversationMessage).order_by(ConversationMessage.message_id)
    ).all()
    assert [r.role for r in rows] == [MessageRole.USER, MessageRole.ASSISTANT]
    assert rows[1].sources[0]["chapterId"] == "chap_001"


def test_lead_defaults(session: Session) -> None:
    session.add(Lead(lead_id="lead_1", phone="13812345678", intent_direction="人工智能"))
    session.commit()
    lead = session.get(Lead, "lead_1")
    assert lead is not None
    assert lead.follow_status.value == "new"
    assert lead.is_vip_reported is False
    assert isinstance(lead.created_at, datetime)
