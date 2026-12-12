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
    LeadRecord,
    ReplyRequest,
    ReplyResult,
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

    def compose(self, request: ReplyRequest) -> ReplyResult:
        self.requests.append(request)
        return ReplyResult(text=self.text, degraded=self.degraded)


@dataclass
class Fakes:
    use_case: SalesChatUseCase
    catalog: FakeCatalog
    conversations: FakeConversations
    memory: FakeMemory
    composer: FakeComposer


def build_fakes(
    *,
    catalog: FakeCatalog | None = None,
    conversations: FakeConversations | None = None,
    memory: FakeMemory | None = None,
    composer: FakeComposer | None = None,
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
    )
    return Fakes(use_case, catalog, conversations, memory, composer)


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
