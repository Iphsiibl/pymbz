"""平台门户的用例。

- 课程列表：分类（一级 / 二级）+ 关键词搜索 + 分页；
- 分类导航：给首页的分类胶囊；
- 学员登录：手机号 + 口令（bcrypt 校验）并签发 JWT（决策 D-19）；
- 我的课程 / 个人中心：按当前登录学员读本地学习数据（只读本地表）；
- 假视频观看进度（2026-12-14 组长批准）：视频目录 + 进度上报，
  写 `student_video_progress`，学情分析 / 章节考试 / 我的课程读取即联动。

用例只做编排与边界归一（页码 / 每页条数 / 关键词空白），
真正的查询在 infrastructure 的端口实现里。
"""

from __future__ import annotations

from dataclasses import dataclass

from contexts.platform.domain.membership import study_source
from contexts.platform.domain.models import (
    DEMO_STUDENT_DISPLAY_NAME,
    DEMO_STUDENT_ID,
    DEMO_STUDENT_PASSWORD,
    CategoryNode,
    CourseCard,
    CourseKnowledge,
    CoursePage,
    CoursePurchase,
    CourseVideoChapter,
    CourseVideoItem,
    CourseVideoOutline,
    DemoAccountHint,
    HomeCatalog,
    LessonNote,
    LessonNoteSummary,
    LoginSession,
    MyCoursePage,
    PracticeRecord,
    ProfileSummary,
    VideoProgress,
)
from contexts.platform.domain.ports import (
    AuthTokenPort,
    CourseCatalogPort,
    CoursePurchasePort,
    LearningRepositoryPort,
    StudentAccountPort,
)
from contexts.platform.domain.watch_rules import is_exam_ready, watched_percent
from shared.common.exception.codes import ErrorCode
from shared.common.exception.exceptions import (
    AuthAccountDisabledError,
    AuthError,
    AuthMobileRegisteredError,
    NotFoundError,
    ValidationError,
)
from shared.common.util.string_util import is_valid_cn_mobile


@dataclass(frozen=True, slots=True)
class CourseQuery:
    """课程列表查询条件。"""

    level1: str | None = None
    level2: str | None = None
    keyword: str | None = None
    page: int = 1
    page_size: int = 9
    #: 练习 / 考试页要把联调课程也算进来（它有真实课件，但不在主页展示）
    include_unlisted: bool = False


class ListCoursesUseCase:
    """课程列表（分类 + 搜索 + 分页）。"""

    MAX_PAGE_SIZE = 24

    def __init__(self, catalog: CourseCatalogPort) -> None:
        self._catalog = catalog

    def execute(self, query: CourseQuery) -> CoursePage:
        page = max(1, query.page)
        page_size = min(max(1, query.page_size), self.MAX_PAGE_SIZE)
        keyword = (query.keyword or "").strip() or None
        return self._catalog.list_courses(
            level1=query.level1,
            level2=query.level2,
            keyword=keyword,
            page=page,
            page_size=page_size,
            include_unlisted=query.include_unlisted,
        )


class ListKnowledgePointsUseCase:
    """某门课的知识点列表（练习 / 考试页的「选择知识点」步骤）。"""

    def __init__(self, catalog: CourseCatalogPort) -> None:
        self._catalog = catalog

    def execute(self, *, course_id: str) -> CourseKnowledge:
        cleaned = (course_id or "").strip()
        if not cleaned:
            return CourseKnowledge(course_id="", course_title="")
        return self._catalog.list_knowledge_points(course_id=cleaned)


class ListPracticeRecordsUseCase:
    """练习 / 考试记录（只列已提交的）。"""

    def __init__(self, learning: LearningRepositoryPort) -> None:
        self._learning = learning

    def execute(
        self,
        *,
        student_id: str,
        session_type: str | None = None,
    ) -> tuple[PracticeRecord, ...]:
        cleaned = (session_type or "").strip() or None
        return self._learning.list_practice_records(
            student_id=student_id,
            session_type=cleaned,
        )


