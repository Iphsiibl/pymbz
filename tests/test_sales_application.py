"""application 层单测：对话编排（SA-04）与留资用例（SA-05），全部使用 Fake 端口。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import pytest

from contexts.sales_assistant.application.chat import (
    ChatCommand,
    ChatOutcome,
    SalesChatUseCase,
)
from contexts.sales_assistant.application.lead import LeadCommand, SubmitLeadUseCase
from contexts.sales_assistant.domain.course_match import build_category_tree
from contexts.sales_assistant.domain.errors import SalesLeadInvalidError
from contexts.sales_assistant.domain.lead import LeadDraft
from contexts.sales_assistant.domain.ports import (
    DialogueTurn,
    FaqHit,
    LeadRecord,
    ReplyRequest,
    ReplyResult,
    StreamPiece,
)
from contexts.sales_assistant.domain.value_objects import (
    Course,
    GuidanceAction,
    IntentKind,
)
from shared.common.exception.codes import ErrorCode

COURSES = (
    Course(
        course_id="course_001",
        title="机器学习入门",
        duration_seconds=5400,
        description="从零入门机器学习",
        subject_level1="人工智能",
        subject_level2="机器学习",
    ),
    Course(
        course_id="course_002",
        title="深度学习实战",
        duration_seconds=7200,
        description="CNN 与 RNN",
        subject_level1="人工智能",
        subject_level2="深度学习",
    ),
    Course(
        course_id="course_003",
        title="Vue 开发",
        duration_seconds=3600,
        description="组件与状态管理",
        subject_level1="前端开发",
        subject_level2="Vue 开发",
    ),
)


class FakeCatalog:
    """课程目录：分类树由课程数据构建；可选「树有但课程查不到」模拟脏数据。"""

    def __init__(
        self,
        courses: tuple[Course, ...] = COURSES,
        *,
        empty_result: bool = False,
    ) -> None:
        self.courses = courses
        self.empty_result = empty_result
        self.tree_calls: list[str] = []
        self.list_calls: list[str | None] = []

    def get_tree(self, *, conversation_id: str):  # noqa: ANN201 - 测试替身
        self.tree_calls.append(conversation_id)
        return build_category_tree(self.courses)

    def list_courses(self, level1: str | None = None) -> list[Course]:
        self.list_calls.append(level1)
        if self.empty_result:
            return []
        if level1 is None:
            return list(self.courses)
        return [course for course in self.courses if course.subject_level1 == level1]


class FakeMemory:
    def __init__(self) -> None:
        self._store: dict[str, list[DialogueTurn]] = {}

    def append(self, session_id: str, role: str, content: str) -> None:
        self._store.setdefault(session_id, []).append(DialogueTurn(role=role, content=content))

    def history(self, session_id: str) -> list[DialogueTurn]:
        return list(self._store.get(session_id, []))


class FakeConversations:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.pairs: list[dict[str, str | None]] = []

    def append_pair(
        self,
        *,
        conversation_id: str,
        user_id: str | None,
        user_message: str,
        assistant_message: str,
    ) -> None:
        if self.fail:
            raise RuntimeError("database is down")
        self.pairs.append(
            {
                "conversation_id": conversation_id,
                "user_id": user_id,
                "user_message": user_message,
                "assistant_message": assistant_message,
            }
        )


@dataclass
class FakeComposer:
    text: str = "人工智能方向下有《机器学习入门》等课程。"
    degraded: bool = False
    requests: list[ReplyRequest] = field(default_factory=list)
    stream_chunks: list[str] | None = None  # 非空时按块流式输出，否则走协议默认实现
    stream_final: str | None = None
    stream_replaced: bool = False

    def compose(self, request: ReplyRequest) -> ReplyResult:
        self.requests.append(request)
        return ReplyResult(text=self.text, degraded=self.degraded)

    def compose_stream(self, request: ReplyRequest):
        self.requests.append(request)
        if self.stream_chunks is None:
            # 模拟协议默认实现：一次性 delta + final
            yield StreamPiece(delta=self.text)
            yield StreamPiece(final=self.text)
            return
        for chunk in self.stream_chunks:
            yield StreamPiece(delta=chunk)
        final = self.stream_final if self.stream_final is not None else "".join(self.stream_chunks)
        yield StreamPiece(final=final, replaced=self.stream_replaced)


class FakeFaq:
    """可配置的 FAQ 索引：按 top-k 返回固定原文。"""

    def __init__(self, hit: FaqHit | None = None, extra: tuple[FaqHit, ...] = ()) -> None:
        self.hit = hit
        self.extra = extra
        self.queries: list[str] = []
        self.raws: list[str | None] = []

    def search(self, query: str) -> FaqHit | None:
        self.queries.append(query)
        return self.hit

    def search_topk(
        self,
        query: str,
        *,
        raw: str | None = None,
        k: int = 3,
    ) -> tuple[FaqHit, ...]:
        self.queries.append(query)
        self.raws.append(raw)
        if self.hit is None:
            return ()
        return (self.hit, *self.extra)[:k]


@dataclass
class Fakes:
    use_case: SalesChatUseCase
    catalog: FakeCatalog
    conversations: FakeConversations
    memory: FakeMemory
    composer: FakeComposer
    faq: FakeFaq | None = None


def build_fakes(
    *,
    catalog: FakeCatalog | None = None,
    conversations: FakeConversations | None = None,
    memory: FakeMemory | None = None,
    composer: FakeComposer | None = None,
    faq: FakeFaq | None = None,
) -> Fakes:
    catalog = catalog or FakeCatalog()
    conversations = conversations or FakeConversations()
    memory = memory or FakeMemory()
    composer = composer or FakeComposer()
    use_case = SalesChatUseCase(
        catalog=catalog,
        conversations=conversations,
        memory=memory,
        composer=composer,
        faq_index=faq,
    )
    return Fakes(use_case, catalog, conversations, memory, composer, faq)


def _run(fakes: Fakes, message: str, conversation_id: str = "conv_1", **kwargs) -> ChatOutcome:
    return fakes.use_case.execute(
        ChatCommand(conversation_id=conversation_id, message=message, **kwargs)
    )


def test_vague_first_turn_asks_level1_and_records_two_messages() -> None:
    fakes = build_fakes()

    outcome = _run(fakes, "我想学编程，不知道选哪个方向")

    assert outcome.intent.action == GuidanceAction.ASK_LEVEL1
    assert outcome.courses == []
    assert outcome.need_lead is False
    assert outcome.recorded is True
    assert len(fakes.conversations.pairs) == 1
    assert fakes.conversations.pairs[0]["user_message"] == "我想学编程，不知道选哪个方向"
    assert fakes.memory.history("conv_1") == [
        DialogueTurn(role="user", content="我想学编程，不知道选哪个方向"),
        DialogueTurn(role="assistant", content=fakes.composer.text),
    ]


def test_multi_turn_memory_carries_level1_and_recommends_courses() -> None:
    fakes = build_fakes()

    first = _run(fakes, "我想学人工智能")
    second = _run(fakes, "机器学习")

    assert first.intent.action == GuidanceAction.ASK_LEVEL2
    assert first.courses == []
    assert second.intent.level1 == "人工智能"
    assert second.intent.level2 == "机器学习"
    assert [course.course_id for course in second.courses] == ["course_001"]
    assert second.need_lead is True
    assert fakes.composer.requests[-1].courses == second.courses
    assert fakes.catalog.list_calls == ["人工智能"]  # 只在定位到二级后才查课程
    assert len(fakes.memory.history("conv_1")) == 4


def test_catalog_filter_pushed_down_by_level1() -> None:
    fakes = build_fakes()

    _run(fakes, "机器学习")

    assert fakes.catalog.list_calls == ["人工智能"]
    assert fakes.catalog.tree_calls == ["conv_1"]


def test_no_matching_course_returns_empty_list_and_asks_for_lead() -> None:
    fakes = build_fakes(catalog=FakeCatalog(empty_result=True))

    outcome = _run(fakes, "机器学习")

    assert outcome.intent.action == GuidanceAction.RECOMMEND
    assert outcome.courses == []
    assert outcome.need_lead is True
    assert fakes.composer.requests[-1].courses == []


def test_faq_turn_does_not_query_courses() -> None:
    fakes = build_fakes()

    outcome = _run(fakes, "报名流程是什么")

    assert outcome.intent.kind == IntentKind.ENROLLMENT
    assert outcome.intent.action == GuidanceAction.ANSWER_FAQ
    assert outcome.courses == []
    assert fakes.catalog.list_calls == []
    assert outcome.need_lead is True


def test_record_failure_degrades_to_recorded_false() -> None:
    fakes = build_fakes(conversations=FakeConversations(fail=True))

    outcome = _run(fakes, "我想学编程")

    assert outcome.recorded is False
    assert outcome.reply == fakes.composer.text  # 落库失败不影响拿到回复
    assert fakes.memory.history("conv_1")  # 运行期记忆照常写入


def test_degraded_reply_still_returns_and_records() -> None:
    fakes = build_fakes(
        composer=FakeComposer(text="智能服务暂时不可用，已为你提供基础信息。", degraded=True)
    )

    outcome = _run(fakes, "我想学编程")

    assert outcome.reply == "智能服务暂时不可用，已为你提供基础信息。"
    assert outcome.recorded is True


def test_outcome_api_shape_has_exactly_the_contract_fields() -> None:
    fakes = build_fakes()

    outcome = _run(fakes, "机器学习")
    payload = outcome.to_api()

    assert set(payload) == {
        "conversationId",
        "reply",
        "intent",
        "courses",
        "needLead",
        "recorded",
    }
    assert payload["conversationId"] == "conv_1"
    assert payload["intent"] == {"level1": "人工智能", "level2": "机器学习", "clarified": True}
    assert payload["courses"][0]["durationSeconds"] == 5400


def test_user_id_is_passed_to_conversation_record() -> None:
    fakes = build_fakes()

    _run(fakes, "我想学编程", user_id="stu_1001")

    assert fakes.conversations.pairs[0]["user_id"] == "stu_1001"


def test_sessions_do_not_leak_state_across_conversation_ids() -> None:
    fakes = build_fakes()

    _run(fakes, "机器学习", conversation_id="conv_a")
    other = _run(fakes, "有哪些课程", conversation_id="conv_b")

    assert other.intent.level2 is None
    assert other.intent.action == GuidanceAction.ASK_LEVEL1


# ---------------------------------------------------------------- SA-11 边界


def test_lost_memory_degrades_to_first_turn_without_crashing() -> None:
    """进程重启 / 记忆丢失后，同一个 conversationId 也要能继续服务。"""
    conversations = FakeConversations()
    catalog = FakeCatalog()
    first = build_fakes(catalog=catalog, conversations=conversations)
    _run(first, "机器学习")

    restarted = build_fakes(catalog=catalog, conversations=conversations, memory=FakeMemory())
    outcome = _run(restarted, "有哪些课程")

    assert outcome.intent.level2 is None
    assert outcome.intent.action == GuidanceAction.ASK_LEVEL1
    assert outcome.courses == []
    assert outcome.recorded is True


def test_empty_catalog_answers_no_match_instead_of_making_courses_up() -> None:
    fakes = build_fakes(catalog=FakeCatalog(courses=()))

    outcome = _run(fakes, "我想学人工智能")

    assert outcome.intent.action == GuidanceAction.NO_MATCH
    assert outcome.courses == []
    assert outcome.need_lead is True
    assert fakes.composer.requests[-1].courses == []


# ---------------------------------------------------------------- SA-05 留资用例


class FakeLeads:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.drafts: list[LeadDraft] = []

    def create(self, draft: LeadDraft) -> LeadRecord:
        if self.fail:
            raise RuntimeError("database is down")
        self.drafts.append(draft)
        return LeadRecord(
            lead_id=f"lead_{len(self.drafts):03d}",
            created_at=datetime(2026, 12, 9, 10, 5, 0),  # naive 北京时间
        )


def test_submit_lead_returns_id_and_beijing_time() -> None:
    leads = FakeLeads()

    outcome = SubmitLeadUseCase(leads=leads).execute(
        LeadCommand(
            phone="138-1234-5678",
            intent_direction="人工智能",
            remark="希望周末班",
            conversation_id="conv_1",
        )
    )

    assert outcome.lead_id == "lead_001"
    assert leads.drafts[0].phone == "13812345678"
    assert leads.drafts[0].intent_direction == "人工智能"
    assert outcome.to_api() == {
        "leadId": "lead_001",
        "createdAt": "2026-12-09T10:05:00+08:00",
    }


def test_submit_lead_accepts_wechat_only() -> None:
    leads = FakeLeads()

    outcome = SubmitLeadUseCase(leads=leads).execute(LeadCommand(wechat="mbz_helper"))

    assert outcome.lead_id == "lead_001"
    assert leads.drafts[0].wechat == "mbz_helper"
    assert leads.drafts[0].phone is None


def test_submit_lead_without_contact_raises_50002_and_writes_nothing() -> None:
    leads = FakeLeads()

    with pytest.raises(SalesLeadInvalidError) as excinfo:
        SubmitLeadUseCase(leads=leads).execute(LeadCommand())

    assert excinfo.value.code == ErrorCode.SALES_LEAD_INVALID
    assert leads.drafts == []


def test_submit_lead_repository_error_propagates() -> None:
    leads = FakeLeads(fail=True)

    with pytest.raises(RuntimeError):
        SubmitLeadUseCase(leads=leads).execute(LeadCommand(phone="13812345678"))


def test_faq_hit_is_rewritten_in_service_tone_and_recorded() -> None:
    """FAQ 命中：原文作为唯一事实源交给话术层改写，屏幕与库都用改写后的文本。"""
    hit = FaqHit(
        faq_id="faq_004",
        question="学费多少钱？怎么收费？",
        answer="学费按当期标准执行，具体金额和缴费方式由老师告知。",
        category="enrollment",
        score=0.87,
    )
    rewritten = "学费是按当期标准来的，具体怎么交我让老师跟你说清楚。"
    fakes = build_fakes(faq=FakeFaq(hit=hit), composer=FakeComposer(text=rewritten))

    outcome = _run(fakes, "学费多少钱")

    assert outcome.reply == rewritten
    assert outcome.courses == []
    assert outcome.recorded is True
    assert outcome.intent.action == GuidanceAction.ANSWER_FAQ
    assert fakes.conversations.pairs[0]["assistant_message"] == rewritten
    assert fakes.composer.requests[0].faq_hits == (hit,)


def test_faq_rewrite_degrades_to_verbatim_answer() -> None:
    """改写不可用（模型挂了/未过校验）时退回原文，用户照样拿到人工审过的答案。"""
    hit = FaqHit(
        faq_id="faq_018",
        question="课程有效期 24 个月是什么意思？服务多久？",
        answer="24 个月指的是 VIP 班学员的服务时间，课程本身终生开放。",
        category="study",
        score=0.91,
    )
    fakes = build_fakes(
        faq=FakeFaq(hit=hit),
        composer=FakeComposer(text="模型话术", degraded=True),
    )

    outcome = _run(fakes, "课程有效期是什么意思")

    assert outcome.reply == hit.answer
    assert fakes.conversations.pairs[0]["assistant_message"] == hit.answer


def test_faq_miss_falls_back_to_llm() -> None:
    fakes = build_fakes(faq=FakeFaq(hit=None), composer=FakeComposer(text="模型话术"))

    outcome = _run(fakes, "机器学习")

    assert outcome.reply == "模型话术"
    assert fakes.conversations.pairs[0]["assistant_message"] == fakes.composer.text
    assert fakes.composer.requests != []


def test_faq_index_receives_raw_message() -> None:
    faq = FakeFaq(hit=None)
    fakes = build_fakes(faq=faq)

    _run(fakes, "你们包就业吗")

    assert faq.queries == ["你们包就业吗"]


def test_follow_up_faq_uses_rewritten_query_and_only_close_candidates() -> None:
    """多轮追问：检索句拼上文；次条只在分差 ≤0.10 时带上，避免混入无关原文。"""
    best = FaqHit("faq_018", "课程有效期 24 个月？", "24 个月指的是服务时间。", "study", 0.91)
    near = FaqHit("faq_030", "学习周期多久？", "一般几个月，看个人时间。", "study", 0.86)
    far = FaqHit("faq_004", "学费多少钱？", "学费按当期标准执行。", "enrollment", 0.71)
    faq = FakeFaq(hit=best, extra=(near, far))
    fakes = build_fakes(faq=faq, composer=FakeComposer(text="改写后的回答"))

    _run(fakes, "课程有效期 24 个月是什么意思？")
    outcome = _run(fakes, "那服务多久")

    assert faq.queries[-1] == "课程有效期 24 个月是什么意思？ 那服务多久"
    assert faq.raws[-1] == "那服务多久"
    assert [hit.faq_id for hit in fakes.composer.requests[-1].faq_hits] == ["faq_018", "faq_030"]
    assert outcome.reply == "改写后的回答"


# ---------------------------------------------------------------- 流式对话（SSE）
def test_execute_stream_emits_deltas_then_done() -> None:
    """流式输出逐块 delta，最后 done 带完整契约 data。"""
    composer = FakeComposer(stream_chunks=["人工", "智能", "方向"])
    fakes = build_fakes(composer=composer)

    events = list(fakes.use_case.execute_stream(ChatCommand("conv_s1", "人工智能")))

    kinds = [e.kind for e in events]
    assert kinds == ["delta", "delta", "delta", "done"]
    assert "".join(e.payload["text"] for e in events if e.kind == "delta") == "人工智能方向"
    done = events[-1].payload
    assert done["reply"] == "人工智能方向"
    assert done["conversationId"] == "conv_s1"
    assert "courses" in done and "needLead" in done


def test_execute_stream_replace_overrides_rejected_text() -> None:
    """终审不通过时发 replace，done.reply 用合规文本，落库也用合规文本。"""
    composer = FakeComposer(
        stream_chunks=["学费", "12800元"],
        stream_final="合规兜底话术",
        stream_replaced=True,
    )
    fakes = build_fakes(composer=composer)

    events = list(fakes.use_case.execute_stream(ChatCommand("conv_s2", "学费")))

    assert any(e.kind == "replace" and e.payload["text"] == "合规兜底话术" for e in events)
    done = events[-1].payload
    assert done["reply"] == "合规兜底话术"
    # 落库用的是终审文本，不是中途 delta
    assert fakes.conversations.pairs[0]["assistant_message"] == "合规兜底话术"


def test_execute_stream_records_memory_with_final_text() -> None:
    """运行期记忆也写终审文本，保证多轮上下文一致。"""
    composer = FakeComposer(
        stream_chunks=["半句违规"],
        stream_final="最终合规回答",
        stream_replaced=True,
    )
    fakes = build_fakes(composer=composer)

    list(fakes.use_case.execute_stream(ChatCommand("conv_s3", "学费")))

    assert fakes.memory.history("conv_s3")[-1].content == "最终合规回答"
