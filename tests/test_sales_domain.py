"""domain 层单测：意图识别与分类引导状态机（SA-01）。"""

from __future__ import annotations

import pytest

from contexts.sales_assistant.domain.course_match import build_category_tree, filter_courses
from contexts.sales_assistant.domain.faq_query import build_search_query
from contexts.sales_assistant.domain.errors import SalesLeadInvalidError
from contexts.sales_assistant.domain.intent import detect_intent, detect_intent_from_history
from contexts.sales_assistant.domain.lead import build_lead, mask_wechat, normalize_phone
from contexts.sales_assistant.domain.ports import CourseCatalogPort, DialogueMemoryPort
from contexts.sales_assistant.domain.value_objects import (
    LEVEL1_CATEGORIES,
    CategoryTree,
    Course,
    GuidanceAction,
    Intent,
    IntentKind,
)
from shared.common.exception.codes import ErrorCode
from shared.common.util.string_util import mask_phone

TREE = CategoryTree(
    levels={
        "人工智能": ("机器学习", "深度学习"),
        "前端开发": ("Vue 开发", "React 开发"),
        "后端开发": ("Java 后端", "Go 后端"),
        "数据库开发": ("MySQL 运维",),
    }
)


def test_level1_categories_are_the_fixed_four() -> None:
    assert LEVEL1_CATEGORIES == ("人工智能", "前端开发", "后端开发", "数据库开发")


def test_vague_expression_asks_for_level1_without_guessing() -> None:
    intent = detect_intent("我想学编程，不知道选哪个方向", tree=TREE)

    assert intent.level1 is None
    assert intent.level2 is None
    assert intent.clarified is False
    assert intent.kind == IntentKind.UNCLEAR
    assert intent.action == GuidanceAction.ASK_LEVEL1


def test_level1_selected_asks_for_level2() -> None:
    intent = detect_intent("我想学人工智能", tree=TREE)

    assert intent.level1 == "人工智能"
    assert intent.level2 is None
    assert intent.clarified is False
    assert intent.action == GuidanceAction.ASK_LEVEL2


def test_level2_selected_recommends_courses() -> None:
    intent = detect_intent(
        "机器学习",
        previous=Intent(level1="人工智能"),
        tree=TREE,
    )

    assert intent.level1 == "人工智能"
    assert intent.level2 == "机器学习"
    assert intent.clarified is True
    assert intent.kind == IntentKind.COURSE_INTRO
    assert intent.action == GuidanceAction.RECOMMEND


def test_level2_alone_implies_its_level1() -> None:
    intent = detect_intent("我想了解机器学习", tree=TREE)

    assert (intent.level1, intent.level2) == ("人工智能", "机器学习")
    assert intent.action == GuidanceAction.RECOMMEND


def test_state_is_kept_across_turns_when_message_has_no_new_signal() -> None:
    previous = Intent(level1="人工智能", level2="机器学习", action=GuidanceAction.RECOMMEND)

    intent = detect_intent("有哪些课程", previous=previous, tree=TREE)

    assert (intent.level1, intent.level2) == ("人工智能", "机器学习")
    assert intent.action == GuidanceAction.RECOMMEND


def test_switching_level1_resets_level2() -> None:
    previous = Intent(level1="人工智能", level2="机器学习", action=GuidanceAction.RECOMMEND)

    intent = detect_intent("还是想看看前端", previous=previous, tree=TREE)

    assert intent.level1 == "前端开发"
    assert intent.level2 is None
    assert intent.action == GuidanceAction.ASK_LEVEL2


def test_uncertain_user_is_guided_to_teacher() -> None:
    intent = detect_intent("我也不确定选哪个", previous=Intent(level1="人工智能"), tree=TREE)

    assert intent.level1 == "人工智能"
    assert intent.level2 is None
    assert intent.action == GuidanceAction.ASK_TEACHER


def test_aliases_map_to_level1() -> None:
    assert detect_intent("我想做前端页面", tree=TREE).level1 == "前端开发"
    assert detect_intent("想学 mysql", tree=TREE).level1 == "数据库开发"


def test_ambiguous_technology_is_not_guessed() -> None:
    # Python 可能指人工智能也可能指后端，不做映射，交给追问（FR-001 :350）
    assert detect_intent("想学 Python", tree=TREE).level1 is None