class ListCategoriesUseCase:
    """分类导航。"""

    def __init__(self, catalog: CourseCatalogPort) -> None:
        self._catalog = catalog

    def execute(self) -> tuple[CategoryNode, ...]:
        return self._catalog.list_categories()


class GetCourseUseCase:
    """按课程 id 直查课程卡片（详情页不再翻页扫描目录）。"""

    def __init__(self, catalog: CourseCatalogPort) -> None:
        self._catalog = catalog

    def execute(self, *, course_id: str) -> CourseCard | None:
        cleaned = (course_id or "").strip()
        if not cleaned:
            return None
        return self._catalog.get_course(course_id=cleaned)


class GetHomeCatalogUseCase:
    """首页聚合：已上架课程一次取回，并带上一级分类胶囊。"""

    def __init__(self, catalog: CourseCatalogPort) -> None:
        self._catalog = catalog

    def execute(self) -> HomeCatalog:
        categories = self._catalog.list_categories()
        return HomeCatalog(
            items=self._catalog.list_all_listed_courses(),
            subjects=tuple(category.level1 for category in categories),
        )


@dataclass(frozen=True, slots=True)
class LoginCommand:
    """登录入参（决策 D-19：手机号 + 口令）。"""

    mobile: str
    password: str


class StudentLoginUseCase:
    """学员登录：手机号 + 口令。

    - 口令错 / 账号不存在 → `AuthError`（401 / `70001`），**两种情况文案一致**，
      不泄露账号是否存在；
    - 账号被停用 → `AuthAccountDisabledError`（403 / `70005`）；
    - 成功 → 签发 JWT（载荷含 studentId 与 role）。
    """

    DEFAULT_TTL_SECONDS = 24 * 3600

    def __init__(
        self,
        accounts: StudentAccountPort,
        tokens: AuthTokenPort,
        *,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
    ) -> None:
        self._accounts = accounts
        self._tokens = tokens
        self._ttl = ttl_seconds

    def execute(self, command: LoginCommand) -> LoginSession:
        mobile = (command.mobile or "").strip()
        password = command.password or ""
        account = self._accounts.authenticate(mobile, password)
        if account is None:
            raise AuthError("手机号或密码不正确")
        if not account.is_active:
            raise AuthAccountDisabledError()
        # 累计登录次数 / 最近登录时间：写在 student 表里
        self._accounts.record_login(account.student_id)
        token = self._tokens.issue(
            student_id=account.student_id,
            role=account.role,
            ttl_seconds=self._ttl,
        )
        return LoginSession(token=token, student=account, expires_in=self._ttl)


@dataclass(frozen=True, slots=True)
class RegisterCommand:
    """注册入参（决策 D-21：手机号 + 口令；确认密码由前端本地校验，不进后端）。"""

    mobile: str
    password: str


class StudentRegisterUseCase:
    """学员自助注册（决策 D-21）：手机号 + 口令创建 `student` 表账号。

    - 口令规则：**6~64 位**，不能全是空白（与登录的 64 位上限同一口径）；
    - 手机号必须合法（11 位大陆手机号）且**唯一**——已注册 → `409` + `70008`
      （注册必须明确告知"已注册"，不套用登录的"不泄露账号存在性"口径）；
    - 成功 → 直接签发 JWT（**注册即登录**，响应结构与登录一致）；
    - 明文口令只在仓储层转 bcrypt 哈希，不进日志、不落明文；
    - 时间字段由表模型默认值填中国本地时间（Asia/Shanghai，与既有口径一致）。
    """

    MIN_PASSWORD_LENGTH = 6
    MAX_PASSWORD_LENGTH = 64
    DEFAULT_TTL_SECONDS = StudentLoginUseCase.DEFAULT_TTL_SECONDS

    def __init__(
        self,
        accounts: StudentAccountPort,
        tokens: AuthTokenPort,
        *,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
    ) -> None:
        self._accounts = accounts
        self._tokens = tokens
        self._ttl = ttl_seconds

    def execute(self, command: RegisterCommand) -> LoginSession:
        mobile = (command.mobile or "").strip()
        password = command.password or ""
        if not is_valid_cn_mobile(mobile):
            raise ValidationError("手机号格式不正确")
        if not password.strip() or not (
            self.MIN_PASSWORD_LENGTH <= len(password) <= self.MAX_PASSWORD_LENGTH
        ):
            raise ValidationError(
                f"密码长度须为 {self.MIN_PASSWORD_LENGTH}~{self.MAX_PASSWORD_LENGTH} 位"
            )
        account = self._accounts.create(mobile=mobile, password=password)
        if account is None:
            raise AuthMobileRegisteredError()
        token = self._tokens.issue(
            student_id=account.student_id,
            role=account.role,
            ttl_seconds=self._ttl,
        )
        return LoginSession(token=token, student=account, expires_in=self._ttl)


