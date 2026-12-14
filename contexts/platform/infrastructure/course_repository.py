"""本地课程目录仓储（只读 `course` / `chapter` / `video`）。

决策 D-14：v1.0 不接上游课程系统，数据只读本地三张表；换上游时只换这一层。
条件（一级 / 二级分类、关键词）**下推到 SQL**，不在应用层过滤。

- 列表只返回 `course.listed = True` 的课程：联调用的 `course_001` 留在库里给学情 / 练习演示，
  但不出现在主页；
- 课时数与时长：上游快照课程用 `course.lesson_num` / `course.duration_seconds`；
  本地课程没有这两个字段时，**沿用**章节 / 视频聚合出来的结果（不编造）。
"""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from contexts.platform.domain.models import (
    PREFERRED_LEVEL1_ORDER,
    PREFERRED_LEVEL2_ORDER,
    CategoryNode,
    CourseCard,
    CourseKnowledge,
    CoursePage,
    KnowledgePoint,
)
from shared.infrastructure.db.models import Chapter as ChapterModel
from shared.infrastructure.db.models import Course as CourseModel
from shared.infrastructure.db.models import Video as VideoModel


def _duration_seconds(row: CourseModel, video_stats: dict[str, tuple[int, int]]) -> int | None:
    """课程时长（秒）。

    - 上游课程：直接用上游 `duration`。上游可能是 null（如 MYSQL技术）——如实返回 None，
      **不编造 0**。
    - 本地课程（没有上游时长）：有视频才回落到视频时长聚合；连视频都没有就是「未知」→ None。
    """
    if row.lesson_num is not None or row.duration_seconds is not None:
        return row.duration_seconds
    stat = video_stats.get(row.course_id)
    if stat is None:
        return None
    return stat[1]