def test_ascii_alias_does_not_match_inside_another_word() -> None:
    # "django" 里的 go 不算后端信号
    assert detect_intent("我想学 django", tree=TREE).level1 is None


def test_enrollment_question_answers_faq() -> None:
    intent = detect_intent("报名流程是什么", tree=TREE)

    assert intent.kind == IntentKind.ENROLLMENT
    assert intent.action == GuidanceAction.ANSWER_FAQ


def test_study_question_answers_faq() -> None:
    intent = detect_intent("这个可以自学吗", tree=TREE)

    assert intent.kind == IntentKind.STUDY
    assert intent.action == GuidanceAction.ANSWER_FAQ


def test_level1_without_any_course_reports_no_match() -> None:
    intent = detect_intent("我想学人工智能", tree=CategoryTree())

    assert intent.level1 == "人工智能"
    assert intent.action == GuidanceAction.NO_MATCH


def test_replay_history_restores_multi_turn_state() -> None:
    intent = detect_intent_from_history(["我想学编程", "人工智能", "机器学习"], tree=TREE)

    assert (intent.level1, intent.level2) == ("人工智能", "机器学习")
    assert intent.clarified is True


def test_intent_api_shape_matches_contract() -> None:
    payload = Intent(level1="人工智能", level2="机器学习").to_api()

    assert payload == {"level1": "人工智能", "level2": "机器学习", "clarified": True}


# ---------------------------------------------------------------- SA-03 课程匹配


def _course(course_id: str, level1: str | None, level2: str | None) -> Course:
    return Course(
        course_id=course_id,
        title=f"课程 {course_id}",
        duration_seconds=5400,
        subject_level1=level1,
        subject_level2=level2,
    )


def test_build_category_tree_keeps_fixed_level1_and_dedupes_level2() -> None:
    tree = build_category_tree(
        [
            _course("c1", "人工智能", "机器学习"),
            _course("c2", "人工智能", "机器学习"),
            _course("c3", "人工智能", "深度学习"),
            _course("c4", "前端开发", "Vue 开发"),
        ]
    )

    assert list(tree.levels) == list(LEVEL1_CATEGORIES)
    assert tree.level2_options("人工智能") == ("机器学习", "深度学习")
    assert tree.level2_options("前端开发") == ("Vue 开发",)
    assert tree.level2_options("数据库开发") == ()


def test_build_category_tree_skips_dirty_rows() -> None:
    tree = build_category_tree(
        [
            _course("c1", None, "机器学习"),
            _course("c2", "人工智能", None),
            _course("c3", "未知方向", "随便"),
            _course("c4", "人工智能", "机器学习"),
        ]
    )

    assert tree.level2_options("人工智能") == ("机器学习",)
    assert "未知方向" not in tree.levels


def test_filter_courses_matches_level1_and_level2() -> None:
    courses = [
        _course("c1", "人工智能", "机器学习"),
        _course("c2", "人工智能", "深度学习"),
        _course("c3", "前端开发", "Vue 开发"),
    ]

    result = filter_courses(courses, "人工智能", "机器学习")

    assert [course.course_id for course in result] == ["c1"]


def test_filter_courses_returns_empty_list_when_no_match() -> None:
    courses = [_course("c1", "人工智能", "机器学习")]

    assert filter_courses(courses, "人工智能", "自然语言处理") == []
    assert filter_courses(courses, "数据库开发", "MySQL 运维") == []


def test_filter_courses_requires_both_levels() -> None:
    courses = [_course("c1", "人工智能", "机器学习")]

    assert filter_courses(courses, "人工智能", None) == []
    assert filter_courses(courses, None, "机器学习") == []


# ---------------------------------------------------------------- SA-02 留资校验与脱敏


def test_build_lead_accepts_phone_only_and_normalizes_digits() -> None:
    lead = build_lead(phone="138-1234-5678", intent_direction=" 人工智能 ", remark="  ")

    assert lead.phone == "13812345678"
    assert lead.wechat is None
    assert lead.intent_direction == "人工智能"
    assert lead.remark is None


def test_build_lead_accepts_wechat_only() -> None:
    lead = build_lead(wechat=" mbz_helper ")

    assert lead.phone is None
    assert lead.wechat == "mbz_helper"


def test_build_lead_without_any_contact_raises_50002() -> None:
    with pytest.raises(SalesLeadInvalidError) as excinfo:
        build_lead(phone="  ", wechat=None)

    assert excinfo.value.code == ErrorCode.SALES_LEAD_INVALID
    assert excinfo.value.http_status == 422