class ListDemoAccountsUseCase:
    """演示账号清单（登录页的快捷入口）。

    **明文口令是刻意的**：只给演示环境一键填充用，正式上线前必须下线该接口
    或加开关（决策 D-19）。
    """

    def __init__(self, accounts: StudentAccountPort) -> None:
        self._accounts = accounts

    def execute(self) -> tuple[DemoAccountHint, ...]:
        account = self._accounts.find_by_student_id(DEMO_STUDENT_ID)
        if account is None:
            return ()
        return (
            DemoAccountHint(
                student_id=account.student_id,
                display_name=account.display_name or DEMO_STUDENT_DISPLAY_NAME,
                mobile_masked=account.masked_mobile,
                role=account.role,
                password=DEMO_STUDENT_PASSWORD,
            ),
        )


class ListMyCoursesUseCase:
    """「我的课程」：该学员**已购**的课程（决策 D-20，进度按学习记录算）。"""

    MAX_PAGE_SIZE = 24

    def __init__(self, learning: LearningRepositoryPort) -> None:
        self._learning = learning

    def execute(
        self,
        *,
        student_id: str,
        keyword: str | None = None,
        page: int = 1,
        page_size: int = 8,
    ) -> MyCoursePage:
        normalized_page = max(1, page)
        normalized_size = min(max(1, page_size), self.MAX_PAGE_SIZE)
        cleaned_keyword = (keyword or "").strip() or None
        return self._learning.list_my_courses(
            student_id=student_id,
            keyword=cleaned_keyword,
            page=normalized_page,
            page_size=normalized_size,
        )


class PurchaseCourseUseCase:
    """购课（决策 D-20：联调阶段自助购课，点一下就算买，**幂等**）。

    - 课程不存在 → `NotFoundError`（404 / `70006 COURSE_NOT_FOUND`）；
    - 已购 → 原样返回现有记录（不报错、不产生第二条有效记录）；
    - 已退课 → 把原记录翻回有效；
    - 学员 id 由路由层从**令牌**传入，请求里传什么都不算数（决策 D-19）。
    """

    def __init__(self, purchases: CoursePurchasePort) -> None:
        self._purchases = purchases

    def execute(self, *, student_id: str, course_id: str) -> CoursePurchase:
        outcome = self._purchases.purchase(
            student_id=student_id, course_id=(course_id or "").strip()
        )
        if outcome is None:
            raise NotFoundError("课程不存在", code=ErrorCode.COURSE_NOT_FOUND)
        return outcome


class CancelPurchaseUseCase:
    """退课（决策 D-20：软删除，只动购课表）。

    没有有效购课记录 → `NotFoundError`（404 / `70007 PURCHASE_NOT_FOUND`）；
    成功 → 返回 `cancelled` 状态的记录；学习进度与练习 / 考试记录**不受影响**。
    """

    def __init__(self, purchases: CoursePurchasePort) -> None:
        self._purchases = purchases

    def execute(self, *, student_id: str, course_id: str) -> CoursePurchase:
        outcome = self._purchases.cancel_purchase(
            student_id=student_id, course_id=(course_id or "").strip()
        )
        if outcome is None:
            raise NotFoundError("该课程没有有效的购课记录", code=ErrorCode.PURCHASE_NOT_FOUND)
        return outcome


