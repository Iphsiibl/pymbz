"""未命中问题沉淀（缺口清单）：判定口径、聚合与管理端接口。

这层的价值全在"什么该记、什么不该记"——记多了运营被噪声淹没，
记少了知识库就补不上，所以每条口径都单独钉一个用例。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from contexts.sales_assistant.application.admin import (
    ListUnmatchedQueriesUseCase,
    UnmatchedQueryParams,
)
from contexts.sales_assistant.domain.ports import FaqHit, RecentUserMessage
from contexts.sales_assistant.domain.unmatched import (
    UnmatchedCandidate,
    aggregate,
    is_auditable,
    is_noise,
    needs_attention,
)
from contexts.sales_assistant.domain.value_objects import (
    CategoryTree,
    GuidanceAction,
    Intent,
    IntentKind,
)
from contexts.sales_assistant.infrastructure.faq_index import FaqItem, LocalFaqIndex

NOW = datetime(2026, 12, 14, 21, 30)


def _intent(action: GuidanceAction, level1: str | None = None) -> Intent:
    return Intent(level1=level1, kind=IntentKind.UNCLEAR, action=action)


def _hit(faq_id: str = "faq_017") -> FaqHit:
    return FaqHit(faq_id, "学费多少钱？", "以当期为准", "enrollment", 0.9)


# ------------------------------------------------------------------ 判定口径


def test_greeting_is_noise() -> None:
    assert is_noise("你好") is True
    assert is_noise("在吗？") is True
    assert is_noise("hi") is True


def test_too_short_is_noise() -> None:
    assert is_noise("嗯") is True
    assert is_noise("？") is True


def test_real_question_is_not_noise() -> None:
    assert is_noise("学费多少钱") is False


def test_context_dependent_sentence_is_skipped() -> None:
    """「那这个呢」单独判定必然像没听懂，记进来只会淹没真问题。"""
    assert is_auditable("那这个呢") is False
    assert is_auditable("它服务多久") is False


def test_greeting_is_not_auditable() -> None:
    assert is_auditable("您好") is False


def test_plain_question_is_auditable() -> None:
    assert is_auditable("学完能进什么公司") is True


def test_faq_hit_means_answered() -> None:
    """已经答上了就不是知识缺口。"""
    assert needs_attention(_intent(GuidanceAction.ANSWER_FAQ), faq_hits=1) is False


def test_faq_miss_on_business_question_is_attention() -> None:
    assert needs_attention(_intent(GuidanceAction.ANSWER_FAQ), faq_hits=0) is True


def test_clarify_is_attention() -> None:
    assert needs_attention(_intent(GuidanceAction.CLARIFY, "前端开发"), faq_hits=0) is True


def test_ask_level1_is_attention() -> None:
    assert needs_attention(_intent(GuidanceAction.ASK_LEVEL1), faq_hits=0, query="Jaavaee") is True


def test_open_ended_question_is_not_attention() -> None:
    """「有什么课程推荐」系统反问方向就是有效回答；否则它会因重复出现挤占清单首位。"""
    assert (
        needs_attention(_intent(GuidanceAction.ASK_LEVEL1), faq_hits=0, query="有什么课程推荐？")
        is False
    )
    assert (
        needs_attention(_intent(GuidanceAction.ASK_LEVEL1), faq_hits=0, query="想了解一下")
        is False
    )


def test_specific_new_direction_is_still_attention() -> None:
    """开放式词表不能把「我想学网络安全」这种真新方向一起放过。"""
    assert (
        needs_attention(_intent(GuidanceAction.ASK_LEVEL1), faq_hits=0, query="我想学网络安全")
        is True
    )


def test_faq_miss_on_open_ended_is_still_attention() -> None:
    """开放式词表只影响 ask_level1；业务问题没答上照样记。"""
    assert (
        needs_attention(_intent(GuidanceAction.ANSWER_FAQ), faq_hits=0, query="有什么课程推荐？")
        is True
    )


def test_normal_guidance_is_not_attention() -> None:
    """正常流程里的追问/推荐不该进缺口清单。"""
    for action in (
        GuidanceAction.ASK_LEVEL2,
        GuidanceAction.RECOMMEND,
        GuidanceAction.NO_MATCH,
        GuidanceAction.ASK_TEACHER,
    ):
        assert needs_attention(_intent(action, "前端开发"), faq_hits=0) is False


# ------------------------------------------------------------------ 聚合


def _candidate(query: str, at: datetime, conversation: str = "c1") -> UnmatchedCandidate:
    return UnmatchedCandidate(
        query=query,
        conversation_id=conversation,
        created_at=at,
        intent=_intent(GuidanceAction.CLARIFY, "前端开发"),
    )


def test_aggregate_merges_same_question_with_different_punctuation() -> None:
    rows = [
        _candidate("学费多少", NOW),
        _candidate("学费多少？", NOW + timedelta(minutes=1)),
        _candidate("学费多少。", NOW + timedelta(minutes=2)),
    ]
    items = aggregate(rows)
    assert len(items) == 1
    assert items[0].count == 3


def test_aggregate_sorts_by_count_then_recency() -> None:
    rows = [
        _candidate("A问题", NOW),
        _candidate("B问题", NOW + timedelta(minutes=5)),
        _candidate("B问题", NOW + timedelta(minutes=6)),
        _candidate("C问题", NOW + timedelta(minutes=7)),
    ]
    assert [item.query for item in aggregate(rows)] == ["B问题", "C问题", "A问题"]


def test_aggregate_keeps_latest_conversation_and_state() -> None:
    """运营点进去要看最新那条对话，所以合并时状态跟最新一条走。"""
    rows = [
        _candidate("学费多少", NOW, conversation="old"),
        _candidate("学费多少", NOW + timedelta(hours=1), conversation="new"),
    ]
    item = aggregate(rows)[0]
    assert item.conversation_id == "new"
    assert item.last_at == NOW + timedelta(hours=1)


def test_aggregate_respects_limit() -> None:
    rows = [_candidate(f"问题{i}", NOW + timedelta(minutes=i)) for i in range(10)]
    assert len(aggregate(rows, limit=3)) == 3


def test_aggregate_empty() -> None:
    assert aggregate([]) == []


def test_aggregate_api_shape() -> None:
    shape = aggregate([_candidate("学费多少", NOW)])[0].to_api()
    assert set(shape) == {"query", "count", "lastAt", "conversationId", "level1", "action"}
    assert shape["action"] == "clarify"


# ------------------------------------------------------------------ 用例


class FakeAudit:
    def __init__(self, messages: list[RecentUserMessage]) -> None:
        self.messages = messages
        self.calls: list[tuple[int, datetime | None]] = []

    def recent_user_messages(self, *, limit: int, since: datetime | None = None):
        self.calls.append((limit, since))
        return self.messages[:limit]


class FakeFaq:
    def __init__(self, answered: set[str]) -> None:
        self.answered = answered
        self.queried: list[str] = []

    def search(self, query: str):  # noqa: ANN201 - 测试替身
        return _hit() if query in self.answered else None

    def search_topk(self, query: str, *, raw: str | None = None, k: int = 3):
        self.queried.append(query)
        return [_hit()] if query in self.answered else []


class FakeCatalog:
    def __init__(self) -> None:
        self.tree_keys: list[str] = []

    def get_tree(self, *, conversation_id: str) -> CategoryTree:
        self.tree_keys.append(conversation_id)
        return CategoryTree()

    def list_courses(self, level1: str | None = None):  # noqa: ANN201
        return []


def _message(query: str, at: datetime = NOW) -> RecentUserMessage:
    return RecentUserMessage(
        conversation_id="c1", user_id=None, message=query, created_at=at
    )


def _use_case(messages: list[RecentUserMessage], answered: set[str] | None = None):
    audit = FakeAudit(messages)
    faq = FakeFaq(answered or set())
    catalog = FakeCatalog()
    return ListUnmatchedQueriesUseCase(audit=audit, faq_index=faq, catalog=catalog), audit, faq


def test_use_case_reports_unanswered_business_question() -> None:
    use_case, _, _ = _use_case([_message("你们有线下班吗")])
    result = use_case.execute(UnmatchedQueryParams())
    assert result["total"] == 1
    assert result["items"][0]["query"] == "你们有线下班吗"
    assert result["items"][0]["lastAt"].endswith("+08:00")


def test_use_case_skips_answered_question() -> None:
    use_case, _, faq = _use_case([_message("学费多少")], answered={"学费多少"})
    result = use_case.execute(UnmatchedQueryParams())
    assert result["total"] == 0
    assert faq.queried == ["学费多少"]  # 确实去查过，只是命中了


def test_use_case_skips_greeting_without_querying_faq() -> None:
    """寒暄连 FAQ 检索都不该发，省一次 embedding。"""
    use_case, _, faq = _use_case([_message("你好")])
    result = use_case.execute(UnmatchedQueryParams())
    assert result["total"] == 0
    assert faq.queried == []


def test_use_case_skips_context_dependent_sentence() -> None:
    use_case, _, faq = _use_case([_message("那这个呢")])
    result = use_case.execute(UnmatchedQueryParams())
    assert result["total"] == 0
    assert faq.queried == []


def test_use_case_respects_scan_limit() -> None:
    messages = [_message(f"第{i}个问题") for i in range(10)]
    use_case, audit, _ = _use_case(messages)
    use_case.execute(UnmatchedQueryParams(scan=3))
    assert audit.calls[0][0] == 3


def test_use_case_passes_time_window(monkeypatch) -> None:
    """Use a fixed clock so the seven-day boundary does not depend on wall time."""
    from contexts.sales_assistant.application import admin

    monkeypatch.setattr(admin, "cn_now_naive", lambda: NOW)
    use_case, audit, _ = _use_case([])
    use_case.execute(UnmatchedQueryParams(days=7))
    since = audit.calls[0][1]
    assert since == NOW - timedelta(days=7)


def test_use_case_reports_scan_counts() -> None:
    messages = [_message("你好"), _message("你们有线下班吗"), _message("学费多少")]
    use_case, _, _ = _use_case(messages, answered={"学费多少"})
    result = use_case.execute(UnmatchedQueryParams())
    assert result["scanned"] == 3
    assert result["audited"] == 2  # 寒暄没进审计
    assert result["candidates"] == 1


# ------------------------------------------------------------------ 查询向量缓存


class CountingEmbedder:
    """可用的假 embedder：任何输入都返回同一向量，只数调用次数。"""

    available = True
    signature = "test-embedder"

    def __init__(self) -> None:
        self.calls = 0

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        return [[1.0, 0.0] for _ in texts]


def test_repeated_query_reuses_cached_vector(tmp_path) -> None:
    """同一句问法不该反复走网络：索引 1 次 + 查询 1 次就够。"""
    embedder = CountingEmbedder()
    index = LocalFaqIndex(
        items=(FaqItem("faq_001", "你们的学习模式是什么？", "答", (), "study"),),
        embedder=embedder,  # type: ignore[arg-type]
        threshold=0.0,
        cache_path=tmp_path / "vectors.json",
    )
    index.search_topk("学费多少")
    index.search_topk("学费多少")
    index.search_topk("学费多少")
    assert embedder.calls == 2
