"""infrastructure 层单测：课程目录、仓储、记忆与话术适配器（SA-06 / SA-07）。"""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from contexts.sales_assistant.domain.ports import (
    DialogueTurn,
    FaqHit,
    LeadDraft,
    ReplyRequest,
)
from contexts.sales_assistant.domain.value_objects import (
    CategoryTree,
    Course,
    GuidanceAction,
    Intent,
    IntentKind,
)
from contexts.sales_assistant.infrastructure.catalog import CategoryTreeCache, SqlCourseCatalog
from contexts.sales_assistant.infrastructure.faq_index import FaqItem, LocalFaqIndex
from contexts.sales_assistant.infrastructure.memory import MemoryStoreAdapter
from contexts.sales_assistant.infrastructure.reply import (
    FORBIDDEN_TERMS,
    LLMReplyComposer,
    _digits,
    build_prompt,
    fallback_reply,
    reply_is_acceptable,
)
from contexts.sales_assistant.infrastructure.repository import (
    SqlConversationRepository,
    SqlLeadRepository,
)
from shared.common.enums import LeadFollowStatus, MessageRole, MessageSource
from shared.common.exception import LLMUnavailableError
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


def test_list_courses_maps_cover_url_to_api(session: Session) -> None:
    """课程封面来自 course.cover_url，需透传到 courses[].cover 供卡片展示。"""
    _seed(session)
    course = session.execute(
        select(CourseModel).where(CourseModel.course_id == "course_001")
    ).scalar_one()
    course.cover_url = "/covers/upstream/c1-transformer.jpg"
    session.commit()
    catalog = SqlCourseCatalog(session, cache=CategoryTreeCache())

    ml = catalog.list_courses("人工智能")[0]

    assert ml.cover == "/covers/upstream/c1-transformer.jpg"
    assert ml.to_api()["cover"] == "/covers/upstream/c1-transformer.jpg"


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


def test_conversation_repository_stores_faq_reply_as_assistant(session: Session) -> None:
    """角色统一为 assistant：FAQ 原文照搬入库，不再按来源细分。"""
    repo = SqlConversationRepository(session)

    repo.append_pair(
        conversation_id="conv_faq",
        user_id=None,
        user_message="学费多少",
        assistant_message="学费按当期标准执行",
    )

    rows = (
        session.execute(select(ConversationMessage).order_by(ConversationMessage.role))
        .scalars()
        .all()
    )
    assert {row.role for row in rows} == {MessageRole.USER, MessageRole.ASSISTANT}
    assert {row.message for row in rows} == {"学费多少", "学费按当期标准执行"}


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
    """模拟 LLM 不可用（适配器契约：网络/HTTP 错误统一抛 LLMUnavailableError）。"""

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        self.calls += 1
        raise LLMUnavailableError("llm down")

    def complete_json(self, prompt: str, *, system: str | None = None, schema=None) -> dict:
        raise LLMUnavailableError("llm down")


class BrokenLLM:
    """模拟适配器自身的代码缺陷（不是"模型不可用"）。"""

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        raise AttributeError("'NoneType' object has no attribute 'level2_options'")

    def complete_json(self, prompt: str, *, system: str | None = None, schema=None) -> dict:
        raise AttributeError("boom")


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


def test_composer_does_not_swallow_programming_errors() -> None:
    """代码级异常不能被伪装成"模型不可用->降级"，否则真 bug 被永久掩盖。"""

    with pytest.raises(AttributeError):
        LLMReplyComposer(BrokenLLM()).compose(RECOMMEND_REQUEST)


def test_empty_llm_output_is_rejected() -> None:
    # FakeLLMAdapter 默认返回 "{}"，长度不足 4
    result = LLMReplyComposer(FakeLLMAdapter()).compose(RECOMMEND_REQUEST)

    assert result.degraded is True


