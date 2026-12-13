"""仅使用内存库验证种子脚本和出题数据读取。"""

from __future__ import annotations

import json
from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from contexts.platform.infrastructure.course_repository import SqlCourseCatalog
from contexts.platform.infrastructure.learning_repository import SqlLearningRepository
from contexts.self_practice.infrastructure.practice_repository import SqlPracticeRepository
from scripts import seed
from scripts.course_materials import TRANSFORMER
from shared.common.util.string_util import has_long_code_block
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models import (
    Chapter,
    Course,
    Student,
    StudentCoursePurchase,
    StudentVideoProgress,
    Video,
)


@pytest.fixture
def database(monkeypatch: pytest.MonkeyPatch) -> Iterator[sessionmaker[Session]]:
    engine = create_engine("sqlite:///:memory:")
    factory = sessionmaker(engine, autoflush=False)
    monkeypatch.setattr(seed, "init_db", lambda: Base.metadata.create_all(engine))
    monkeypatch.setattr(seed, "SessionLocal", factory)
    try:
        seed.seed(materials_only=True)
        yield factory
    finally:
        engine.dispose()


def test_practice_and_exam_materials(database: sessionmaker[Session]) -> None:
    original = json.loads(TRANSFORMER.read_text(encoding="utf-8"))
    with database() as session:
        catalog = SqlCourseCatalog(session)
        repo = SqlPracticeRepository(session=session)
        assert session.query(Course).count() == session.query(Chapter).count() == 32
        assert session.query(Video).count() == 39
        for model in (Student, StudentCoursePurchase, StudentVideoProgress):
            assert session.query(model).count() == 0
        for row in seed.load_upstream_courses():
            course_id = str(row["course_id"])
            knowledge = catalog.list_knowledge_points(course_id=course_id)
            assert knowledge.lesson_num == row["lesson_num"]
            items = knowledge.items
            assert 45 * 60 <= sum(i.duration_seconds for i in items) <= 120 * 60
            assert all(i.has_content and i.summary and i.chapter_id for i in items)
            docs = repo.get_video_contents(video_ids=[i.video_id for i in items])
            if course_id == original["course"]["courseId"]:
                for item, source in zip(items, original["videos"], strict=True):
                    assert item.video_id == source["videoId"]
                    assert docs[item.video_id] == source["courseDocument"]
                    assert item.summary == source["summary"]
            else:
                (item,) = items
                assert item.duration_seconds == 3600 and item.title.startswith("【演示】")
                assert has_long_code_block(docs[item.video_id])


def test_reimport_preserves_edits_and_progress(database: sessionmaker[Session]) -> None:
    with database() as session:
        video = session.query(Video).filter(Video.title.like("【演示】%")).first()
        assert video is not None
        vid = video.video_id
        video.content_md = "教研修订"
        session.add(
            StudentVideoProgress(
                student_id=seed.STUDENT_ID,
                chapter_id=video.chapter_id,
                video_id=vid,
                completed_at=seed.cn_now_naive(),
            )
        )
        session.commit()
    seed.seed(materials_only=True)
    seed.seed()
    seed.seed()
    with database() as session:
        assert session.query(Video).count() == 42
        assert session.get(Video, vid).content_md == "教研修订"
        assert session.query(StudentVideoProgress).filter_by(video_id=vid).count() == 1
        assert session.query(StudentCoursePurchase).one().course_id == seed.COURSE_ID


def test_conflicting_video_rolls_back(database: sessionmaker[Session]) -> None:
    with database() as session:
        original = json.loads(TRANSFORMER.read_text(encoding="utf-8"))
        first = session.get(Video, original["videos"][0]["videoId"])
        session.delete(first)
        demo = session.query(Video).filter(Video.title.like("【演示】%")).first()
        demo.course_id = original["course"]["courseId"]
        session.commit()
    with pytest.raises(ValueError, match="已属于其他课程"):
        seed.seed(materials_only=True)
    with database() as session:
        assert session.get(Video, original["videos"][0]["videoId"]) is None


def test_snapshot_duration_and_literal_search(database: sessionmaker[Session]) -> None:
    with database() as session:
        catalog = SqlCourseCatalog(session)
        mysql = catalog.list_courses(keyword="MYSQL技术").items[0]
        assert mysql.lesson_num == 20 and mysql.video_count == 1
        assert mysql.duration_seconds is None
        session.add(StudentCoursePurchase(student_id="test", course_id=mysql.course_id))
        session.commit()
        mine = SqlLearningRepository(session)
        assert mine.list_my_courses(student_id="test").items[0].duration_seconds is None
        for keyword in ("_", "%"):
            assert not mine.list_my_courses(student_id="test", keyword=keyword).items
            expected = {
                course.course_id
                for course in session.query(Course).filter_by(listed=True)
                if keyword in course.title or keyword in (course.description or "")
            }
            matches = catalog.list_courses(keyword=keyword, page_size=32)
            assert matches.total == len(expected)
            assert {item.course_id for item in matches.items} == expected


def test_full_seed_keeps_existing_lessons_and_other_progress(
    database: sessionmaker[Session],
) -> None:
    seed.seed()
    with database() as session:
        session.connection().exec_driver_sql("PRAGMA foreign_keys=ON")
        video_id = seed.build_videos()[0].video_id
        session.get(Video, video_id).content_md = "已修订的内容"
        session.add(
            StudentVideoProgress(
                student_id="other",
                video_id=video_id,
                chapter_id=seed.CHAPTER_ID,
                completed_at=seed.cn_now_naive(),
            )
        )
        session.commit()
    seed.seed()
    with database() as session:
        assert session.get(Video, video_id).content_md == "已修订的内容"
        assert session.query(StudentVideoProgress).filter_by(student_id="other").count() == 1
        assert (
            session.query(StudentVideoProgress).filter_by(student_id=seed.STUDENT_ID).count() == 3
        )


def test_reimport_preserves_disabled_student_and_cancelled_purchase(
    database: sessionmaker[Session],
) -> None:
    seed.seed()
    with database() as session:
        student = session.query(Student).one()
        student.password_hash = "changed-hash"
        student.status = "disabled"
        purchase = session.query(StudentCoursePurchase).one()
        purchase.status = "cancelled"
        purchase.cancelled_at = seed.cn_now_naive()
        session.commit()
    seed.seed()
    with database() as session:
        student = session.query(Student).one()
        assert student.password_hash == "changed-hash" and student.status == "disabled"
        purchase = session.query(StudentCoursePurchase).one()
        assert purchase.status == "cancelled" and purchase.cancelled_at is not None