class SqlCourseCatalog:
    """`CourseCatalogPort` 的本地表实现。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    # ------------------------------------------------------------------ 课程列表

    def list_courses(
        self,
        *,
        level1: str | None = None,
        level2: str | None = None,
        keyword: str | None = None,
        page: int = 1,
        page_size: int = 9,
        include_unlisted: bool = False,
    ) -> CoursePage:
        statement = select(CourseModel)
        if not include_unlisted:
            statement = statement.where(CourseModel.listed.is_(True))
        if level1:
            statement = statement.where(CourseModel.subject_level1 == level1)
        if level2:
            statement = statement.where(CourseModel.subject_level2 == level2)
        if keyword:
            statement = statement.where(
                or_(
                    CourseModel.title.contains(keyword, autoescape=True),
                    CourseModel.description.contains(keyword, autoescape=True),
                )
            )

        total = int(
            self._session.execute(
                select(func.count()).select_from(statement.subquery())
            ).scalar_one()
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
        return CoursePage(items=self._cards(rows), total=total, page=page, page_size=page_size)

    def _cards(self, rows: list[CourseModel] | tuple[CourseModel, ...]) -> tuple[CourseCard, ...]:
        """把课程行批量折算成卡片；聚合只查一次，避免逐行 N+1。"""
        chapter_counts, video_stats = self._aggregates([row.course_id for row in rows])
        return tuple(
            CourseCard(
                course_id=row.course_id,
                title=row.title,
                subject_level1=row.subject_level1,
                subject_level2=row.subject_level2,
                description=row.description,
                cover_url=row.cover_url,
                # 上游课程用上游的课时数；本地课程（没有上游字段）沿用视频条数
                lesson_num=row.lesson_num
                if row.lesson_num is not None
                else video_stats.get(row.course_id, (0, 0))[0],
                chapter_count=chapter_counts.get(row.course_id, 0),
                video_count=video_stats.get(row.course_id, (0, 0))[0],
                # 时长同理：上游优先，本地课程按视频时长聚合。
                # 上游课程的上游 duration 本身可能是 null（如 MYSQL技术）——如实返回 None，
                # **不编造 0**；只有本地课程才回落到视频聚合。
                duration_seconds=_duration_seconds(row, video_stats),
            )
            for row in rows
        )

    def list_all_listed_courses(self) -> tuple[CourseCard, ...]:
        rows = (
            self._session.execute(
                select(CourseModel)
                .where(CourseModel.listed.is_(True))
                .order_by(CourseModel.course_id)
            )
            .scalars()
            .all()
        )
        return self._cards(rows)

    def get_course(self, *, course_id: str, include_unlisted: bool = True) -> CourseCard | None:
        row = self._session.get(CourseModel, course_id)
        if row is None or (not include_unlisted and not row.listed):
            return None
        return self._cards([row])[0]

    def _aggregates(
        self, course_ids: list[str]
    ) -> tuple[dict[str, int], dict[str, tuple[int, int]]]:
        """章节数与（视频数, 总时长）——课程表没有这两列，从子表聚合推导。"""
        if not course_ids:
            return {}, {}

        chapter_rows = self._session.execute(
            select(ChapterModel.course_id, func.count(ChapterModel.chapter_id))
            .where(ChapterModel.course_id.in_(course_ids))
            .group_by(ChapterModel.course_id)
        ).all()
        chapter_counts = {course_id: int(count) for course_id, count in chapter_rows}

        video_rows = self._session.execute(
            select(
                VideoModel.course_id,
                func.count(VideoModel.video_id),
                func.coalesce(func.sum(VideoModel.duration_seconds), 0),
            )
            .where(VideoModel.course_id.in_(course_ids))
            .group_by(VideoModel.course_id)
        ).all()
        video_stats = {
            course_id: (int(count), int(total)) for course_id, count, total in video_rows
        }
        return chapter_counts, video_stats

    # ------------------------------------------------------------------ 知识点

    def list_knowledge_points(self, *, course_id: str) -> CourseKnowledge:
        """某门课下的知识点（= 该课的 `video` 列表）。

        课件正文 `content_md` **不外传**（决策 D-18 同源）：只给标题 / 时长 / 摘要，
        外加一个 `hasContent` 让页面能提前提示「这个视频没有讲解内容，出不了题」。
        """
        course = self._session.get(CourseModel, course_id)
        rows = self._session.execute(
            select(VideoModel, ChapterModel.title)
            .join(ChapterModel, ChapterModel.chapter_id == VideoModel.chapter_id, isouter=True)
            .where(VideoModel.course_id == course_id)
            .order_by(ChapterModel.sort_order, VideoModel.sort_order, VideoModel.video_id)
        ).all()
        items = tuple(
            KnowledgePoint(
                video_id=video.video_id,
                title=video.title,
                duration_seconds=int(video.duration_seconds or 0),
                summary=video.summary,
                chapter_id=video.chapter_id,
                chapter_title=chapter_title,
                has_content=bool(isinstance(video.content_md, str) and video.content_md.strip()),
            )
            for video, chapter_title in rows
        )
        return CourseKnowledge(
            course_id=course_id,
            course_title=course.title if course is not None else "",
            lesson_num=(
                course.lesson_num
                if course is not None and course.lesson_num is not None
                else len(items)
            ),
            items=items,
        )

    # ------------------------------------------------------------------ 分类导航

    def list_categories(self) -> tuple[CategoryNode, ...]:
        rows = self._session.execute(
            select(CourseModel.subject_level1, CourseModel.subject_level2)
            .where(
                CourseModel.listed.is_(True),
                CourseModel.subject_level1.is_not(None),
                CourseModel.subject_level2.is_not(None),
            )
            .order_by(CourseModel.course_id)
        ).all()

        buckets: dict[str, list[str]] = {}
        for level1, level2 in rows:
            children = buckets.setdefault(level1, [])
            if level2 not in children:
                children.append(level2)

        return tuple(
            CategoryNode(level1=level1, children=tuple(_ordered_level2(children)))
            for level1, children in ((key, buckets[key]) for key in _ordered_level1(buckets))
        )


def _ordered_level1(buckets: dict[str, list[str]]) -> list[str]:
    """一级分类排序：固定四类在前，其余按名称排在后面。"""
    preferred = [name for name in PREFERRED_LEVEL1_ORDER if name in buckets]
    rest = sorted(name for name in buckets if name not in PREFERRED_LEVEL1_ORDER)
    return preferred + rest


def _ordered_level2(children: list[str]) -> list[str]:
    """二级分类排序：跟上游分类树顺序一致，其余按名称排在后面。"""
    preferred = [name for name in PREFERRED_LEVEL2_ORDER if name in children]
    rest = sorted(name for name in children if name not in PREFERRED_LEVEL2_ORDER)
    return preferred + rest


__all__ = ["SqlCourseCatalog"]
