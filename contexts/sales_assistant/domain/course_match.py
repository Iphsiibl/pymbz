"""课程分类树与课程筛选（SA-03，纯函数）。

口径（决策 D-14）：
- 一级分类固定四个（`LEVEL1_CATEGORIES`），不随课程表数据变化；
- 二级分类来自 `course.subject_level2` 去重；
- 无匹配课程返回**空列表**，不抛异常——由应用层如实告知并引导留资（ACC-014）。
"""

from __future__ import annotations

from collections.abc import Sequence

from contexts.sales_assistant.domain.value_objects import (
    LEVEL1_CATEGORIES,
    CategoryTree,
    Course,
)


def build_category_tree(courses: Sequence[Course]) -> CategoryTree:
    """按课程数据构建分类树：一级固定四个，二级去重并保持首次出现顺序。"""
    buckets: dict[str, list[str]] = {level1: [] for level1 in LEVEL1_CATEGORIES}
    for course in courses:
        level1 = course.subject_level1
        level2 = course.subject_level2
        # 脏数据（缺分类 / 一级不在固定四个里）不进分类树，避免把错误分类引导给用户
        if not level1 or not level2 or level1 not in buckets:
            continue
        if level2 not in buckets[level1]:
            buckets[level1].append(level2)
    return CategoryTree(levels={level1: tuple(options) for level1, options in buckets.items()})


def filter_courses(
    courses: Sequence[Course],
    level1: str | None,
    level2: str | None,
) -> list[Course]:
    """按一级 + 二级筛课程。缺任一条件或无匹配都返回空列表。"""
    if not level1 or not level2:
        return []
    return [
        course
        for course in courses
        if course.subject_level1 == level1 and course.subject_level2 == level2
    ]
