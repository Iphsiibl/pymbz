"""平台门户的端口（依赖倒置的接口侧）。

application 层只依赖这里的 Protocol，具体实现放 infrastructure；
这样用例可以用 Fake 端口做单测，不碰数据库（决策 D-06）。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from contexts.platform.domain.models import (
    CategoryNode,
    CourseCard,
    CourseKnowledge,
    CoursePage,
    CoursePurchase,
    LearningSnapshot,
    LessonNote,
    LessonNoteSummary,
    MyCoursePage,
    PracticeRecord,
    StudentAccount,
    VideoProgress,
)


@runtime_checkable
class CourseCatalogPort(Protocol):
    """本地课程目录（只读 `course` / `chapter` / `video`）。"""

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
        """按分类 + 关键词分页查课程。

        分类与关键词条件**下推到 SQL**，不要整表捞出后在应用层过滤；
        无匹配时返回空列表，不抛异常。

        `include_unlisted=True` 时把 `course.listed = False` 的课程也算进来
        （练习 / 考试页要用：本地联调课程不在主页展示，但有真实课件）。
        """
        ...

    def list_categories(self) -> tuple[CategoryNode, ...]:
        """分类导航：一级分类去重 + 各自的二级分类去重。"""
        ...

    def list_knowledge_points(self, *, course_id: str) -> CourseKnowledge:
        """某门课下的知识点（= 该课的 `video` 列表，按章节 / 课时排序）。

        课程不存在时返回空列表 + 空标题，**不抛异常**（页面显示空状态）。
        """
        ...

    def list_all_listed_courses(self) -> tuple[CourseCard, ...]:
        """主页用：一次取出全部已上架课程（不分页），按课程 id 升序。"""
        ...

    def get_course(self, *, course_id: str, include_unlisted: bool = True) -> CourseCard | None:
        """按课程 id 直查课程卡片；不存在时返回 None。

        默认包含联调课程，保持与旧版详情页通过 `includeUnlisted=true`
        翻页查找时的可见范围一致。
        """
        ...


@runtime_checkable
class StudentAccountPort(Protocol):
    """学员账号源（决策 D-19：读 `student` 表）。"""

    def authenticate(self, mobile: str, password: str) -> StudentAccount | None:
        """手机号 + 口令正确时返回账号，否则返回 `None`（不抛异常）。

        口令用 bcrypt 比对；**账号不存在与口令错误返回同样的 `None`**，
        调用方据此回同一句提示，不泄露账号是否存在。
        """
        ...

    def find_by_mobile(self, mobile: str) -> StudentAccount | None:
        """按手机号查账号；没有返回 `None`。"""
        ...

    def find_by_student_id(self, student_id: str) -> StudentAccount | None:
        """按学员 id 查账号；没有返回 `None`。"""
        ...

    def record_login(self, student_id: str) -> None:
        """记录一次成功登录：登录次数 +1、最近登录时间更新。"""
        ...

    def create(self, *, mobile: str, password: str) -> StudentAccount | None:
        """创建学员账号（决策 D-21：自助注册）。

        明文口令只在这里转 bcrypt 哈希，**不进日志、不落明文**；时间字段
        由表模型默认值填中国本地时间（与 `student` 表既有口径一致）。

        手机号已注册（或并发插入撞唯一约束）时返回 `None`（不抛异常），
        调用方据此回「该手机号已注册」的明确错误。
        """
        ...


@runtime_checkable
class AuthTokenPort(Protocol):
    """登录令牌的签发（决策 D-19：JWT）。"""

    def issue(self, *, student_id: str, role: str, ttl_seconds: int) -> str:
        """签发令牌。"""
        ...


@runtime_checkable
class CoursePurchasePort(Protocol):
    """购课记录（决策 D-20：`student_course_purchase` 表，联调阶段自助购课）。

    「已购」的口径 = 该学员名下 `status = active` 的购课记录；
    退课是**软删除**（行保留、状态翻 `cancelled`），同一学生同一课程
    **不会出现两条有效记录**（同一行购 / 退来回翻，或首次插入新行）。
    """

    def get_purchase(self, *, student_id: str, course_id: str) -> CoursePurchase | None:
        """某学员对某门课的当前购课记录；从未购过返回 `None`（不抛异常）。"""
        ...

    def purchase(self, *, student_id: str, course_id: str) -> CoursePurchase | None:
        """购课（**幂等**，可直接重复点）。

        课程不存在返回 `None`；已购返回现有记录（不变）；已退课把原记录翻回有效。
        成功路径返回 `active` 的 `CoursePurchase`。
        """
        ...

    def cancel_purchase(self, *, student_id: str, course_id: str) -> CoursePurchase | None:
        """退课（软删除，只动购课表，不动学习进度与练习 / 考试记录）。

        没有有效购课记录返回 `None`；成功返回 `cancelled` 的 `CoursePurchase`。
        """
        ...

    def list_purchased_course_ids(self, *, student_id: str) -> list[str]:
        """该学员**已购**的课程 id（`status = active`，去重升序）。没有返回空列表。"""
        ...


@runtime_checkable
class LearningRepositoryPort(Protocol):
    """本地学习数据（读 `student_video_progress` / `video` / `course` /
    `practice_session` / `practice_answer`；2026-12-14 起增加观看进度写入）。

    「我的课程」与「个人中心」的全部数字都从这里来。「我的课程」的口径是
    **该学员已购的课程**（决策 D-20：读 `student_course_purchase` 的有效记录）；
    进度 / 时长仍按 `student_video_progress` 计算。学情分析（组员 4）的
    「已购课程数」沿用学习记录口径，两处口径差异见 docs/决策记录.md D-20。
    """

    def list_my_courses(
        self,
        *,
        student_id: str,
        keyword: str | None = None,
        page: int = 1,
        page_size: int = 8,
    ) -> MyCoursePage:
        """该学员**已购**的课程（分页 + 关键词）。没有已购课程时返回空列表，不抛异常。"""
        ...

    def get_learning_snapshot(self, *, student_id: str) -> LearningSnapshot:
        """该学员的学习事实汇总（进度 / 时长 / 练习 / 活跃时间）。"""
        ...

    def list_practice_records(
        self,
        *,
        student_id: str,
        session_type: str | None = None,
    ) -> tuple[PracticeRecord, ...]:
        """练习 / 考试记录（只列**已提交**的，按提交时间倒序）。

        `session_type` 传 `practice` / `chapter_exam` 时只给该类记录；
        缺省给全部。没有记录时返回空元组，不抛异常。
        """
        ...

    def list_video_progress(self, *, student_id: str, course_id: str) -> dict[str, VideoProgress]:
        """某学员在某门课下所有视频的观看进度，按 `video_id` 索引。

        没有观看记录的视频不出现在字典里（调用方按缺省"从未观看"处理），
        课程不存在 / 无记录时返回空字典，不抛异常。
        """
        ...

    def save_video_progress(
        self,
        *,
        student_id: str,
        video_id: str,
        position_seconds: int,
        watched_delta_seconds: int = 0,
        completed: bool = False,
    ) -> VideoProgress | None:
        """上报一次观看进度（**写 `student_video_progress`**，2026-12-14 组长批准）。

        - 视频不存在 → 返回 `None`（不抛异常，应用层转 404）；
        - 幂等 upsert：无记录则建行（completed_at 按需落），有记录则更新；
        - `position_seconds` 截到 `[0, 视频时长]`；`watched_delta_seconds`
          非 negative 即累加进 `total_watch_seconds`；
        - `completed=True` **或** 播放位置视同看完（四舍五入后 ≥ 80%，
          与出题门槛同尺，2026-12-15 组长决定 D-23）→ 补 `completed_at`
          （只在首次补，已看完的完成时间不回退）；
        - `last_watched_at` 每次上报都刷新（中国本地时间 naive）。
        """
        ...

    def course_id_of_video(self, video_id: str) -> str | None:
        """视频归属的课程 id（购课校验用）；视频不存在返回 `None`，不抛异常。"""
        ...

    def get_lesson_note(self, *, student_id: str, video_id: str) -> LessonNote | None:
        """当前学员在某小节的笔记（决策 D-24）；没写过返回 `None`，不抛异常。"""
        ...

    def save_lesson_note(
        self, *, student_id: str, video_id: str, content_md: str
    ) -> LessonNote | None:
        """upsert 一条课时笔记，**每一小节一条**（决策 D-24）。

        `content_md` 为空串表示清空笔记（落 `NULL`）；视频不存在返回 `None`。
        登录即可写，**不查购课 / VIP**——VIP 到期后历史笔记仍可在个人中心查看导出。
        """
        ...

    def list_lesson_notes(self, *, student_id: str) -> tuple[LessonNoteSummary, ...]:
        """全部笔记（联课程 / 章节 / 课时标题），按更新时间倒序；没有返回空元组。

        只返回有内容的笔记（`content_md` 非空的行）。
        """
        ...
