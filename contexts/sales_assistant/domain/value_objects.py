"""营销领域的值对象。

只依赖标准库：domain 层不得 import shared.infrastructure / application / interface。
业务判断全部用这些 dataclass，**不要把 ORM 对象当业务对象**（决策 D-10）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

# 一级分类固定四个（需求书 FR-001 :347），不随课程表数据变化；
# 二级分类才来自 course.subject_level2 去重（决策 D-14）。
LEVEL1_CATEGORIES: tuple[str, ...] = ("人工智能", "前端开发", "后端开发", "数据库开发")


class IntentKind(StrEnum):
    """咨询意图（需求书 §7.1.3 :281-285 的四类 + 模糊态）。"""

    CATEGORY_GUIDE = "category_guide"  # 分类引导
    COURSE_INTRO = "course_intro"  # 课程介绍
    ENROLLMENT = "enrollment"  # 报名与就业咨询
    STUDY = "study"  # 学习咨询
    UNCLEAR = "unclear"  # 模糊意向，需追问澄清


class GuidanceAction(StrEnum):
    """本轮该做什么——分类引导状态机的输出。"""

    ASK_LEVEL1 = "ask_level1"  # 追问一级分类
    ASK_LEVEL2 = "ask_level2"  # 追问二级分类
    ASK_TEACHER = "ask_teacher"  # 用户不确定 → 引导找老师咨询
    RECOMMEND = "recommend"  # 已定位二级分类 → 查课程并推荐
    ANSWER_FAQ = "answer_faq"  # 报名/就业/学习类咨询
    NO_MATCH = "no_match"  # 该方向暂无课程 → 如实告知并引导留资


@dataclass(frozen=True, slots=True)
class Intent:
    """一次对话后的意向状态（可跨轮保持）。"""

    level1: str | None = None
    level2: str | None = None
    kind: IntentKind = IntentKind.UNCLEAR
    action: GuidanceAction = GuidanceAction.ASK_LEVEL1

    @property
    def clarified(self) -> bool:
        """是否已定位到二级分类（契约 intent.clarified 的口径）。"""
        return self.level2 is not None

    def to_api(self) -> dict[str, Any]:
        """契约 §2.2 的 intent 结构，字段名 camelCase。"""
        return {
            "level1": self.level1,
            "level2": self.level2,
            "clarified": self.clarified,
        }


@dataclass(frozen=True, slots=True)
class Course:
    """课程（来自 course 表，不编造）。"""

    course_id: str
    title: str
    duration_seconds: int = 0
    description: str | None = None
    cover: str | None = None
    subject_level1: str | None = None
    subject_level2: str | None = None

    def to_api(self) -> dict[str, Any]:
        """契约 §2.2 的 courses[] 结构。

        durationSeconds 必须返回（ACC-002 :1122、决策 D-11），
        但 reply 话术里不得提课时与价格——两件事分开。
        """
        return {
            "courseId": self.course_id,
            "title": self.title,
            "durationSeconds": self.duration_seconds,
            "cover": self.cover,
            "description": self.description,
        }


@dataclass(frozen=True, slots=True)
class CategoryTree:
    """分类树：一级 → 二级列表（二级来自课程表去重，决策 D-14）。"""

    levels: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def level2_options(self, level1: str | None) -> tuple[str, ...]:
        if not level1:
            return ()
        return self.levels.get(level1, ())

    def level1_of(self, level2: str) -> str | None:
        for level1, options in self.levels.items():
            if level2 in options:
                return level1
        return None

    def all_level2(self) -> tuple[tuple[str, str], ...]:
        """所有 (一级, 二级) 组合，供未给一级时反查。"""
        return tuple(
            (level1, level2) for level1, options in self.levels.items() for level2 in options
        )
