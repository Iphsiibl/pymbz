"""infrastructure 层单测：课程目录、仓储、记忆与话术适配器（SA-06 / SA-07）。"""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from contexts.sales_assistant.domain.ports import DialogueTurn, LeadDraft, ReplyRequest
from contexts.sales_assistant.domain.value_objects import (
    CategoryTree,
    Course,
    GuidanceAction,
    Intent,
    IntentKind,
)
from contexts.sales_assistant.infrastructure.catalog import CategoryTreeCache, SqlCourseCatalog
from contexts.sales_assistant.infrastructure.memory import MemoryStoreAdapter
from contexts.sales_assistant.infrastructure.reply import (
    FORBIDDEN_TERMS,
    LLMReplyComposer,
    build_prompt,
    fallback_reply,
    reply_is_acceptable,
)
from contexts.sales_assistant.infrastructure.repository import (
    SqlConversationRepository,
    SqlLeadRepository,
)
from shared.common.enums import LeadFollowStatus, MessageRole, MessageSource
from shared.infrastructure.db.models import (
    Chapter,
    ConversationMessage,
    Lead,
    Video,
)
from shared.infrastructure.db.models import (
    Course as CourseModel,
)
from shared.infrastructure.llm.fake_adapter import FakeLLMAdapter

ML_COURSE = Course(
    course_id="course_001",
    title="机器学习入门",
    duration_seconds=3300,
    description="从零入门机器学习",
    subject_level1="人工智能",
    subject_level2="机器学习",
)


def _seed(session: Session) -> None:
    session.add_all(
        [
            CourseModel(
                course_id="course_001",
                title="机器学习入门",
                subject_level1="人工智能",
                subject_level2="机器学习",
                description="从零入门机器学习",
            ),
            CourseModel(
                course_id="course_002",
                title="深度学习实战",
                subject_level1="人工智能",
                subject_level2="深度学习",
                description="CNN 与 RNN",
            ),
            CourseModel(
                course_id="course_003",
                title="Vue 开发",
                subject_level1="前端开发",
                subject_level2="Vue 开发",
                description="组件与状态管理",
            ),
            Chapter(chapter_id="chap_001", course_id="course_001", title="第 1 章"),
        ]
    )
    session.flush()
    session.add_all(
        [
            Video(
                video_id="vid_01",
                chapter_id="chap_001",
                course_id="course_001",
                title="1.1 概述",
                duration_seconds=1500,
            ),
            Video(
                video_id="vid_02",
                chapter_id="chap_001",
                course_id="course_001",
                title="1.2 过拟合",
                duration_seconds=1800,
            ),
            Video(
                video_id="vid_03",
                chapter_id="chap_001",
                course_id="course_001",
                title="1.3 指标",
                duration_seconds=2100,
            ),
        ]
    )
    session.commit()


# ---------------------------------------------------------------- SA-06 课程目录


def test_list_courses_pushes_level1_filter_into_sql(session: Session) -> None:
    _seed(session)
    catalog = SqlCourseCatalog(session, cache=CategoryTreeCache())

    courses = catalog.list_courses("人工智能")

    assert [course.course_id for course in courses] == ["course_001", "course_002"]
    assert all(isinstance(course, Course) for course in courses)
    assert all(course.subject_level1 == "人工智能" for course in courses)


def test_list_courses_on_empty_table_returns_empty_list(session: Session) -> None:
    catalog = SqlCourseCatalog(session, cache=CategoryTreeCache())

    assert catalog.list_courses() == []
    assert catalog.list_courses("人工智能") == []
    assert catalog.get_tree(conversation_id="conv_empty").level2_options("人工智能") == ()


def test_course_duration_is_summed_from_videos(session: Session) -> None:
    _seed(session)
    catalog = SqlCourseCatalog(session, cache=CategoryTreeCache())

    ml = catalog.list_courses("人工智能")[0]
    no_video = catalog.list_courses("前端开发")[0]

    assert ml.duration_seconds == 5400  # 1500 + 1800 + 2100
    assert no_video.duration_seconds == 0  # 没有视频不编造时长


def test_tree_is_built_from_courses_and_cached_per_conversation(session: Session) -> None:
    _seed(session)
    catalog = SqlCourseCatalog(session, cache=CategoryTreeCache())

    first = catalog.get_tree(conversation_id="conv_1")
    second = catalog.get_tree(conversation_id="conv_1")

    assert first is second
    assert catalog.tree_load_count == 1
    assert first.level2_options("人工智能") == ("机器学习", "深度学习")