class GetPurchaseStatusUseCase:
    """查某门课的购课状态（课程详情页按钮的初始状态）。

    从未购过返回 `None`（路由层转成 `purchased: false`，不抛 404）。
    """

    def __init__(self, purchases: CoursePurchasePort) -> None:
        self._purchases = purchases

    def execute(self, *, student_id: str, course_id: str) -> CoursePurchase | None:
        return self._purchases.get_purchase(
            student_id=student_id, course_id=(course_id or "").strip()
        )


class GetMyProfileUseCase:
    """「个人中心」：账号信息 + 本地学习事实。

    账号信息来自 `student` 表（手机号一律脱敏，档案字段没填就是 `None`，不编造）；
    学习时长与进度来自 `LearningRepositoryPort`。
    """

    def __init__(self, learning: LearningRepositoryPort, accounts: StudentAccountPort) -> None:
        self._learning = learning
        self._accounts = accounts

    def execute(self, student_id: str) -> ProfileSummary:
        account = self._accounts.find_by_student_id(student_id)
        if account is None:
            raise NotFoundError("学员账号不存在", code=ErrorCode.STUDENT_NOT_FOUND)
        snapshot = self._learning.get_learning_snapshot(student_id=student_id)
        return ProfileSummary(
            student_id=account.student_id,
            mobile=account.masked_mobile,
            display_name=account.display_name,
            role=account.role,
            avatar=account.avatar,
            sign=account.sign,
            vip_level=account.vip_level,
            class_id=account.class_id,
            school=account.school,
            sid=account.sid,
            age=account.age,
            disabled=not account.is_active,
            login_times=account.login_times,
            last_login_at=account.last_login_at,
            joined_at=account.created_at,
            updated_at=account.updated_at,
            snapshot=snapshot,
        )


class ListCourseVideosUseCase:
    """某门课的视频目录 + 我的观看进度（单课或有效 VIP）。

    - 无学习权限 → `NotFoundError`（404 / `70007 PURCHASE_NOT_FOUND`），
      与退课接口同一错误码，前端按"无权限看这门课"处理；
    - 章节结构与标题直接复用课程目录（`CourseCatalogPort.list_knowledge_points`），
      保证假视频的章节标题与课程完全一致；
    - 每节课带我的观看进度（没有记录就是 `None`，前端按"从未观看"渲染）。
    """

    def __init__(
        self,
        catalog: CourseCatalogPort,
        learning: LearningRepositoryPort,
        purchases: CoursePurchasePort,
    ) -> None:
        self._catalog = catalog
        self._learning = learning
        self._purchases = purchases

    def execute(self, *, student_id: str, course_id: str) -> CourseVideoOutline:
        cleaned_course_id = (course_id or "").strip()
        if not study_source(self._purchases, student_id, cleaned_course_id):
            raise NotFoundError("该课程没有有效的学习权限", code=ErrorCode.PURCHASE_NOT_FOUND)

        knowledge = self._catalog.list_knowledge_points(course_id=cleaned_course_id)
        progress_map = self._learning.list_video_progress(
            student_id=student_id, course_id=cleaned_course_id
        )

        chapters: dict[str, list[CourseVideoItem]] = {}
        titles: dict[str, str] = {}
        for point in knowledge.items:
            key = point.chapter_id or ""
            titles.setdefault(key, point.chapter_title or "课程内容")
            progress = progress_map.get(point.video_id)
            chapters.setdefault(key, []).append(
                CourseVideoItem(
                    video_id=point.video_id,
                    title=point.title,
                    duration_seconds=point.duration_seconds,
                    summary=point.summary,
                    watched_percent=watched_percent(progress, point.duration_seconds),
                    exam_ready=is_exam_ready(progress, point.duration_seconds),
                    progress=progress,
                )
            )
        return CourseVideoOutline(
            course_id=knowledge.course_id,
            course_title=knowledge.course_title,
            chapters=tuple(
                CourseVideoChapter(key, titles[key], tuple(items))
                for key, items in chapters.items()
            ),
        )


