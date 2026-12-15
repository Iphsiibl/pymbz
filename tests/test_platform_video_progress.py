"""假视频观看进度单测（2026-12-14 组长批准）。

覆盖四层：
- infrastructure：进度上报仓储（upsert、自动完成、时长截断、未知视频、按课列表）；
- application：用例（未购课 404 / 未知视频 404 / 目录分组与进度合并）；
- domain：出题资格口径（观看 ≥ 80% 才可考）；
- interface：两个接口的鉴权、契约字段与错误码（70007 / 70009）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.handlers import register_exception_handlers
from contexts.platform.application.service import (
    ListCourseVideosUseCase,
    SaveVideoProgressUseCase,
)
from contexts.platform.domain.models import (
    CourseKnowledge,
    CoursePurchase,
    KnowledgePoint,
    VideoProgress,
)
from contexts.platform.infrastructure.learning_repository import SqlLearningRepository
from contexts.platform.domain.watch_rules import (
    EXAM_WATCH_THRESHOLD,
    is_completed,
    is_exam_ready,
    watched_percent,
)
from contexts.platform.interface.routes import auth_router, me_router
from contexts.platform.interface.dependencies import (
    get_list_course_videos_use_case,
    get_save_video_progress_use_case,
)
from shared.common.enums import PurchaseStatus
from shared.common.exception.codes import ErrorCode
from shared.common.exception.exceptions import NotFoundError
from shared.common.util.date_util import cn_now_naive
from shared.infrastructure.auth.passwords import hash_password
from shared.infrastructure.db import get_session
from shared.infrastructure.db.models import (
    Chapter,
    Course,
    Student,
    StudentCoursePurchase,
    StudentVideoProgress,
    Video,
)

STUDENT_ID = "stu_1001"
DEMO_MOBILE = "13800000000"
DEMO_PASSWORD = "stu123"
DEMO_PASSWORD_HASH = hash_password(DEMO_PASSWORD)


@dataclass
class Api:
    client: TestClient
    app: FastAPI
    session: Session
    token: str


def _seed(session: Session) -> None:
    session.add_all(
        [
            Course(course_id="course_001", title="机器学习入门", listed=False),
            Chapter(
                chapter_id="chap_001", course_id="course_001", title="第 1 章 机器学习基础"
            ),
            Video(
                video_id="vid_01",
                chapter_id="chap_001",
                course_id="course_001",
                title="1.1 机器学习概述与监督学习",
                duration_seconds=1500,
            ),
            Video(
                video_id="vid_02",
                chapter_id="chap_001",
                course_id="course_001",
                title="1.2 过拟合与正则化",
                duration_seconds=1800,
            ),
            Student(
                student_id=STUDENT_ID,
                mobile=DEMO_MOBILE,
                password_hash=DEMO_PASSWORD_HASH,
                role="student",
                status="active",
                login_times=0,
            ),
        ]
    )
    session.commit()


# ------------------------------------------------------------------ infrastructure


@pytest.fixture
def repo(session: Session) -> SqlLearningRepository:
    _seed(session)
    return SqlLearningRepository(session)


def test_save_creates_row_and_auto_completes_at_duration(repo) -> None:
    outcome = repo.save_video_progress(
        student_id=STUDENT_ID,
        video_id="vid_01",
        position_seconds=1500,  # == 时长 → 视同看完
        watched_delta_seconds=1500,
    )

    assert outcome is not None
    assert outcome.completed is True
    assert outcome.position_seconds == 1500
    assert outcome.total_watch_seconds == 1500
    assert outcome.completed_at is not None
    assert outcome.last_watched_at is not None


def test_save_second_time_accumulates_and_keeps_first_completed_at(
    repo, session: Session
) -> None:
    first = repo.save_video_progress(
        student_id=STUDENT_ID, video_id="vid_01", position_seconds=300, watched_delta_seconds=300
    )
    second = repo.save_video_progress(
        student_id=STUDENT_ID,
        video_id="vid_01",
        position_seconds=600,
        watched_delta_seconds=400,
    )

    assert second.total_watch_seconds == 700  # 去重累加
    assert second.position_seconds == 600
    assert second.completed_at is None  # 未到时长、未显式标记
    assert second.last_watched_at >= first.last_watched_at
    row = session.query(StudentVideoProgress).one()
    assert row.chapter_id == "chap_001"  # 章节冗余列随视频落库


def test_save_position_is_clamped_to_duration(repo) -> None:
    outcome = repo.save_video_progress(
        student_id=STUDENT_ID,
        video_id="vid_01",
        position_seconds=99999,  # 远超 25 分钟
        watched_delta_seconds=-5,  # 非法增量被强制归零
    )

    assert outcome is not None
    assert outcome.position_seconds == 1500
    assert outcome.total_watch_seconds == 0


def test_save_auto_completes_at_watch_threshold(repo) -> None:
    """位置达到出题门槛（四舍五入 ≥80%）即落 completed_at，不用等播完（D-23）。"""
    below = repo.save_video_progress(
        student_id=STUDENT_ID,
        video_id="vid_01",
        position_seconds=1192,  # 1192/1500 = 79.47% → 未完成
        watched_delta_seconds=100,
    )
    assert below is not None
    assert below.completed_at is None

    above = repo.save_video_progress(
        student_id=STUDENT_ID,
        video_id="vid_01",
        position_seconds=1193,  # 1193/1500 = 79.53% → 四舍五入 80% → 视同看完
        watched_delta_seconds=1,
    )
    assert above is not None
    assert above.completed_at is not None
    assert above.completed is True
    assert above.position_seconds == 1193


def test_save_explicit_completed_marks_without_duration(repo) -> None:
    outcome = repo.save_video_progress(
        student_id=STUDENT_ID,
        video_id="vid_01",
        position_seconds=120,
        completed=True,
    )

    assert outcome is not None
    assert outcome.completed is True
    assert outcome.position_seconds == 120


def test_save_unknown_video_returns_none(repo) -> None:
    assert (
        repo.save_video_progress(
            student_id=STUDENT_ID, video_id="vid_404", position_seconds=10
        )
        is None
    )


def test_list_video_progress_indexes_by_video(repo) -> None:
    repo.save_video_progress(student_id=STUDENT_ID, video_id="vid_01", position_seconds=100)
    repo.save_video_progress(student_id=STUDENT_ID, video_id="vid_02", position_seconds=200)

    progress_map = repo.list_video_progress(student_id=STUDENT_ID, course_id="course_001")

    assert set(progress_map) == {"vid_01", "vid_02"}
    assert progress_map["vid_02"].position_seconds == 200
    assert repo.list_video_progress(student_id=STUDENT_ID, course_id="course_404") == {}


# ------------------------------------------------------------------ domain 口径


def test_watched_percent_counts_position_and_completion() -> None:
    """观看百分比：看完按 100%，否则按播放位置 / 时长。"""
    assert watched_percent(None, 3600) == 0
    assert watched_percent(VideoProgress(video_id="v", position_seconds=1800), 3600) == 50
    assert watched_percent(VideoProgress(video_id="v", position_seconds=3599), 3600) == 100
    # 超过时长（脏数据）夹到 100
    assert watched_percent(VideoProgress(video_id="v", position_seconds=99999), 3600) == 100
    # 时长未知：算不出比例 → 0
    assert watched_percent(VideoProgress(video_id="v", position_seconds=600), 0) == 0
    # 看完就算 100（不看位置）
    completed = VideoProgress(
        video_id="v", position_seconds=None, completed_at=datetime(2026, 12, 14, 20, 0)
    )
    assert watched_percent(completed, 3600) == 100


def test_exam_ready_threshold_is_eighty_percent() -> None:
    """视频没看到 80% 就不给对应章节出题和考试。

    百分比**四舍五入后**再和门槛比：界面显示「80%」就必须能考，
    否则用户看到 80% 却被拦下会自相矛盾（79.8% 显示为 80% 即可考）。
    """
    assert EXAM_WATCH_THRESHOLD == 80
    assert is_exam_ready(VideoProgress(video_id="v", position_seconds=2800), 3600) is False  # 78%
    assert is_exam_ready(VideoProgress(video_id="v", position_seconds=2880), 3600) is True  # 80%
    assert is_exam_ready(VideoProgress(video_id="v", position_seconds=3000), 3600) is True
    assert is_exam_ready(None, 3600) is False
    completed = VideoProgress(
        video_id="v", position_seconds=None, completed_at=datetime(2026, 12, 14, 20, 0)
    )
    assert is_exam_ready(completed, 3600) is True


def test_completion_threshold_matches_exam_threshold() -> None:
    """看完口径与出题门槛同尺：播放位置四舍五入后 ≥80% 即视同看完（D-23）。"""
    assert is_completed(None, 3600) is False  # 没有位置不算
    assert is_completed(600, 0) is False  # 时长未知不算（只认显式 completed）
    assert is_completed(2860, 3600) is False  # 79.44% → 未完成
    assert is_completed(2870, 3600) is True  # 79.72% → 四舍五入 80% → 看完
    assert is_completed(2880, 3600) is True  # 恰好 80%
    assert is_completed(3600, 3600) is True  # 播到结尾仍是看完


# ------------------------------------------------------------------ application


class FakeCatalog:
    """复用目录结构：章节标题与课程一致（播放页渲染用）。"""

    def list_knowledge_points(self, *, course_id: str) -> CourseKnowledge:
        return CourseKnowledge(
            course_id="course_001",
            course_title="机器学习入门",
            lesson_num=2,
            items=(
                KnowledgePoint(
                    video_id="vid_01",
                    title="1.1 机器学习概述与监督学习",
                    duration_seconds=1500,
                    summary="监督学习与无监督学习的区别",
                    chapter_id="chap_001",
                    chapter_title="第 1 章 机器学习基础",
                ),
                KnowledgePoint(
                    video_id="vid_02",
                    title="1.2 过拟合与正则化",
                    duration_seconds=1800,
                    chapter_id="chap_001",
                    chapter_title="第 1 章 机器学习基础",
                ),
            ),
        )


class FakeMultiChapterCatalog:
    """多章节课程：每章一节课时（假视频按章渲染，标题与章节一致）。"""

    def list_knowledge_points(self, *, course_id: str) -> CourseKnowledge:
        return CourseKnowledge(
            course_id="course_multi",
            course_title="多章节课程",
            lesson_num=2,
            items=(
                KnowledgePoint(
                    video_id="mv_01",
                    title="第 1 章 入门",
                    duration_seconds=600,
                    summary="入门摘要",
                    chapter_id="mchap_01",
                    chapter_title="第 1 章 入门",
                ),
                KnowledgePoint(
                    video_id="mv_02",
                    title="第 2 章 进阶",
                    duration_seconds=900,
                    summary="进阶摘要",
                    chapter_id="mchap_02",
                    chapter_title="第 2 章 进阶",
                ),
            ),
        )


@dataclass
class FakeLearning:
    progress: dict = field(default_factory=dict)

    def list_video_progress(self, *, student_id: str, course_id: str):
        return dict(self.progress)

    def save_video_progress(self, *, student_id, video_id, position_seconds, watched_delta_seconds=0, completed=False):
        outcome = VideoProgress(
            video_id=video_id,
            position_seconds=position_seconds,
            total_watch_seconds=watched_delta_seconds,
        )
        self.progress[video_id] = outcome
        return outcome

    def course_id_of_video(self, video_id: str):
        return "course_001" if video_id in {"vid_01", "vid_02"} else None


@dataclass
class FakePurchases:
    purchased: bool = True

    def get_purchase(self, *, student_id: str, course_id: str):
        if not self.purchased:
            return None
        return CoursePurchase(
            course_id=course_id,
            status="active",
            purchased_at=None,
            cancelled_at=None,
        )


def test_list_course_videos_groups_by_chapter_and_merges_progress() -> None:
    use_case = ListCourseVideosUseCase(
        catalog=FakeCatalog(),
        learning=FakeLearning(
            progress={"vid_01": VideoProgress(video_id="vid_01", position_seconds=300)}
        ),
        purchases=FakePurchases(purchased=True),
    )
    outline = use_case.execute(student_id=STUDENT_ID, course_id="course_001").to_api()

    assert outline["courseTitle"] == "机器学习入门"
    assert len(outline["chapters"]) == 1
    chapter = outline["chapters"][0]
    assert chapter["chapterTitle"] == "第 1 章 机器学习基础"
    assert chapter["videos"][0]["progress"]["positionSeconds"] == 300
    assert chapter["videos"][1]["progress"] is None


def test_list_course_videos_requires_active_purchase() -> None:
    use_case = ListCourseVideosUseCase(
        catalog=FakeCatalog(),
        learning=FakeLearning(),
        purchases=FakePurchases(purchased=False),
    )
    with pytest.raises(NotFoundError):
        use_case.execute(student_id=STUDENT_ID, course_id="course_001")


def test_multi_chapter_course_gives_one_fake_video_per_chapter() -> None:
    """多章节课程：每章一节课，假视频标题与章节标题一致（播放页按章渲染）。"""
    use_case = ListCourseVideosUseCase(
        catalog=FakeMultiChapterCatalog(),
        learning=FakeLearning(),
        purchases=FakePurchases(purchased=True),
    )
    outline = use_case.execute(student_id=STUDENT_ID, course_id="course_multi").to_api()

    assert outline["courseTitle"] == "多章节课程"
    assert [chapter["chapterTitle"] for chapter in outline["chapters"]] == [
        "第 1 章 入门",
        "第 2 章 进阶",
    ]
    # 每章恰好一节课，标题与章节名相符
    for chapter in outline["chapters"]:
        assert len(chapter["videos"]) == 1
        assert chapter["videos"][0]["title"] == chapter["chapterTitle"]


def test_course_video_item_carries_summary_and_completion_flag() -> None:
    """章节考试按 `progress.completed` 只考看完的视频（契约 §2.22 / `:783`）。

    因此视频项必须同时给出：出题要用的 `summary`，以及「是否看完」的便捷字段。
    """
    use_case = ListCourseVideosUseCase(
        catalog=FakeCatalog(),
        learning=FakeLearning(
            progress={
                "vid_01": VideoProgress(
                    video_id="vid_01",
                    position_seconds=1500,
                    completed_at=datetime(2026, 12, 14, 20, 0),
                )
            }
        ),
        purchases=FakePurchases(purchased=True),
    )
    videos = use_case.execute(student_id=STUDENT_ID, course_id="course_001").to_api()[
        "chapters"
    ][0]["videos"]

    assert videos[0]["summary"] == "监督学习与无监督学习的区别"
    assert videos[0]["progress"]["completed"] is True
    assert videos[0]["watchedPercent"] == 100
    assert videos[0]["examReady"] is True
    assert videos[1]["summary"] is None
    assert videos[1]["progress"] is None
    assert videos[1]["watchedPercent"] == 0
    assert videos[1]["examReady"] is False


def test_course_video_outline_marks_partially_watched_video_as_not_ready() -> None:
    """看了一半（50%）→ 不给出题和考试；前端据此提示「去观看」。"""
    use_case = ListCourseVideosUseCase(
        catalog=FakeCatalog(),
        learning=FakeLearning(
            progress={
                "vid_01": VideoProgress(video_id="vid_01", position_seconds=750),  # 1500s 的 50%
                "vid_02": VideoProgress(video_id="vid_02", position_seconds=1440),  # 1800s 的 80%
            }
        ),
        purchases=FakePurchases(purchased=True),
    )
    videos = use_case.execute(student_id=STUDENT_ID, course_id="course_001").to_api()[
        "chapters"
    ][0]["videos"]

    assert videos[0]["watchedPercent"] == 50
    assert videos[0]["examReady"] is False
    assert videos[1]["watchedPercent"] == 80
    assert videos[1]["examReady"] is True


def test_save_video_progress_requires_active_purchase() -> None:
    use_case = SaveVideoProgressUseCase(
        learning=FakeLearning(), purchases=FakePurchases(purchased=False)
    )
    with pytest.raises(NotFoundError):
        use_case.execute(
            student_id=STUDENT_ID,
            video_id="vid_01",
            position_seconds=10,
            watched_delta_seconds=10,
        )


def test_save_video_progress_unknown_video_is_404() -> None:
    use_case = SaveVideoProgressUseCase(
        learning=FakeLearning(), purchases=FakePurchases(purchased=True)
    )
    with pytest.raises(NotFoundError):
        use_case.execute(student_id=STUDENT_ID, video_id="vid_404", position_seconds=10)


# ------------------------------------------------------------------ interface


@pytest.fixture
def api(session: Session) -> Api:
    _seed(session)
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(auth_router, prefix="/api/v1/auth")
    app.include_router(me_router, prefix="/api/v1/me")
    app.dependency_overrides[get_session] = lambda: session

    login = TestClient(app).post(
        "/api/v1/auth/login", json={"mobile": DEMO_MOBILE, "password": DEMO_PASSWORD}
    )
    assert login.status_code == 200
    token = login.json()["data"]["token"]
    return Api(client=TestClient(app), app=app, session=session, token=token)


def _headers(api: Api) -> dict[str, str]:
    return {"Authorization": f"Bearer {api.token}"}


def test_course_videos_api_requires_purchase(session: Session, api: Api) -> None:
    response = api.client.get(
        "/api/v1/me/courses/course_001/videos", headers=_headers(api)
    )

    assert response.status_code == 404
    assert response.json()["code"] == 70007


def test_course_videos_api_returns_outline_with_progress(session: Session, api: Api) -> None:
    api.session.add(
        StudentCoursePurchase(
            student_id=STUDENT_ID,
            course_id="course_001",
            status=PurchaseStatus.ACTIVE,
            purchased_at=cn_now_naive(),
        )
    )
    api.session.commit()

    progress = api.client.post(
        "/api/v1/me/videos/vid_01/progress",
        json={"positionSeconds": 120, "watchedDeltaSeconds": 120},
        headers=_headers(api),
    )
    assert progress.status_code == 200
    body = progress.json()["data"]
    assert body["videoId"] == "vid_01"
    assert body["positionSeconds"] == 120
    assert body["totalWatchSeconds"] == 120
    assert body["completed"] is False

    listing = api.client.get(
        "/api/v1/me/courses/course_001/videos", headers=_headers(api)
    )
    assert listing.status_code == 200
    outline = listing.json()["data"]
    assert outline["courseTitle"] == "机器学习入门"
    video = outline["chapters"][0]["videos"][0]
    assert video["videoId"] == "vid_01"
    assert video["progress"]["positionSeconds"] == 120


def test_progress_api_auto_completes_at_duration(session: Session, api: Api) -> None:
    _grant_purchase(api.session)

    response = api.client.post(
        "/api/v1/me/videos/vid_01/progress",
        json={"positionSeconds": 1500},
        headers=_headers(api),
    )

    assert response.status_code == 200
    assert response.json()["data"]["completed"] is True
    assert response.json()["data"]["completedAt"] is not None


def test_progress_api_unknown_video_is_70009(session: Session, api: Api) -> None:
    _grant_purchase(api.session)

    response = api.client.post(
        "/api/v1/me/videos/vid_404/progress",
        json={"positionSeconds": 10},
        headers=_headers(api),
    )

    assert response.status_code == 404
    assert response.json()["code"] == 70009


def test_progress_api_without_purchase_is_70007(session: Session, api: Api) -> None:
    response = api.client.post(
        "/api/v1/me/videos/vid_01/progress",
        json={"positionSeconds": 10},
        headers=_headers(api),
    )

    assert response.status_code == 404
    assert response.json()["code"] == 70007


def test_progress_api_accepts_fractional_seconds(session: Session, api: Api) -> None:
    """播放器给的是小数秒（如 11.37）：取整后入库，不能整条上报被 422 拒掉。"""
    _grant_purchase(api.session)

    response = api.client.post(
        "/api/v1/me/videos/vid_01/progress",
        json={"positionSeconds": 11.37, "watchedDeltaSeconds": 1.6},
        headers=_headers(api),
    )

    assert response.status_code == 200
    body = response.json()["data"]
    assert body["positionSeconds"] == 11
    assert body["totalWatchSeconds"] == 2


def test_progress_api_requires_token(api: Api) -> None:
    response = api.client.post(
        "/api/v1/me/videos/vid_01/progress", json={"positionSeconds": 10}
    )

    assert response.status_code == 401


def _grant_purchase(session: Session) -> None:
    from shared.common.enums import PurchaseStatus
    from shared.common.util.date_util import cn_now_naive
    from shared.infrastructure.db.models import StudentCoursePurchase

    session.add(
        StudentCoursePurchase(
            student_id=STUDENT_ID,
            course_id="course_001",
            status=PurchaseStatus.ACTIVE,
            purchased_at=cn_now_naive(),
        )
    )
    session.commit()