def test_reply_rule_requires_course_name_in_recommend_scene() -> None:
    assert reply_is_acceptable("我们有课，快来报名吧。", RECOMMEND_REQUEST) is False
    assert reply_is_acceptable("《机器学习入门》讲监督学习。", RECOMMEND_REQUEST) is True
    # 问答类不强制出现课程名
    assert reply_is_acceptable("报名后老师会联系你。", _request(action=GuidanceAction.ANSWER_FAQ))


def test_reply_rule_rejects_invented_level1_categories() -> None:
    """实测踩过：模型把四个方向编成「少儿编程、软件开发、数据分析、人工智能」。"""
    invented = "我们这边有四个方向：少儿编程、软件开发、数据分析、人工智能。你想了解哪个？"
    assert reply_is_acceptable(invented, _request(action=GuidanceAction.ASK_LEVEL1)) is False

    real = "目前有四个方向：人工智能、前端开发、后端开发、数据库开发。你想了解哪个？"
    assert reply_is_acceptable(real, _request(action=GuidanceAction.ASK_LEVEL1)) is True


def test_reply_rule_requires_all_level2_options() -> None:
    tree = CategoryTree(levels={"人工智能": ("机器学习", "深度学习", "大模型应用开发岗")})
    partial = "人工智能下有机器学习和深度学习，你想了解哪个？"
    full = "人工智能下有机器学习、深度学习、大模型应用开发岗，你想了解哪个？"

    req = _request(action=GuidanceAction.ASK_LEVEL2, level1="人工智能", tree=tree)

    assert reply_is_acceptable(partial, req) is False
    assert reply_is_acceptable(full, req) is True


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


# ---------------------------------------------------------------- SA-13 FAQ 向量索引


class FakeEmbedder:
    """确定性向量：按是否含关键词打标签，避免测试打网络。"""

    def __init__(self, *, fail: bool = False, available: bool = True) -> None:
        self.fail = fail
        self.available = available
        self.signature = "fake@local"
        self.calls = 0

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        if self.fail:
            raise RuntimeError("embedding down")
        out = []
        for text in texts:
            out.append([1.0 if "学费" in text else 0.0, 1.0 if "就业" in text else 0.0, 0.1])
        return out


FAQ_ITEMS = (
    FaqItem(
        "faq_1",
        "学费多少钱？怎么收费？",
        "学费按当期标准执行。",
        ("学费", "收费", "多少钱", "贵"),
        "enrollment",
    ),
    FaqItem("faq_2", "你们包就业吗？", "就业有内推与简历指导。", ("就业", "找工作"), "enrollment"),
)


def _faq_index(tmp_path, *, embedder=None, **kwargs) -> LocalFaqIndex:
    return LocalFaqIndex(
        FAQ_ITEMS,
        embedder or FakeEmbedder(),
        cache_path=tmp_path / "v.json",
        **kwargs,
    )


def test_faq_index_hits_verbatim_answer(tmp_path) -> None:
    hit = _faq_index(tmp_path).search("学费多少钱")

    assert hit is not None
    assert hit.faq_id == "faq_1"
    assert hit.answer == "学费按当期标准执行。"


def test_faq_index_rejects_unrelated_question(tmp_path) -> None:
    assert _faq_index(tmp_path).search("你们公司在哪") is None


def test_faq_index_keyword_path_catches_colloquial(tmp_path) -> None:
    """口语短句「贵不贵」纯向量不够（实测 0.484），靠关键词兜住。"""
    hit = _faq_index(tmp_path, embedder=FakeEmbedder(available=False)).search("贵不贵啊")

    assert hit is not None
    assert hit.faq_id == "faq_1"


def test_faq_index_falls_back_to_keywords_when_embedding_down(tmp_path) -> None:
    index = _faq_index(tmp_path, embedder=FakeEmbedder(fail=True))

    hit = index.search("学费多少")

    assert hit is not None
    assert hit.faq_id == "faq_1"
    assert hit.score == 1.0


