"""课程目录适配器（SA-06，决策 D-14 档位 A：本地 course 表数据快照）。

- 运行时零上游依赖：只读本地 `course` 表；
- 一级分类条件**下推到 SQL**，不整表捞出后在应用层过滤；
- 分类树按 `conversationId` 缓存，同一会话内不重复查（FR-001 :350）；
  跨会话再共享一份带 TTL 的快照，避免每个新窗口都全表扫一遍。
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from contexts.sales_assistant.domain.course_match import build_category_tree
from contexts.sales_assistant.domain.value_objects import CategoryTree, Course
from shared.infrastructure.db.models import Course as CourseModel
from shared.infrastructure.db.models import Video as VideoModel


class CategoryTreeCache:
    """分类树缓存：会话内复用 + 带 TTL 的跨会话快照。"""

    def __init__(
        self,
        *,
        ttl_seconds: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl_seconds
        self._clock = clock
        self._by_conversation: dict[str, CategoryTree] = {}
        self._snapshot: CategoryTree | None = None
        self._expires_at = 0.0

    def get(self, conversation_id: str) -> CategoryTree | None:
        cached = self._by_conversation.get(conversation_id)
        if cached is not None:
            return cached
        if self._snapshot is not None and self._clock() < self._expires_at:
            # 新会话直接复用快照，避免重新查库
            self._by_conversation[conversation_id] = self._snapshot
            return self._snapshot
        return None

    def put(self, conversation_id: str, tree: CategoryTree) -> None:
        self._by_conversation[conversation_id] = tree
        self._snapshot = tree
        self._expires_at = self._clock() + self._ttl

    def clear(self) -> None:
        self._by_conversation.clear()
        self._snapshot = None
        self._expires_at = 0.0


class SqlCourseCatalog:
    """`CourseCatalogPort` 的本地表实现。"""

    def __init__(self, session: Session, *, cache: CategoryTreeCache | None = None) -> None:
        self._session = session
        self._cache = cache or CategoryTreeCache()
        # 供测试断言「同一会话只查一次」
        self.tree_load_count = 0

    def get_tree(self, *, conversation_id: str) -> CategoryTree:
        cached = self._cache.get(conversation_id)
        if cached is not None:
            return cached
        tree = build_category_tree(self.list_courses())
        self.tree_load_count += 1
        self._cache.put(conversation_id, tree)
        return tree

    def list_courses(self, level1: str | None = None) -> Sequence[Course]:
        statement = select(CourseModel)
        if level1:
            statement = statement.where(CourseModel.subject_level1 == level1)
        rows = self._session.execute(statement.order_by(CourseModel.course_id)).scalars().all()
        # 只有库里没写时长的课才去视频表聚合，避免多余查询
        pending = [row.course_id for row in rows if row.duration_seconds is None]
        durations = self._durations_for(pending)
        return [self._to_domain(row, durations.get(row.course_id, 0)) for row in rows]

    def _durations_for(self, course_ids: Sequence[str]) -> dict[str, int]:
        """课程时长 = 该课程下所有视频时长之和。

        `course` 表没有时长列（组长维护的表模型不含该字段，决策 D-10 只读不改），
        而 ACC-002 要求课程推荐返回时长，因此从 `video.duration_seconds` 聚合推导，
        不编造数据。没有视频的课程记 0。
        """
        if not course_ids:
            return {}
        statement = (
            select(VideoModel.course_id, func.sum(VideoModel.duration_seconds))
            .where(VideoModel.course_id.in_(course_ids))
            .group_by(VideoModel.course_id)
        )
        return {
            course_id: int(total or 0)
            for course_id, total in self._session.execute(statement).all()
        }

    @staticmethod
    def _to_domain(row: CourseModel, fallback_duration: int) -> Course:
        """ORM 对象只在这里转成领域值对象，不往上层传（决策 D-10）。"""
        return Course(
            course_id=row.course_id,
            title=row.title,
            duration_seconds=(
                row.duration_seconds
                if row.duration_seconds is not None
                else fallback_duration
            ),
            description=row.description,
            cover=row.cover_url,
            subject_level1=row.subject_level1,
            subject_level2=row.subject_level2,
        )