def test_build_lead_rejects_malformed_phone() -> None:
    with pytest.raises(SalesLeadInvalidError):
        build_lead(phone="123")


def test_build_lead_rejects_too_short_wechat() -> None:
    with pytest.raises(SalesLeadInvalidError):
        build_lead(wechat="a")


def test_lead_masked_contact_hides_raw_values() -> None:
    lead = build_lead(phone="13812345678", wechat="mbz_helper")

    masked = lead.masked_contact

    assert "13812345678" not in masked
    assert "mbz_helper" not in masked
    assert "138****5678" in masked


def test_phone_masking_covers_plain_and_separated_input() -> None:
    assert mask_phone("13812345678") == "138****5678"
    assert normalize_phone("138-1234-5678") == "13812345678"
    assert mask_wechat("ab") == "**"


# ---------------------------------------------------------------- 端口


def test_ports_are_runtime_checkable() -> None:
    class FakeCatalog:
        def get_tree(self, *, conversation_id: str) -> CategoryTree:
            return CategoryTree()

        def list_courses(self, level1: str | None = None) -> list[Course]:
            return []

    class FakeMemory:
        def append(self, session_id: str, role: str, content: str) -> None:
            return None

        def history(self, session_id: str) -> list:
            return []

    assert isinstance(FakeCatalog(), CourseCatalogPort)
    assert isinstance(FakeMemory(), DialogueMemoryPort)
    assert not isinstance(object(), CourseCatalogPort)


def test_confirm_answer_advances_to_courses_when_only_one_level2() -> None:
    # 数据库开发 → 只有"MySQL 运维"一个细分，用户答"就这个"应直接给课程，不能停在追问
    previous = Intent(level1="数据库开发", action=GuidanceAction.ASK_LEVEL2)

    for answer in ("就这个", "了解", "对", "好", "可以！"):
        intent = detect_intent(answer, previous=previous, tree=TREE)
        assert intent.level2 == "MySQL 运维", answer
        assert intent.action == GuidanceAction.RECOMMEND, answer


def test_confirm_does_not_swallow_questions() -> None:
    # "可以试听吗" 整句不等于"可以"，不能被当成确认
    intent = detect_intent("可以试听吗？", tree=TREE)

    assert intent.kind == IntentKind.ENROLLMENT
    assert intent.action == GuidanceAction.ANSWER_FAQ


def test_unrelated_message_clarifies_instead_of_repeating() -> None:
    previous = Intent(level1="数据库开发", action=GuidanceAction.ASK_LEVEL2)

    intent = detect_intent("手机壳", previous=previous, tree=TREE)

    assert intent.level1 == "数据库开发"
    assert intent.action == GuidanceAction.CLARIFY
    assert intent.kind == IntentKind.UNCLEAR


def test_confirm_clarify_chain_reaches_courses() -> None:
    # 复现线上那条对话：数据库 → 手机壳 → 就这个
    state = detect_intent_from_history(["数据库", "手机壳", "就这个"], tree=TREE)

    assert state.level1 == "数据库开发"
    assert state.level2 == "MySQL 运维"
    assert state.action == GuidanceAction.RECOMMEND


def test_invalid_mobile_phone_is_rejected() -> None:
    with pytest.raises(SalesLeadInvalidError):
        build_lead(phone="111111111dfa")

    with pytest.raises(SalesLeadInvalidError):
        build_lead(phone="11111111111")

    # 合法号码与带分隔符的写法仍然通过
    assert build_lead(phone="138-1234-5678").phone == "13812345678"


# ---------------------------------------------------------------- FAQ 检索句改写（SA-13）


def test_short_follow_up_borrows_previous_question() -> None:
    query = build_search_query("那服务多久", ["课程有效期 24 个月是什么意思？服务多久？"])

    assert "课程有效期" in query
    assert "那服务多久" in query


def test_deictic_follow_up_borrows_previous_question() -> None:
    assert "学费" in build_search_query("这个怎么收费", ["学费多少钱？怎么收费？"])


def test_complete_question_is_not_rewritten() -> None:
    text = "报名流程是怎样的？需要准备什么材料"

    assert build_search_query(text, ["课程有效期 24 个月是什么意思？"]) == text


def test_rewrite_without_history_returns_message() -> None:
    assert build_search_query("那服务多久", []) == "那服务多久"