def test_faq_index_works_without_embedding_config(tmp_path) -> None:
    index = _faq_index(tmp_path, embedder=FakeEmbedder(available=False))

    assert index.search("包就业吗") is not None
    assert index.search("随便聊聊") is None


def test_faq_index_caches_vectors(tmp_path) -> None:
    embedder = FakeEmbedder()
    index = _faq_index(tmp_path, embedder=embedder)

    index.search("学费多少")
    index.search("学费贵吗")

    assert embedder.calls == 3  # 建索引 1 次 + 两次查询各 1 次，索引未重复构建
    assert (tmp_path / "v.json").exists()


def test_faq_resource_answers_have_no_price_or_hours() -> None:
    """D-11：FAQ 原文也不能出现金额与课时（曾漏出「标准学费是 12800 元」）。"""
    import re

    from contexts.sales_assistant.infrastructure.faq_index import load_faq_items

    # 只针对"我方报价"：学费+数字、万元级数字、课时费；不误伤"学习时间"/"100 元商品"这类举例
    patterns = [
        re.compile(r"学费[^。；，]{0,8}\d"),
        re.compile(r"\d+\s*(万|千)元"),
        re.compile(r"课时费"),
    ]
    offenders = [
        item.faq_id
        for item in load_faq_items()
        if any(p.search(item.answer) for p in patterns)
    ]
    assert offenders == []


def test_course_duration_prefers_snapshot_column(session: Session) -> None:
    """上游快照写入了 `course.duration_seconds` 时优先用它，缺了才按视频求和。"""
    _seed(session)
    session.add(
        CourseModel(
            course_id="course_snap",
            title="前端快照课",
            description="来自上游快照",
            subject_level1="前端开发",
            subject_level2="HTML/CSS",
            duration_seconds=3600,
        )
    )
    session.commit()
    catalog = SqlCourseCatalog(session, cache=CategoryTreeCache())

    by_id = {course.course_id: course for course in catalog.list_courses("前端开发")}

    assert by_id["course_snap"].duration_seconds == 3600


FAQ_HIT = FaqHit(
    faq_id="faq_018",
    question="课程有效期 24 个月是什么意思？服务多久？",
    answer="24 个月指的是 VIP 班学员的服务时间，课程本身终生开放。",
    category="study",
    score=0.91,
)


def _faq_request() -> ReplyRequest:
    intent = Intent(kind=IntentKind.STUDY, action=GuidanceAction.ANSWER_FAQ)
    return ReplyRequest(
        intent=intent,
        courses=(),
        tree=CategoryTree(),
        history=(),
        faq_hits=(FAQ_HIT,),
    )


def test_prompt_carries_faq_answer_as_only_source() -> None:
    prompt = build_prompt(_faq_request())

    assert FAQ_HIT.answer in prompt
    assert "唯一事实来源" in prompt


def test_faq_rewrite_may_reuse_words_from_source() -> None:
    # 原文没提价格，模型自己加"学费"就要被挡
    assert reply_is_acceptable("24 个月指的是服务时间，课程终生开放。", _faq_request()) is True
    assert reply_is_acceptable("学费很便宜，24 个月服务时间。", _faq_request()) is False


def test_faq_rewrite_rejects_invented_numbers() -> None:
    # 原文只有 24，模型编出 12800 / 12 都必须降级
    assert reply_is_acceptable("现在是 12800 元，服务 24 个月。", _faq_request()) is False
    assert reply_is_acceptable("服务 24 个月，课程终生开放。", _faq_request()) is True


def test_composer_degrades_when_faq_rewrite_invents_price() -> None:
    class PriceyLLM:
        def complete(self, prompt: str, *, system: str | None = None) -> str:
            return "现在报名只要 12800，服务 24 个月。"

    result = LLMReplyComposer(PriceyLLM()).compose(_faq_request())

    assert result.degraded is True


