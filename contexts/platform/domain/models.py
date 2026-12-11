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
from shared.common.util.date_util import to_cn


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
class CategoryNode:
    """分类导航节点：一级分类 + 它的二级分类。"""

    level1: str
    children: tuple[str, ...] = ()

    def to_api(self) -> dict[str, Any]:
        return {"level1": self.level1, "children": list(self.children)}


@dataclass(frozen=True, slots=True)
class DemoAccount:
    """演示账号。

    `password` 是**明文演示口令**：需求方明确要求不引入密码哈希，登录页上也要直接展示，
    因此这个字段会跟着 `/auth/demo-accounts` 一起返回（仅演示环境）。

    `student_id` 是这个账号在本地学习数据里的学员 id：本地**没有学员表**
    （2026-12-11 用户决定），演示账号直接映射到 `student_video_progress.student_id`
    用的 `stu_1001`。映射不上时为 `None`，此时「我的课程 / 个人中心」如实显示为空。
    """

    account_id: str
    username: str
    display_name: str
    role: str
    password: str
    student_id: str | None = None

    def to_api(self) -> dict[str, Any]:
        return {
            "accountId": self.account_id,
            "username": self.username,
            "displayName": self.display_name,
            "role": self.role,
            # 演示环境故意公开口令，方便一键填充；正式环境绝不能这样返回
            "password": self.password,
            # 账号 → 本地学员 id 的映射（本地没有学员表，只有这一个映射关系）
            "studentId": self.student_id,
        }


@dataclass(frozen=True, slots=True)
class LoginStat:
    """演示账号的登录统计（进程内计数，重启即清零——演示数据）。"""

    times: int = 0
    last_login_at: datetime | None = None

    def to_api(self) -> dict[str, Any]:
        return {
            "times": self.times,
            "lastLoginAt": _iso_cn(self.last_login_at),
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

    上游 `getMemberInfo` 的字段里，本地能给出真实值的只有一部分：
    昵称 / 学员编号 / 登录次数 / 学习时长 / 活跃时间等；
    手机号、班级、学校学号、VIP 等级、头像等本地**没有数据源**，
    一律给 `None`（前端显示「未绑定 / 未填写 / 普通学员」），不编造。
    """

    account_id: str
    username: str
    display_name: str
    role: str
    student_id: str | None = None
    mobile: str | None = None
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
            "accountId": self.account_id,
            "username": self.username,
            "displayName": self.display_name,
            "role": self.role,
            "studentId": self.student_id,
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
            "lastLoginAt": _iso_cn(self.last_login_at),
            "joinedAt": _iso_cn(self.joined_at),
            "updatedAt": _iso_cn(self.updated_at),
            "learning": self.snapshot.to_api(),
        }


@dataclass(frozen=True, slots=True)
class LoginSession:
    """一次登录的结果：token + 账号信息。

    登录响应里**不回显口令**。
    """

    token: str
    account: DemoAccount
    expires_in: int

    def to_api(self) -> dict[str, Any]:
        return {
            "token": self.token,
            "user": {
                "accountId": self.account.account_id,
                "username": self.account.username,
                "displayName": self.account.display_name,
                "role": self.account.role,
            },
            "expiresIn": self.expires_in,
        }