def test_new_conversation_reuses_snapshot_within_ttl(session: Session) -> None:
    _seed(session)
    catalog = SqlCourseCatalog(session, cache=CategoryTreeCache(ttl_seconds=300))

    catalog.get_tree(conversation_id="conv_1")
    catalog.get_tree(conversation_id="conv_2")

    assert catalog.tree_load_count == 1


def test_snapshot_is_reloaded_after_ttl(session: Session) -> None:
    _seed(session)
    now = [0.0]
    cache = CategoryTreeCache(ttl_seconds=10, clock=lambda: now[0])
    catalog = SqlCourseCatalog(session, cache=cache)

    catalog.get_tree(conversation_id="conv_1")
    now[0] = 100.0
    catalog.get_tree(conversation_id="conv_2")

    assert catalog.tree_load_count == 2


def test_cache_can_be_invalidated() -> None:
    cache = CategoryTreeCache()
    cache.put("conv_1", CategoryTree(levels={"人工智能": ("机器学习",)}))

    assert cache.get("conv_1") is not None

    cache.clear()
    assert cache.get("conv_1") is None


# ---------------------------------------------------------------- SA-07 仓储


def test_conversation_repository_writes_two_messages_with_sales_source(session: Session) -> None:
    repo = SqlConversationRepository(session)

    repo.append_pair(
        conversation_id="conv_1",
        user_id=None,
        user_message="我想学编程",
        assistant_message="我们有四个方向……",
    )

    rows = session.execute(select(ConversationMessage)).scalars().all()
    assert len(rows) == 2
    assert {row.role for row in rows} == {MessageRole.USER, MessageRole.ASSISTANT}
    assert {row.source for row in rows} == {MessageSource.SALES}
    assert {row.message for row in rows} == {"我想学编程", "我们有四个方向……"}
    assert all(row.conversation_id == "conv_1" for row in rows)
    assert all(row.message_id.startswith("msg_") for row in rows)


def test_lead_repository_persists_plaintext_phone(session: Session) -> None:
    repo = SqlLeadRepository(session)
    draft = LeadDraft(
        phone="13812345678",
        wechat=None,
        intent_direction="人工智能",
        remark="希望周末班",
        conversation_id="conv_1",
    )

    record = repo.create(draft)

    row = session.get(Lead, record.lead_id)
    assert row is not None
    assert row.lead_id.startswith("lead_")
    assert row.phone == "13812345678"  # 落库明文，展示才脱敏
    assert row.source == "sales_chat"
    assert row.follow_status == LeadFollowStatus.NEW
    assert record.created_at == row.created_at


# ---------------------------------------------------------------- 运行期记忆


def test_memory_adapter_roundtrips_dialogue_turns() -> None:
    memory = MemoryStoreAdapter()

    memory.append("conv_1", "user", "你好")
    memory.append("conv_1", "assistant", "你好，我是课程顾问")

    assert list(memory.history("conv_1")) == [
        DialogueTurn(role="user", content="你好"),
        DialogueTurn(role="assistant", content="你好，我是课程顾问"),
    ]
    assert list(memory.history("conv_2")) == []


# ---------------------------------------------------------------- 话术适配器


def _request(
    *,
    action: GuidanceAction,
    kind: IntentKind = IntentKind.CATEGORY_GUIDE,
    level1: str | None = None,
    level2: str | None = None,
    courses: tuple[Course, ...] = (),
    tree: CategoryTree | None = None,
) -> ReplyRequest:
    intent = Intent(level1=level1, level2=level2, kind=kind, action=action)
    return ReplyRequest(intent=intent, courses=courses, tree=tree or CategoryTree(), history=())


RECOMMEND_REQUEST = _request(
    action=GuidanceAction.RECOMMEND,
    kind=IntentKind.COURSE_INTRO,
    level1="人工智能",
    level2="机器学习",
    courses=(ML_COURSE,),
)


class ExplodingLLM:
    """模拟 LLM 不可用。"""

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        self.calls += 1
        raise RuntimeError("llm down")

    def complete_json(self, prompt: str, *, system: str | None = None, schema=None) -> dict:
        raise RuntimeError("llm down")


def test_composer_returns_llm_text_when_it_passes_rules() -> None:
    llm = FakeLLMAdapter(
        responses=["人工智能方向的机器学习有《机器学习入门》这门课，讲监督学习与模型评估。"]
    )

    result = LLMReplyComposer(llm).compose(RECOMMEND_REQUEST)

    assert result.degraded is False
    assert "《机器学习入门》" in result.text
    assert llm.call_count == 1


def test_composer_falls_back_when_reply_mentions_price_or_duration() -> None:
    llm = FakeLLMAdapter(responses=["这门课课时 90 分钟，价格 1999 元，很划算。"])

    result = LLMReplyComposer(llm).compose(RECOMMEND_REQUEST)

    assert result.degraded is True
    assert not any(term in result.text for term in FORBIDDEN_TERMS)


