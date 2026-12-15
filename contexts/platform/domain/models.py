"""平台门户的领域模型（纯 dataclass）。

约定（决策 D-10）：ORM 对象不外传，仓储负责把 `course` / `chapter` / `video`
三张表折算成这里的值对象；字段对外一律 camelCase，由 `to_api()` 统一转换。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from shared.common.util.date_util import iso as _iso
from shared.common.util.date_util import iso_cn_naive, to_cn
from shared.common.util.string_util import mask_phone

# ---------------------------------------------------------------- 演示账号常量
#
# 演示学员（决策 D-19）：`student` 表里的 `stu_1001`。
# 口令是**明文常量**——只给 `/api/v1/auth/demo-accounts` 一键填充用，
# 库里存的是 bcrypt 哈希。正式上线前该接口必须下线或加开关。

DEMO_STUDENT_ID = "stu_1001"
DEMO_STUDENT_MOBILE = "13800000000"
DEMO_STUDENT_PASSWORD = "stu123"
DEMO_STUDENT_DISPLAY_NAME = "学员 · 张同学"


def _iso_cn(value: datetime | None) -> str | None:
    """库里存的是 naive UTC，输出统一成北京时间（带 +08:00 偏移），与学情接口一致。"""
    if value is None:
        return None
    return _iso(to_cn(value))


# 一级分类的展示顺序：与营销侧固定四类的观感保持一致。
# 这里写死一份常量而不是 import 营销上下文——上下文之间必须独立（决策 D-09）。
PREFERRED_LEVEL1_ORDER: tuple[str, ...] = ("人工智能", "前端开发", "后端开发", "数据库开发")

# 二级分类的展示顺序：跟上游分类树（GET /eduservice/subject/getAllSubject）的顺序一致。
# 不在表里的分类（如推断出来的「作业讲解」）排到最后。
PREFERRED_LEVEL2_ORDER: tuple[str, ...] = (
    "大模型应用开发岗",
    "大模型算法开发岗",
    "大模型公共知识",
    "JavaScript",
    "jquery",
    "Java基础",
    "JavaEE",
    "框架技术",
    "操作系统与架构设计",
    "实战项目",
    "数据库与JDBC",
)


@dataclass(frozen=True, slots=True)
class CourseCard:
    """首页课程卡片。"""

    course_id: str
    title: str
    subject_level1: str | None = None
    subject_level2: str | None = None
    description: str | None = None
    cover_url: str | None = None
    lesson_num: int = 0
    chapter_count: int = 0
    video_count: int = 0
    # 上游没给时长（如 MYSQL技术）且本地也没有视频 → None（前端显示「暂无时长」），不编造 0
    duration_seconds: int | None = None

    def to_api(self) -> dict[str, Any]:
        return {
            "courseId": self.course_id,
            "title": self.title,
            "subjectLevel1": self.subject_level1,
            "subjectLevel2": self.subject_level2,
            "description": self.description,
            "coverUrl": self.cover_url,
            # 课时数：上游课程用上游字段；本地课程沿用章节 / 视频聚合结果
            "lessonNum": self.lesson_num,
            "chapterCount": self.chapter_count,
            "videoCount": self.video_count,
            "durationSeconds": self.duration_seconds,
        }


@dataclass(frozen=True, slots=True)
class CoursePage:
    """课程列表分页结果。"""

    items: tuple[CourseCard, ...]
    total: int = 0
    page: int = 1
    page_size: int = 9

    @property
    def total_pages(self) -> int:
        if self.page_size <= 0:
            return 0
        return max(1, math.ceil(self.total / self.page_size))

    def to_api(self) -> dict[str, Any]:
        return {
            "items": [item.to_api() for item in self.items],
            "total": self.total,
            "page": self.page,
            "pageSize": self.page_size,
            "totalPages": self.total_pages,
        }


@dataclass(frozen=True, slots=True)
class HomeCatalog:
    """首页一次请求所需的课程与分类（不暴露分页细节）。"""

    items: tuple[CourseCard, ...]
    subjects: tuple[str, ...]

    def to_api(self) -> dict[str, Any]:
        return {
            "items": [item.to_api() for item in self.items],
            "subjects": list(self.subjects),
        }


@dataclass(frozen=True, slots=True)
class CategoryNode:
    """分类导航节点：一级分类 + 它的二级分类。"""

    level1: str
    children: tuple[str, ...] = ()

    def to_api(self) -> dict[str, Any]:
        return {"level1": self.level1, "children": list(self.children)}


@dataclass(frozen=True, slots=True)
class StudentAccount:
    """学员账号（决策 D-19：学员端正式登录）。

    对应 `student` 表的一行。账号由**本系统自管**（不代理上游登录）：

    - `mobile` 是唯一登录标识，**对外展示一律脱敏**（`mask_phone`）；
    - `password_hash` 是 bcrypt 哈希，领域层只负责比对，不接触明文；
    - `student_id` 与学习 / 练习数据里的 `student_id` 是同一个字符串口径。
    """

    student_id: str
    mobile: str
    role: str = "student"
    status: str = "active"
    display_name: str | None = None
    avatar: str | None = None
    sign: str | None = None
    vip_level: int = 0
    class_id: str | None = None
    school: str | None = None
    sid: str | None = None
    age: int | None = None
    login_times: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None
    last_login_at: datetime | None = None

    @property
    def masked_mobile(self) -> str:
        """展示用的脱敏手机号。"""
        return mask_phone(self.mobile)

    @property
    def is_active(self) -> bool:
        """账号是否可用（`status == "active"`）。"""
        return self.status == "active"

    def to_api(self) -> dict[str, Any]:
        """登录响应里的 `user`（不含口令，也不含手机号明文）。"""
        return {
            "studentId": self.student_id,
            "mobile": self.masked_mobile,
            "displayName": self.display_name,
            "role": self.role,
            "avatar": self.avatar,
            "vipLevel": self.vip_level,
        }


@dataclass(frozen=True, slots=True)
class CoursePurchase:
    """一条购课记录（决策 D-20：联调阶段自助购课，无支付 / 订单流程）。

    对应 `student_course_purchase` 表的一行。`status = "active"` 表示**已购（有效）**；
    `"cancelled"` 表示已退课（软删除标记，行保留）。库里存的是**中国本地时间**
    （与 `student` 表一致，决策 D-20），输出用 `iso_cn_naive` 补 +08:00 偏移。
    """

    course_id: str
    status: str = "active"
    purchased_at: datetime | None = None
    cancelled_at: datetime | None = None

    @property
    def is_active(self) -> bool:
        """是否为有效购课记录（练习 / 考试 / 我的课程的「已购」口径）。"""
        return self.status == "active"

    def to_api(self) -> dict[str, Any]:
        return {
            "courseId": self.course_id,
            "status": self.status,
            "purchased": self.is_active,
            "purchasedAt": iso_cn_naive(self.purchased_at),
            "cancelledAt": iso_cn_naive(self.cancelled_at),
        }


@dataclass(frozen=True, slots=True)
class DemoAccountHint:
    """演示账号提示（**明文口令，刻意如此**）。

    只给 `/api/v1/auth/demo-accounts` 用：登录页一键填充。
    正式上线前必须下线该接口或加开关（见 docs/决策记录.md D-19）。
    """

    student_id: str
    display_name: str
    mobile_masked: str
    role: str
    password: str

    def to_api(self) -> dict[str, Any]:
        return {
            "studentId": self.student_id,
            "displayName": self.display_name,
            "mobileMasked": self.mobile_masked,
            "role": self.role,
            # 演示环境故意公开口令，方便一键填充；正式环境绝不能这样返回
            "password": self.password,
        }


@dataclass(frozen=True, slots=True)
class MyCourseCard:
    """「我的课程」里的一门课。

    本地**没有订单表**，所以「我的课程」的口径是：**该学员有学习记录的课程**
    （`student_video_progress` 里出现过）。学习进度按已完成视频数 / 该课视频总数计算，
    没有视频的课进度为 0，不编造。
    """

    course_id: str
    title: str
    cover_url: str | None = None
    description: str | None = None
    subject_level1: str | None = None
    subject_level2: str | None = None
    lesson_num: int = 0
    duration_seconds: int | None = None
    chapter_count: int = 0
    video_count: int = 0
    completed_video_count: int = 0
    progress_percent: int = 0
    last_learned_at: datetime | None = None

    def to_api(self) -> dict[str, Any]:
        return {
            "courseId": self.course_id,
            "title": self.title,
            "coverUrl": self.cover_url,
            "description": self.description,
            "subjectLevel1": self.subject_level1,
            "subjectLevel2": self.subject_level2,
            "lessonNum": self.lesson_num,
            "durationSeconds": self.duration_seconds,
            "chapterCount": self.chapter_count,
            "videoCount": self.video_count,
            "completedVideoCount": self.completed_video_count,
            "progressPercent": self.progress_percent,
            "lastLearnedAt": _iso_cn(self.last_learned_at),
        }


@dataclass(frozen=True, slots=True)
class MyCoursePage:
    """「我的课程」分页结果。"""

    items: tuple[MyCourseCard, ...]
    total: int = 0
    page: int = 1
    page_size: int = 8

    @property
    def total_pages(self) -> int:
        if self.page_size <= 0:
            return 0
        return max(1, math.ceil(self.total / self.page_size))

    def to_api(self) -> dict[str, Any]:
        return {
            "items": [item.to_api() for item in self.items],
            "total": self.total,
            "page": self.page,
            "pageSize": self.page_size,
            "totalPages": self.total_pages,
        }


@dataclass(frozen=True, slots=True)
class LearningSnapshot:
    """某个学员在本地的学习事实（全部来自本地表，不含任何编造）。

    学习时长按**视频完成时间**累计：已完成视频的时长之和。
    口径里的「今日 / 本周 / 本月 / 本季度」按**中国自然日**切分
    （`shared/common/util/date_util.to_cn`）。
    """

    learning_course_count: int = 0
    completed_course_count: int = 0
    total_video_count: int = 0
    completed_video_count: int = 0
    total_study_seconds: int = 0
    day_study_seconds: int = 0
    week_study_seconds: int = 0
    month_study_seconds: int = 0
    quarter_study_seconds: int = 0
    practice_count: int = 0
    graded_answer_count: int = 0
    correct_answer_count: int = 0
    last_active_at: datetime | None = None

    @property
    def accuracy_percent(self) -> int | None:
        """已判分题目的正确率（%）。没有判分记录时返回 None——不编造 0。"""
        if self.graded_answer_count <= 0:
            return None
        return round(self.correct_answer_count * 100 / self.graded_answer_count)

    def to_api(self) -> dict[str, Any]:
        return {
            "learningCourseCount": self.learning_course_count,
            "completedCourseCount": self.completed_course_count,
            "totalVideoCount": self.total_video_count,
            "completedVideoCount": self.completed_video_count,
            "totalStudySeconds": self.total_study_seconds,
            "dayStudySeconds": self.day_study_seconds,
            "weekStudySeconds": self.week_study_seconds,
            "monthStudySeconds": self.month_study_seconds,
            "quarterStudySeconds": self.quarter_study_seconds,
            "practiceCount": self.practice_count,
            "gradedAnswerCount": self.graded_answer_count,
            "correctAnswerCount": self.correct_answer_count,
            "accuracyPercent": self.accuracy_percent,
            "lastActiveAt": _iso_cn(self.last_active_at),
        }


@dataclass(frozen=True, slots=True)
class ProfileSummary:
    """「个人中心」的一份档案。

    字段与上游 `getMemberInfo` 对齐，但**只给本地 `student` 表里真实有的值**：
    手机号一律脱敏，档案类字段（昵称 / 班级 / 学校学号 / VIP / 头像）没填就是 `None`
    （前端显示「未绑定 / 未填写 / 普通学员」），**不编造**。
    """

    student_id: str
    mobile: str
    display_name: str | None = None
    role: str = "student"
    avatar: str | None = None
    sign: str | None = None
    vip_level: int = 0
    class_id: str | None = None
    school: str | None = None
    sid: str | None = None
    age: int | None = None
    disabled: bool = False
    login_times: int = 0
    last_login_at: datetime | None = None
    joined_at: datetime | None = None
    updated_at: datetime | None = None
    snapshot: LearningSnapshot = LearningSnapshot()

    def to_api(self) -> dict[str, Any]:
        return {
            # 学员编号：沿用旧字段名 accountId，前端「学员编号」一栏直接用它
            "accountId": self.student_id,
            "studentId": self.student_id,
            "displayName": self.display_name,
            "role": self.role,
            # 手机号：展示必须脱敏
            "mobile": self.mobile,
            "avatar": self.avatar,
            "sign": self.sign,
            "vipLevel": self.vip_level,
            "classId": self.class_id,
            "school": self.school,
            "sid": self.sid,
            "age": self.age,
            "disabled": self.disabled,
            "loginTimes": self.login_times,
            # student 表存的是中国本地时间，输出直接补 +08:00 偏移
            "lastLoginAt": iso_cn_naive(self.last_login_at),
            "joinedAt": iso_cn_naive(self.joined_at),
            "updatedAt": iso_cn_naive(self.updated_at),
            "learning": self.snapshot.to_api(),
        }


@dataclass(frozen=True, slots=True)
class KnowledgePoint:
    """一个可出题的知识点（本地 `video` 一条 = 上游的一个课时 / 知识点）。

    上游「选择知识点」那一排胶囊就是课程下的课时；本地没有独立的知识点表，
    用 `video` 承载：**课件正文 `content_md` 不外传**（决策 D-18 同源），
    只给标题 / 时长 / 摘要 / 有没有讲解内容。
    """

    video_id: str
    title: str
    duration_seconds: int = 0
    summary: str | None = None
    chapter_id: str | None = None
    chapter_title: str | None = None
    has_content: bool = False

    def to_api(self) -> dict[str, Any]:
        return {
            "videoId": self.video_id,
            "title": self.title,
            "durationSeconds": self.duration_seconds,
            "summary": self.summary,
            "chapterId": self.chapter_id,
            "chapterTitle": self.chapter_title,
            # 是否已有讲解内容：没有内容的视频后端出不了题，页面要提前提示
            "hasContent": self.has_content,
        }


@dataclass(frozen=True, slots=True)
class CourseKnowledge:
    """一门课的知识点列表（练习 / 考试页的「选择知识点」步骤用）。"""

    course_id: str
    course_title: str
    lesson_num: int = 0
    items: tuple[KnowledgePoint, ...] = ()

    def to_api(self) -> dict[str, Any]:
        return {
            "courseId": self.course_id,
            "courseTitle": self.course_title,
            "lessonNum": self.lesson_num,
            "total": len(self.items),
            "items": [item.to_api() for item in self.items],
        }


@dataclass(frozen=True, slots=True)
class PracticeRecord:
    """一条练习 / 考试记录（只列**已提交**的，口径见契约 §2.10）。"""

    practice_id: str
    session_type: str
    status: str
    course_title: str | None = None
    started_at: datetime | None = None
    submitted_at: datetime | None = None
    total_score: float | None = None
    full_score: float | None = None
    correct_count: int = 0
    question_count: int = 0

    def to_api(self) -> dict[str, Any]:
        return {
            "practiceId": self.practice_id,
            "sessionType": self.session_type,
            "courseTitle": self.course_title,
            "status": self.status,
            "startedAt": _iso_cn(self.started_at),
            "submittedAt": _iso_cn(self.submitted_at),
            "totalScore": self.total_score,
            "fullScore": self.full_score,
            "correctCount": self.correct_count,
            "questionCount": self.question_count,
        }


@dataclass(frozen=True, slots=True)
class LoginSession:
    """一次登录的结果：token + 学员信息。

    登录响应里**不回显口令**，手机号只给脱敏值。
    """

    token: str
    student: StudentAccount
    expires_in: int

    def to_api(self) -> dict[str, Any]:
        return {
            "token": self.token,
            "user": self.student.to_api(),
            "expiresIn": self.expires_in,
        }


@dataclass(frozen=True, slots=True)
class VideoProgress:
    """单个视频的我的观看进度（假视频占位联调，2026-12-14 组长批准）。

    口径与 `student_video_progress` 新三列一致：position = 播放器当前
    播放位置；total = 累计观看秒数（去重累加）；`completed` 是便捷字段
    （= `completed_at` 非空，章节考试 / 学情分析同口径）。
    """

    video_id: str
    position_seconds: int | None = None
    total_watch_seconds: int = 0
    last_watched_at: datetime | None = None
    completed_at: datetime | None = None

    @property
    def completed(self) -> bool:
        return self.completed_at is not None

    def to_api(self) -> dict[str, Any]:
        return {
            "videoId": self.video_id,
            "positionSeconds": self.position_seconds,
            "totalWatchSeconds": self.total_watch_seconds,
            "lastWatchedAt": _iso_cn(self.last_watched_at),
            "completedAt": _iso_cn(self.completed_at),
            "completed": self.completed,
        }


@dataclass(frozen=True, slots=True)
class LessonNote:
    """一节小节的笔记（2026-12-15 组长批准，决策 D-24）。

    每一小节一条：按 (student_id, video_id) upsert；`content_md` 存
    Markdown 源文本（空串等价于清空，落库为 NULL）；登录即可读写，
    不查购课 / VIP——VIP 到期后个人中心仍可查看导出。
    """

    video_id: str
    chapter_id: str | None = None
    content_md: str | None = None
    updated_at: datetime | None = None

    def to_api(self) -> dict[str, Any]:
        return {
            "videoId": self.video_id,
            "chapterId": self.chapter_id,
            "contentMd": self.content_md,
            "updatedAt": _iso_cn(self.updated_at),
        }


@dataclass(frozen=True, slots=True)
class LessonNoteSummary:
    """「我的笔记」列表条目：笔记 + 课程 / 章节 / 课时标题（展示与导出用）。"""

    video_id: str
    video_title: str
    chapter_id: str
    chapter_title: str
    course_id: str
    course_title: str
    content_md: str
    updated_at: datetime | None = None

    def to_api(self) -> dict[str, Any]:
        return {
            "videoId": self.video_id,
            "videoTitle": self.video_title,
            "chapterId": self.chapter_id,
            "chapterTitle": self.chapter_title,
            "courseId": self.course_id,
            "courseTitle": self.course_title,
            "contentMd": self.content_md,
            "updatedAt": _iso_cn(self.updated_at),
        }


@dataclass(frozen=True, slots=True)
class CourseVideoItem:
    """视频目录里的一节课（标题 / 时长 / 摘要来自 `video` 表，进度来自观看记录）。

    `summary` 与知识点列表同源（契约 §2.13）：章节考试用它出题，
    前端不必再为同一门课发两次请求。

    `watched_percent` / `exam_ready` 是**出题资格口径**（`watch_rules`）：
    观看不足 80% 的视频不给出题和考试，前端据此给「去观看」引导。
    """

    video_id: str
    title: str
    duration_seconds: int = 0
    summary: str | None = None
    watched_percent: int = 0
    exam_ready: bool = False
    progress: VideoProgress | None = None

    def to_api(self) -> dict[str, Any]:
        return {
            "videoId": self.video_id,
            "title": self.title,
            "durationSeconds": self.duration_seconds,
            "summary": self.summary,
            "watchedPercent": self.watched_percent,
            "examReady": self.exam_ready,
            "progress": self.progress.to_api() if self.progress else None,
        }


@dataclass(frozen=True, slots=True)
class CourseVideoChapter:
    """视频目录的一个章节（标题即课程章节名，前端假视频标题与它一致）。"""

    chapter_id: str
    chapter_title: str
    videos: tuple[CourseVideoItem, ...] = ()

    def to_api(self) -> dict[str, Any]:
        return {
            "chapterId": self.chapter_id,
            "chapterTitle": self.chapter_title,
            "videos": [video.to_api() for video in self.videos],
        }


@dataclass(frozen=True, slots=True)
class CourseVideoOutline:
    """一门课的视频目录 + 我的观看进度（**仅已购学员可见**，路由层鉴权）。"""

    course_id: str
    course_title: str
    chapters: tuple[CourseVideoChapter, ...] = ()

    def to_api(self) -> dict[str, Any]:
        return {
            "courseId": self.course_id,
            "courseTitle": self.course_title,
            "chapters": [chapter.to_api() for chapter in self.chapters],
        }
