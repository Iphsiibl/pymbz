from __future__ import annotations

from contexts.teaching_assistant.application.ask_service import AskService
from contexts.teaching_assistant.domain.rules import NO_EVIDENCE_ANSWER, OUT_OF_SCOPE_ANSWER


def test_ask_with_evidence_saves_turn_with_sources(fakes):
    svc = AskService(fakes["embedding"], fakes["retrieval"],
                     fakes["explainer"], fakes["repo"])
    result = svc.ask(conversation_id="c1", student_id="stu_1", question="问题？")
    assert result.has_evidence is True
    assert result.sources
    assert result.sources[0].chapter_id == "chap_001"
    assert len(fakes["repo"].calls) == 1  # 一次 save_turn 调用（内部落 user+assistant 两条）
    call = fakes["repo"].calls[0]
    assert call["conversation_id"] == "c1"
    assert call["user_id"] == "stu_1"
    assert call["question"] == "问题？"
    assert call["sources"]
    assert call["answer"] == "这是依据课件讲解的答案。"


def test_ask_no_evidence_does_not_fabricate(fakes):
    class EmptyRetrieval:
        def search(self, query_vector, *, top_k, min_score):
            return []

    svc = AskService(fakes["embedding"], EmptyRetrieval(),
                     fakes["explainer"], fakes["repo"])
    result = svc.ask(conversation_id="c2", student_id="stu_1", question="课件外问题")
    assert result.has_evidence is False
    assert result.sources == []
    assert result.answer == NO_EVIDENCE_ANSWER
    assert len(fakes["repo"].calls) == 1  # 无依据也落库
    assert fakes["repo"].calls[0]["sources"] == []
    assert fakes["repo"].calls[0]["answer"] == NO_EVIDENCE_ANSWER


def test_ask_out_of_scope_skips_retrieval_and_llm(fakes):
    class GuardRetrieval:
        hits = []
        def __init__(self):
            self.called = False
        def search(self, query_vector, *, top_k, min_score):
            self.called = True
            return []

    guard = GuardRetrieval()
    svc = AskService(fakes["embedding"], guard, fakes["explainer"], fakes["repo"])
    result = svc.ask(conversation_id="c_scope", student_id="s",
                     question="今天北京天气怎么样？")
    assert result.has_evidence is False
    assert result.sources == []
    assert result.answer == OUT_OF_SCOPE_ANSWER
    assert guard.called is False  # 不检索
    assert len(fakes["repo"].calls) == 1  # 仍落库
    assert fakes["repo"].calls[0]["answer"] == OUT_OF_SCOPE_ANSWER


def test_ask_respects_min_score_filter(fakes):
    from contexts.teaching_assistant.domain.models import RetrievalHit

    fakes["retrieval"].hits = [RetrievalHit("x", "d", "t", "# a", "content", 0.1)]
    svc = AskService(fakes["embedding"], fakes["retrieval"],
                     fakes["explainer"], fakes["repo"])
    result = svc.ask(conversation_id="c3", student_id="s", question="q")
    assert result.has_evidence is False