def test_composer_falls_back_when_reply_invents_a_course() -> None:
    llm = FakeLLMAdapter(responses=["推荐你学《人工智能大师班》，零基础也能上手。"])

    result = LLMReplyComposer(llm).compose(RECOMMEND_REQUEST)

    assert result.degraded is True
    assert "大师班" not in result.text


def test_composer_retries_once_then_degrades() -> None:
    llm = ExplodingLLM()

    result = LLMReplyComposer(llm).compose(RECOMMEND_REQUEST)

    assert result.degraded is True
    assert llm.calls == 2
    assert "机器学习入门" in result.text


def test_empty_llm_output_is_rejected() -> None:
    # FakeLLMAdapter 默认返回 "{}"，长度不足 4
    result = LLMReplyComposer(FakeLLMAdapter()).compose(RECOMMEND_REQUEST)

    assert result.degraded is True


def test_reply_rule_requires_course_name_in_recommend_scene() -> None:
    assert reply_is_acceptable("我们有课，快来报名吧。", RECOMMEND_REQUEST) is False
    assert reply_is_acceptable("《机器学习入门》讲监督学习。", RECOMMEND_REQUEST) is True
    # 其它场景不强制出现课程名
    assert reply_is_acceptable("你想了解哪个方向？", _request(action=GuidanceAction.ASK_LEVEL1))


def test_fallback_replies_cover_every_action_without_forbidden_terms() -> None:
    tree = CategoryTree(levels={"人工智能": ("机器学习", "深度学习")})
    requests = [
        _request(action=GuidanceAction.ASK_LEVEL1),
        _request(action=GuidanceAction.ASK_LEVEL2, level1="人工智能", tree=tree),
        _request(action=GuidanceAction.ASK_TEACHER, level1="人工智能"),
        _request(action=GuidanceAction.NO_MATCH, level1="数据库开发"),
        _request(action=GuidanceAction.ANSWER_FAQ, kind=IntentKind.ENROLLMENT),
        _request(action=GuidanceAction.ANSWER_FAQ, kind=IntentKind.STUDY),
        _request(action=GuidanceAction.RECOMMEND, level1="人工智能", level2="机器学习"),
    ]

    for request in requests:
        text = fallback_reply(request)
        assert len(text) >= 4
        assert not any(term in text for term in FORBIDDEN_TERMS)


def test_fallback_texts_are_specific_per_action() -> None:
    tree = CategoryTree(levels={"人工智能": ("机器学习", "深度学习")})

    assert "四个方向" in fallback_reply(_request(action=GuidanceAction.ASK_LEVEL1))
    assert "机器学习" in fallback_reply(
        _request(action=GuidanceAction.ASK_LEVEL2, level1="人工智能", tree=tree)
    )
    assert "暂时没有可推荐的课程" in fallback_reply(
        _request(action=GuidanceAction.NO_MATCH, level1="数据库开发")
    )
    assert "自学" in fallback_reply(
        _request(action=GuidanceAction.ANSWER_FAQ, kind=IntentKind.STUDY)
    )
    assert "老师" in fallback_reply(_request(action=GuidanceAction.ASK_TEACHER, level1="人工智能"))


def test_prompt_includes_recent_history_tail() -> None:
    request = ReplyRequest(
        intent=Intent(level1="人工智能", action=GuidanceAction.ASK_LEVEL2),
        courses=(),
        tree=CategoryTree(levels={"人工智能": ("机器学习",)}),
        history=tuple(DialogueTurn(role="user", content=f"第{i}句") for i in range(8)),
    )

    prompt = build_prompt(request)

    assert "最近对话" in prompt
    assert "第1句" not in prompt  # 只带最近 6 条
    assert "第7句" in prompt


def test_ask_level2_without_options_falls_back_to_no_course_text() -> None:
    text = fallback_reply(_request(action=GuidanceAction.ASK_LEVEL2, level1="人工智能"))

    assert "暂时没有可推荐的课程" in text


def test_prompt_lists_courses_and_forbids_invention() -> None:
    prompt = build_prompt(RECOMMEND_REQUEST)

    assert "机器学习入门" in prompt
    assert "不得新增" in prompt
    assert "不要编造任何课程名" in build_prompt(_request(action=GuidanceAction.ASK_LEVEL1))


@pytest.mark.parametrize("action", list(GuidanceAction))
def test_prompt_supports_every_action(action: GuidanceAction) -> None:
    prompt = build_prompt(_request(action=action))

    assert "本轮该做的事" in prompt