def test_faq_index_topk_returns_ranked_hits(tmp_path) -> None:
    items = (
        FaqItem("faq_a", "学费多少钱？", "按当期标准执行。", ("学费",), "enrollment"),
        FaqItem("faq_b", "课程有效期多久？", "24 个月内有效。", ("有效期",), "study"),
        FaqItem("faq_c", "怎么报名？", "联系老师报名。", ("报名",), "enrollment"),
    )
    index = LocalFaqIndex(items, embedder=FakeEmbedder(), cache_path=tmp_path / "v.json")

    hits = index.search_topk("学费怎么收", k=3)

    assert hits
    assert hits[0].faq_id == "faq_a"
    assert len(hits) <= 3
    assert all(hit.score >= 0.6 for hit in hits)


def test_faq_index_keywords_only_match_raw_message(tmp_path) -> None:
    """改写后的检索句不能把前文关键词带进关键词兜底。"""
    items = (
        FaqItem("faq_a", "学费多少钱？", "按当期标准执行。", ("学费",), "enrollment"),
        FaqItem("faq_b", "课程有效期多久？", "24 个月内有效。", ("有效期",), "study"),
    )
    index = LocalFaqIndex(
        items,
        embedder=FakeEmbedder(available=False),
        cache_path=tmp_path / "v.json",
    )

    hits = index.search_topk("学费多少钱 那有效期多久", raw="那有效期多久", k=3)

    assert hits
    assert hits[0].faq_id == "faq_b"


def test_faq_rewrite_rejects_unprompted_commitments() -> None:
    # 原文没有"包就业"，模型自己加就要降级
    assert reply_is_acceptable("服务 24 个月，包就业，课程终生开放。", _faq_request()) is False


def test_faq_rewrite_rejects_amount_even_if_number_exists() -> None:
    # 原文有 24，但拼成"24 万元"就是报价，照样挡
    assert reply_is_acceptable("服务 24 万元，课程终生开放。", _faq_request()) is False


def test_faq_rewrite_keeps_key_numbers() -> None:
    # 原文写的是 24 个月，改写成"两年"会丢口径
    assert reply_is_acceptable("服务两年，课程终生开放。", _faq_request()) is False


def test_faq_rewrite_normalizes_thousand_separator() -> None:
    assert _digits("12,800 元") == ["12800"]
    assert _digits("12800元") == ["12800"]


def test_faq_rewrite_may_summarize_away_answer_numbers() -> None:
    """问题里没问数字时，答案里的服务清单数字允许被概括掉（否则长条目必降级）。"""
    hit = FaqHit(
        faq_id="faq_001",
        question="你们的学习模式是什么？",
        answer="每周六天、每天 14 小时在线辅导（早 9 点到晚 11 点）；服务共 3 个阶段。",
        category="study",
        score=0.95,
    )
    request = ReplyRequest(
        intent=Intent(kind=IntentKind.STUDY, action=GuidanceAction.ANSWER_FAQ),
        courses=(),
        tree=CategoryTree(),
        faq_hits=(hit,),
    )

    assert reply_is_acceptable("老师每天在线，随时能问，学完还有简历指导。", request) is True
    assert reply_is_acceptable("老师每天 14 小时在线。", request) is True


def test_faq_rewrite_keeps_number_the_user_asked_about() -> None:
    """用户问"24 个月"，答复里必须还有 24，不能含糊成"两年"。"""
    hit = FaqHit(
        faq_id="faq_018",
        question="课程有效期 24 个月是什么意思？",
        answer="24 个月指的是 VIP 班学员的服务时间，课程终生开放。",
        category="study",
        score=0.95,
    )
    request = ReplyRequest(
        intent=Intent(kind=IntentKind.STUDY, action=GuidanceAction.ANSWER_FAQ),
        courses=(),
        tree=CategoryTree(),
        faq_hits=(hit,),
    )

    assert reply_is_acceptable("24 个月说的是服务期，课程终生开放。", request) is True
    assert reply_is_acceptable("服务期是两年，课程终生开放。", request) is False
