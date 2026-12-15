"""本地学习数据仓储（学习表只读 + 观看进度读写 + 购课口径查询）。

「我的课程」与「个人中心」的所有数字都来自本地表：
- `student_course_purchase`：哪些课是**已购**的（「我的课程」口径，决策 D-20）；
- `student_video_progress`：哪些视频学完了、什么时候学完的，
  以及（2026-12-14 起）假视频的观看进度三列；
- `video` / `course` / `chapter`：课程与课时；
- `practice_session` / `practice_answer`：练习次数与判分结果。

口径说明（写在这里，避免以后有人「补」出假数据）：
1. 「我的课程」= 该学员在 `student_course_purchase` 里 `status = active` 的课程
   （决策 D-20 自助购课）；退课后立即从列表消失，学习记录与进度**不受影响**。
   学情分析（组员 4）的「已购课程数」仍是学习记录口径，两处差异见 docs/决策记录.md D-20；
2. 学习时长 = 已完成视频的时长之和，按**中国自然日**切分今日 / 本周 / 本月 / 本季度；
3. 学习进度 = 已完成视频数 / 该课视频总数（没有视频时为 0）；
4. 排名类指标需要多学员横向比较，本地只有演示数据 → 不返回，页面显示「暂无排名」。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from contexts.platform.domain.models import (
    LearningSnapshot,
    LessonNote,
    LessonNoteSummary,
    MyCourseCard,
    MyCoursePage,
    PracticeRecord,
    VideoProgress,
)
from contexts.platform.domain.watch_rules import is_completed
from shared.common.enums import PurchaseStatus
from shared.common.util.date_util import cn_now_naive, to_cn, utc_now_naive
from shared.infrastructure.db.models import Chapter as ChapterModel
from shared.infrastructure.db.models import Course as CourseModel
from shared.infrastructure.db.models import PracticeAnswer as PracticeAnswerModel
from shared.infrastructure.db.models import PracticeQuestion as PracticeQuestionModel
from shared.infrastructure.db.models import PracticeSession as PracticeSessionModel
from shared.infrastructure.db.models import StudentCoursePurchase as PurchaseModel
from shared.infrastructure.db.models import StudentLessonNote as NoteModel
from shared.infrastructure.db.models import StudentVideoProgress as ProgressModel
from shared.infrastructure.db.models import Video as VideoModel


def _quarter_start(moment: date) -> date:
    """自然季度起点（Q1 从 1 月 1 日起）。"""
    first_month = 3 * ((moment.month - 1) // 3) + 1
    return date(moment.year, first_month, 1)


def _in_period(moment: datetime, *, today: date) -> tuple[bool, bool, bool, bool]:
    """一个时间点是否落在今日 / 本周 / 本月 / 本季度内（全部按中国自然日）。"""
    local = to_cn(moment).date()
    week_start = today - timedelta(days=today.weekday())
    return (
        local == today,
        week_start <= local <= today,
        local.year == today.year and local.month == today.month,
        _quarter_start(local) <= local <= today,
    )


class SqlLearningRepository:
    """`LearningRepositoryPort` 的本地表实现。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    # ------------------------------------------------------------------ 我的课程

    def list_my_courses(
        self,
        *,
        student_id: str,
        keyword: str | None = None,
        page: int = 1,
        page_size: int = 8,
    ) -> MyCoursePage:
        """该学员**已购**的课程（决策 D-20），带学习进度。"""
        course_ids = self._purchased_course_ids(student_id)
        if not course_ids:
            return MyCoursePage(items=(), total=0, page=page, page_size=page_size)

        statement = select(CourseModel).where(CourseModel.course_id.in_(course_ids))
        if keyword:
            statement = statement.where(
                or_(
                    CourseModel.title.contains(keyword, autoescape=True),
                    CourseModel.description.contains(keyword, autoescape=True),
                )
            )

        total = int(
            self._session.execute(select(func.count()).select_from(statement.subquery())).scalar_one()
        )
        rows = (
            self._session.execute(
                statement.order_by(CourseModel.course_id)
                .limit(page_size)
                .offset((page - 1) * page_size)
            )
            .scalars()
            .all()
        )

        items = self.course_cards(student_id, rows)
        return MyCoursePage(items=items, total=total, page=page, page_size=page_size)

    def course_cards(
        self, student_id: str, rows: list[CourseModel]
    ) -> tuple[MyCourseCard, ...]:
        """复用整页聚合，购课与会员列表使用相同的进度、时长和章节口径。"""
        page_ids = [row.course_id for row in rows]
        progress = self._progress_by_course(student_id, page_ids)
        chapter_counts = self._chapter_counts(page_ids)
        # 快照课程缺时长时保留未知。仅本地课程按课时汇总，整页共用一次查询。
        durations = self._video_totals([row.course_id for row in rows if row.lesson_num is None])
        return tuple(
            self._build_card(row, progress, chapter_counts, durations) for row in rows
        )

    def _purchased_course_ids(self, student_id: str) -> list[str]:
        """该学员**已购**的课程 id（`status = active`，去重、排序）——决策 D-20 口径。"""
        rows = self._session.execute(
            select(PurchaseModel.course_id).where(
                PurchaseModel.student_id == student_id,
                PurchaseModel.status == PurchaseStatus.ACTIVE,
            )
        ).scalars()
        return sorted(set(rows))

    def _studied_course_ids(self, student_id: str) -> list[str]:
        """该学员有学习记录的课程 id（去重、排序）——学情汇总口径，与「已购」不同。"""
        rows = self._session.execute(
            select(VideoModel.course_id)
            .join(ProgressModel, ProgressModel.video_id == VideoModel.video_id)
            .where(ProgressModel.student_id == student_id)
            .distinct()
        ).scalars()
        return sorted(set(rows))

    def _progress_by_course(
        self, student_id: str, course_ids: list[str]
    ) -> dict[str, tuple[int, int, datetime | None]]:
        """每门课 -> (视频数, 已完成视频数, 最近一次完成时间)。"""
        if not course_ids:
            return {}
        rows = self._session.execute(
            select(
                VideoModel.course_id,
                func.count(VideoModel.video_id),
                func.sum(
                    case(
                        (
                            and_(
                                ProgressModel.id.is_not(None),
                                ProgressModel.completed_at.is_not(None),
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                func.max(ProgressModel.completed_at),
            )
            .outerjoin(
                ProgressModel,
                and_(
                    ProgressModel.video_id == VideoModel.video_id,
                    ProgressModel.student_id == student_id,
                ),
            )
            .where(VideoModel.course_id.in_(course_ids))
            .group_by(VideoModel.course_id)
        ).all()
        return {
            course_id: (int(total), int(done or 0), last_at)
            for course_id, total, done, last_at in rows
        }

    def _chapter_counts(self, course_ids: list[str]) -> dict[str, int]:
        if not course_ids:
            return {}
        rows = self._session.execute(
            select(ChapterModel.course_id, func.count(ChapterModel.chapter_id))
            .where(ChapterModel.course_id.in_(course_ids))
            .group_by(ChapterModel.course_id)
        ).all()
        return {course_id: int(count) for course_id, count in rows}

    def _video_totals(self, course_ids: list[str]) -> dict[str, int]:
        """每门课的视频总时长（秒）。"""
        if not course_ids:
            return {}
        rows = self._session.execute(
            select(
                VideoModel.course_id,
                func.coalesce(func.sum(VideoModel.duration_seconds), 0),
            )
            .where(VideoModel.course_id.in_(course_ids))
            .group_by(VideoModel.course_id)
        ).all()
        return {course_id: int(total) for course_id, total in rows}

    def _build_card(
        self,
        row: CourseModel,
        progress: dict[str, tuple[int, int, datetime | None]],
        chapter_counts: dict[str, int],
        durations: dict[str, int],
    ) -> MyCourseCard:
        """把课程行折算成「我的课程」卡片（进度按视频数算）。"""
        video_count, completed_count, last_learned = progress.get(row.course_id, (0, 0, None))
        percent = round(completed_count * 100 / video_count) if video_count else 0
        return MyCourseCard(
            course_id=row.course_id,
            title=row.title,
            cover_url=row.cover_url,
            description=row.description,
            subject_level1=row.subject_level1,
            subject_level2=row.subject_level2,
            lesson_num=row.lesson_num if row.lesson_num is not None else video_count,
            duration_seconds=(
                row.duration_seconds
                if row.duration_seconds is not None
                else durations.get(row.course_id)
            ),
            chapter_count=chapter_counts.get(row.course_id, 0),
            video_count=video_count,
            completed_video_count=completed_count,
            progress_percent=percent,
            last_learned_at=last_learned,
        )

    # ------------------------------------------------------------------ 练习 / 考试记录

    def list_practice_records(
        self,
        *,
        student_id: str,
        session_type: str | None = None,
    ) -> tuple[PracticeRecord, ...]:
        """练习 / 考试记录：只列**已提交**的，按提交时间倒序（契约 §2.10）。

        口径与契约一致：进行中的会话不出现（未交卷不算成绩）；
        题数 / 正确数从 `practice_question` / `practice_answer` 现场统计。
        """
        statement = select(PracticeSessionModel).where(
            PracticeSessionModel.student_id == student_id,
            PracticeSessionModel.status == "submitted",
        )
        if session_type:
            statement = statement.where(PracticeSessionModel.session_type == session_type)
        rows = (
            self._session.execute(
                statement.order_by(
                    PracticeSessionModel.submitted_at.desc(),
                    PracticeSessionModel.practice_id,
                )
            )
            .scalars()
            .all()
        )
        if not rows:
            return ()

        counts = self._record_counts([row.practice_id for row in rows])
        return tuple(
            PracticeRecord(
                practice_id=row.practice_id,
                session_type=str(row.session_type),
                status=str(row.status),
                course_title=row.course_title,
                started_at=row.started_at,
                submitted_at=row.submitted_at,
                total_score=float(row.total_score) if row.total_score is not None else None,
                full_score=float(row.full_score) if row.full_score is not None else None,
                correct_count=counts[row.practice_id][0],
                question_count=counts[row.practice_id][1],
            )
            for row in rows
        )

    def _record_counts(self, practice_ids: list[str]) -> dict[str, tuple[int, int]]:
        """每个会话的 (答对题数, 总题数)。"""
        if not practice_ids:
            return {}
        question_rows = self._session.execute(
            select(
                PracticeQuestionModel.practice_id,
                func.count(PracticeQuestionModel.question_id),
            )
            .where(PracticeQuestionModel.practice_id.in_(practice_ids))
            .group_by(PracticeQuestionModel.practice_id)
        ).all()
        answer_rows = self._session.execute(
            select(
                PracticeAnswerModel.practice_id,
                func.coalesce(
                    func.sum(
                        case((PracticeAnswerModel.is_correct.is_(True), 1), else_=0)  # noqa: E712
                    ),
                    0,
                ),
            )
            .where(PracticeAnswerModel.practice_id.in_(practice_ids))
            .group_by(PracticeAnswerModel.practice_id)
        ).all()
        totals = {practice_id: int(count) for practice_id, count in question_rows}
        corrects = {practice_id: int(count) for practice_id, count in answer_rows}
        return {
            practice_id: (corrects.get(practice_id, 0), totals.get(practice_id, 0))
            for practice_id in practice_ids
        }

    # ------------------------------------------------------------------ 学习汇总

    def get_learning_snapshot(self, *, student_id: str) -> LearningSnapshot:
        today = to_cn(utc_now_naive()).date()

        completed_videos = self._completed_videos(student_id)
        day_seconds = week_seconds = month_seconds = quarter_seconds = 0
        for seconds, completed_at in completed_videos:
            in_day, in_week, in_month, in_quarter = _in_period(completed_at, today=today)
            if in_day:
                day_seconds += seconds
            if in_week:
                week_seconds += seconds
            if in_month:
                month_seconds += seconds
            if in_quarter:
                quarter_seconds += seconds

        course_ids = self._studied_course_ids(student_id)
        progress = self._progress_by_course(student_id, course_ids)
        total_video_count = sum(total for total, _, _ in progress.values())
        completed_video_count = sum(done for _, done, _ in progress.values())
        completed_course_count = sum(
            1 for total, done, _ in progress.values() if total > 0 and done >= total
        )

        # 与出题额度一致，排除曾经生成失败留下的空卷，保留旧版只有作答的记录。
        has_question = (
            select(PracticeQuestionModel.question_id)
            .where(PracticeQuestionModel.practice_id == PracticeSessionModel.practice_id)
            .exists()
        )
        has_answer = (
            select(PracticeAnswerModel.answer_id)
            .where(PracticeAnswerModel.practice_id == PracticeSessionModel.practice_id)
            .exists()
        )
        practice_count = int(
            self._session.execute(
                select(func.count(PracticeSessionModel.practice_id)).where(
                    PracticeSessionModel.student_id == student_id,
                    or_(has_question, has_answer),
                )
            ).scalar_one()
        )
        graded_count, correct_count = self._answer_counts(student_id)
        last_active = self._last_active_at(student_id, completed_videos)

        return LearningSnapshot(
            learning_course_count=len(course_ids),
            completed_course_count=completed_course_count,
            total_video_count=total_video_count,
            completed_video_count=completed_video_count,
            total_study_seconds=sum(seconds for seconds, _ in completed_videos),
            day_study_seconds=day_seconds,
            week_study_seconds=week_seconds,
            month_study_seconds=month_seconds,
            quarter_study_seconds=quarter_seconds,
            practice_count=practice_count,
            graded_answer_count=graded_count,
            correct_answer_count=correct_count,
            last_active_at=last_active,
        )

    def _completed_videos(self, student_id: str) -> list[tuple[int, datetime]]:
        """已完成视频 -> (时长秒, 完成时间)。"""
        rows = self._session.execute(
            select(VideoModel.duration_seconds, ProgressModel.completed_at)
            .join(ProgressModel, ProgressModel.video_id == VideoModel.video_id)
            .where(
                ProgressModel.student_id == student_id,
                ProgressModel.completed_at.is_not(None),
            )
        ).all()
        return [(int(seconds or 0), completed_at) for seconds, completed_at in rows]

    def _answer_counts(self, student_id: str) -> tuple[int, int]:
        """(已判分题数, 判为正确的题数)。"""
        row = self._session.execute(
            select(
                func.count(PracticeAnswerModel.answer_id),
                func.coalesce(
                    func.sum(
                        case((PracticeAnswerModel.is_correct.is_(True), 1), else_=0)  # noqa: E712
                    ),
                    0,
                ),
            ).where(
                PracticeAnswerModel.student_id == student_id,
                PracticeAnswerModel.is_correct.is_not(None),
            )
        ).one()
        return int(row[0]), int(row[1])

    def _last_active_at(
        self, student_id: str, completed_videos: list[tuple[int, datetime]]
    ) -> datetime | None:
        """最近活跃时间 = 最近一次完成视频 与 最近一次作答 的较晚者。"""
        candidates = [completed_at for _, completed_at in completed_videos]
        answered = self._session.execute(
            select(func.max(PracticeAnswerModel.answered_at)).where(
                PracticeAnswerModel.student_id == student_id
            )
        ).scalar_one()
        if answered is not None:
            candidates.append(answered)
        return max(candidates) if candidates else None

    # -------------------------------------------------------------- 观看进度

    def _progress_row(self, *, student_id: str, video_id: str) -> ProgressModel | None:
        return self._session.execute(
            select(ProgressModel).where(
                ProgressModel.student_id == student_id,
                ProgressModel.video_id == video_id,
            )
        ).scalar_one_or_none()

    def _to_progress(self, row: ProgressModel) -> VideoProgress:
        return VideoProgress(
            video_id=row.video_id,
            position_seconds=row.last_position_seconds,
            total_watch_seconds=int(row.total_watch_seconds or 0),
            last_watched_at=row.last_watched_at,
            completed_at=row.completed_at,
        )

    def course_id_of_video(self, video_id: str) -> str | None:
        row = self._session.get(VideoModel, video_id)
        return row.course_id if row is not None else None

    # ---------------------------------------------------------------- 课时笔记（决策 D-24）

    def get_lesson_note(self, *, student_id: str, video_id: str) -> LessonNote | None:
        row = self._session.execute(
            select(NoteModel).where(
                NoteModel.student_id == student_id,
                NoteModel.video_id == video_id,
            )
        ).scalar_one_or_none()
        return self._to_note(row)

    def save_lesson_note(
        self, *, student_id: str, video_id: str, content_md: str
    ) -> LessonNote | None:
        """upsert（每小节一条）；空串清空（落 NULL）；视频不存在返回 None。"""
        video = self._session.get(VideoModel, video_id)
        if video is None:
            return None
        cleaned = (content_md or "").strip()
        row = self._session.execute(
            select(NoteModel).where(
                NoteModel.student_id == student_id,
                NoteModel.video_id == video_id,
            )
        ).scalar_one_or_none()
        now = cn_now_naive()
        if row is None:
            row = NoteModel(
                student_id=student_id,
                video_id=video_id,
                chapter_id=video.chapter_id,
                content_md=cleaned or None,
                created_at=now,
                updated_at=now,
            )
            self._session.add(row)
        else:
            row.chapter_id = video.chapter_id  # 跟随视频当前归属，防目录调整后错挂
            row.content_md = cleaned or None
            row.updated_at = now
        self._session.commit()
        return self._to_note(row)

    def list_lesson_notes(self, *, student_id: str) -> tuple[LessonNoteSummary, ...]:
        rows = self._session.execute(
            select(NoteModel, VideoModel, ChapterModel, CourseModel)
            .join(VideoModel, VideoModel.video_id == NoteModel.video_id)
            .join(ChapterModel, ChapterModel.chapter_id == VideoModel.chapter_id)
            .join(CourseModel, CourseModel.course_id == VideoModel.course_id)
            .where(
                NoteModel.student_id == student_id,
                NoteModel.content_md.is_not(None),
                NoteModel.content_md != "",
            )
            .order_by(NoteModel.updated_at.desc())
        ).all()
        return tuple(
            LessonNoteSummary(
                video_id=video.video_id,
                video_title=video.title,
                chapter_id=video.chapter_id,
                chapter_title=chapter.title,
                course_id=video.course_id,
                course_title=course.title,
                content_md=note.content_md or "",
                updated_at=note.updated_at,
            )
            for note, video, chapter, course in rows
        )

    def _to_note(self, row: NoteModel | None) -> LessonNote | None:
        if row is None:
            return None
        return LessonNote(
            video_id=row.video_id,
            chapter_id=row.chapter_id,
            content_md=row.content_md,
            updated_at=row.updated_at,
        )

    def list_video_progress(
        self, *, student_id: str, course_id: str
    ) -> dict[str, VideoProgress]:
        rows = self._session.execute(
            select(ProgressModel)
            .join(VideoModel, VideoModel.video_id == ProgressModel.video_id)
            .where(
                ProgressModel.student_id == student_id,
                VideoModel.course_id == course_id,
            )
        ).scalars()
        return {row.video_id: self._to_progress(row) for row in rows}

    def save_video_progress(
        self,
        *,
        student_id: str,
        video_id: str,
        position_seconds: int,
        watched_delta_seconds: int = 0,
        completed: bool = False,
    ) -> VideoProgress | None:
        """上报观看进度（幂等 upsert，写后自行 commit，口径见端口 docstring）。"""
        video = self._session.get(VideoModel, video_id)
        if video is None:
            return None

        duration_seconds = max(0, int(video.duration_seconds or 0))
        position = min(max(0, int(position_seconds)), duration_seconds)
        delta = max(0, int(watched_delta_seconds))
        now = cn_now_naive()
        # 位置视同看完：四舍五入后 ≥80%，与出题门槛同尺（D-23）；显式 completed 仍直接算
        should_complete = completed or is_completed(position, duration_seconds)

        row = self._progress_row(student_id=student_id, video_id=video_id)
        if row is None:
            row = ProgressModel(
                student_id=student_id,
                video_id=video_id,
                chapter_id=video.chapter_id,
                completed_at=now if should_complete else None,
                last_position_seconds=position,
                total_watch_seconds=delta,
                last_watched_at=now,
            )
            self._session.add(row)
            self._session.flush()
            self._session.commit()
            return self._to_progress(row)

        if should_complete and row.completed_at is None:
            row.completed_at = now  # 只在首次补完成时间，不回退
        row.last_position_seconds = position
        row.total_watch_seconds = int(row.total_watch_seconds or 0) + delta
        row.last_watched_at = now
        self._session.commit()
        return self._to_progress(row)


__all__ = ["SqlLearningRepository"]