class SaveVideoProgressUseCase:
    """上报一次观看进度（**写 `student_video_progress`**，三方联动）。

    - 视频不存在 → `NotFoundError`（404 / `70009 VIDEO_NOT_FOUND`）；
    - 无学习权限 → `NotFoundError`（404 / `70007 PURCHASE_NOT_FOUND`）；
    - 参数边界在仓储里收敛（position 截到时长、delta 不为负）；
    - 学员 id 由路由层从令牌传入（决策 D-19），请求里传什么都不算数。
    """

    MAX_WATCH_DELTA_SECONDS = 6 * 3600  # 单次上报的累计增量上限，防脏数据

    def __init__(
        self,
        learning: LearningRepositoryPort,
        purchases: CoursePurchasePort,
    ) -> None:
        self._learning = learning
        self._purchases = purchases

    def execute(
        self,
        *,
        student_id: str,
        video_id: str,
        position_seconds: int,
        watched_delta_seconds: int = 0,
        completed: bool = False,
    ) -> VideoProgress:
        cleaned_video_id = (video_id or "").strip()
        # 先校验归属与学习权限，再落进度行。
        course_id = self._learning.course_id_of_video(cleaned_video_id)
        if course_id is None:
            raise NotFoundError("视频不存在", code=ErrorCode.VIDEO_NOT_FOUND)
        if not study_source(self._purchases, student_id, course_id):
            raise NotFoundError("该课程没有有效的学习权限", code=ErrorCode.PURCHASE_NOT_FOUND)
        outcome = self._learning.save_video_progress(
            student_id=student_id,
            video_id=cleaned_video_id,
            position_seconds=position_seconds,
            watched_delta_seconds=max(0, watched_delta_seconds),
            completed=completed,
        )
        if outcome is None:
            # 并发兜底：校验时视频还在，写入时没了
            raise NotFoundError("视频不存在", code=ErrorCode.VIDEO_NOT_FOUND)
        return outcome


class GetLessonNoteUseCase:
    """读取一节小节的笔记（决策 D-24：登录即可，不查购课 / VIP）。

    没写过返回空笔记（`content_md=None`），路由层直接 200，
    前端渲染空编辑器，不抛 404。
    """

    def __init__(self, learning: LearningRepositoryPort) -> None:
        self._learning = learning

    def execute(self, *, student_id: str, video_id: str) -> LessonNote:
        note = self._learning.get_lesson_note(student_id=student_id, video_id=video_id)
        if note is None:
            return LessonNote(video_id=video_id)
        return note


class SaveLessonNoteUseCase:
    """保存（upsert）一节小节的笔记，**每一小节一条**（决策 D-24）。

    长度上限在接口 schema 收敛（>20000 字符 422）；这里只负责
    视频存在性（不存在 → 404 + `70009`）与落库。登录即可写，
    **不查购课 / VIP**——学习页本身已购才能进，历史笔记不锁。
    """

    def __init__(self, learning: LearningRepositoryPort) -> None:
        self._learning = learning

    def execute(self, *, student_id: str, video_id: str, content_md: str) -> LessonNote:
        outcome = self._learning.save_lesson_note(
            student_id=student_id,
            video_id=video_id,
            content_md=content_md,
        )
        if outcome is None:
            raise NotFoundError("视频不存在", code=ErrorCode.VIDEO_NOT_FOUND)
        return outcome


class ListMyNotesUseCase:
    """我的全部笔记（个人中心「我的笔记」，决策 D-24：登录即可，不查购课 / VIP）。"""

    def __init__(self, learning: LearningRepositoryPort) -> None:
        self._learning = learning

    def execute(self, *, student_id: str) -> tuple[LessonNoteSummary, ...]:
        return self._learning.list_lesson_notes(student_id=student_id)
