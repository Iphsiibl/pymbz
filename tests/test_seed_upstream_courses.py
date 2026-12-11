"""种子脚本的上游快照装载逻辑单测（组长维护）。

不碰数据库：只验证「四页合并 → 按 id 去重 → 字段如实搬运」这几件事。
"""

from __future__ import annotations

from scripts.seed import (
    UPSTREAM_COVER_FILES,
    UPSTREAM_SNAPSHOT_PATHS,
    load_upstream_courses,
)


def test_snapshot_covers_all_four_upstream_pages() -> None:
    """四页快照文件都在仓库里。"""
    assert len(UPSTREAM_SNAPSHOT_PATHS) == 4
    assert all(path.exists() for path in UPSTREAM_SNAPSHOT_PATHS)


def test_four_pages_deduplicate_to_32_courses() -> None:
    """上游四页共 38 条记录，按课程 id 去重后 32 门。

    重复的 6 条是 JavaSE 六部分——它们在第 1 / 2 / 3 页各出现两次。
    """
    rows = load_upstream_courses()

    assert len(rows) == 32
    course_ids = [str(row["course_id"]) for row in rows]
    assert len(set(course_ids)) == 32


def test_loaded_courses_keep_upstream_titles_and_numbers() -> None:
    """课程名 / 课时数 / 时长原样取用，不改一个字。"""
    rows = {str(row["course_id"]): row for row in load_upstream_courses()}

    transformer = rows["1947866074820304898"]
    assert transformer["title"] == "第五模块: Transformer热身赛"
    assert transformer["lesson_num"] == 8
    assert transformer["duration_seconds"] == 5293

    # 上游写法不统一（半角冒号 / 无空格）——照抄，不"修正"
    assert rows["1947866074820304898"]["title"].endswith("Transformer热身赛")
    assert rows["1473766052925063170"]["title"] == "JavaSE第五部分"
    assert rows["1473766052560158722"]["title"] == "JavaSE 第一部分"


def test_null_upstream_duration_stays_none() -> None:
    """MYSQL技术的上游 duration 是 null——如实存 None，不编造 0。"""
    rows = {str(row["course_id"]): row for row in load_upstream_courses()}

    assert rows["1928275357156421633"]["title"] == "MYSQL技术"
    assert rows["1928275357156421633"]["duration_seconds"] is None
    assert rows["1928275357156421633"]["lesson_num"] == 20


def test_every_course_has_a_cover_and_category() -> None:
    """32 门课都有本地封面与分类名。"""
    rows = load_upstream_courses()

    assert set(UPSTREAM_COVER_FILES) == {str(row["course_id"]) for row in rows}
    for row in rows:
        assert row["cover_url"], row["title"]
        assert row["subject_level1"], row["title"]
        assert row["subject_level2"], row["title"]
        assert row["listed"] is True


def test_inferred_categories_are_marked_in_overrides() -> None:
    """两门课的一级 / 二级分类是推断值，必须在 override 表里登记。"""
    from scripts.seed import (
        UPSTREAM_SUBJECT_NAME_OVERRIDES,
        UPSTREAM_SUBJECT_PARENT_NAME_OVERRIDES,
    )

    rows = {str(row["course_id"]): row for row in load_upstream_courses()}

    # 第十一模块 LangChain：二级分类 id 不在上游树 → 推断为大模型应用开发岗
    assert "1934275036071505921" in UPSTREAM_SUBJECT_NAME_OVERRIDES
    assert rows["2033792899345473538"]["subject_level2"] == "大模型应用开发岗"

    # 每章作业详解：父分类 id 是上游老分类树 → 推断为后端开发
    assert "1514842693166444546" in UPSTREAM_SUBJECT_PARENT_NAME_OVERRIDES
    assert rows["1507211985778499586"]["subject_level1"] == "后端开发"
