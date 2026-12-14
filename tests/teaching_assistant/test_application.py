from __future__ import annotations

from contexts.teaching_assistant.application.ask_service import AskService
from contexts.teaching_assistant.domain.models import RetrievalHit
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
    fakes["retrieval"].hits = [RetrievalHit("x", "d", "t", "# a", "content", 0.1)]
    svc = AskService(fakes["embedding"], fakes["retrieval"],
                     fakes["explainer"], fakes["repo"])
    result = svc.ask(conversation_id="c3", student_id="s", question="q")
    assert result.has_evidence is False


def test_ask_reranks_heading_match_into_evidence(fakes):
    fakes["retrieval"].hits = [
        RetrievalHit("x", "12_RAG与向量检索", "文档切片", "### 文档切片",
                     "例如原始文档，退货政策……", 0.33)
    ]
    svc = AskService(fakes["embedding"], fakes["retrieval"],
                     fakes["explainer"], fakes["repo"])
    result = svc.ask(conversation_id="c4", student_id="s", question="什么是切片？")
    assert result.has_evidence is True
    assert result.sources[0].anchor == "### 文档切片"


def test_ask_reranks_varied_question_form(fakes):
    fakes["retrieval"].hits = [
        RetrievalHit("x", "12_RAG与向量检索", "文档切片", "### 文档切片",
                     "父子切片、标题切片、递归切片", 0.357)
    ]
    svc = AskService(fakes["embedding"], fakes["retrieval"],
                     fakes["explainer"], fakes["repo"])
    result = svc.ask(conversation_id="c5", student_id="s", question="切片有几种形式？")
    assert result.has_evidence is True
    assert result.sources[0].anchor == "### 文档切片"


def test_ask_short_followup_uses_previous_question_for_retrieval(fakes):
    from datetime import datetime

    from contexts.teaching_assistant.domain.models import ConversationMessageItem

    class RecordingEmbedding:
        def __init__(self):
            self.texts = []

        def embed(self, texts):
            self.texts.extend(texts)
            return [[0.2, 0.4, 0.6, 0.8] for _ in texts]

    class RecordingExplainer:
        def __init__(self):
            self.questions = []

        def explain(self, question, context):
            self.questions.append(question)
            return "这是依据课件讲解的答案。"

    emb = RecordingEmbedding()
    explainer = RecordingExplainer()
    fakes["repo"].messages = [ConversationMessageItem(
        role="user", message="购买域名的方式和流程是什么",
        sources=None, create_time=datetime(2026, 12, 14, 17, 46),
    )]
    fakes["retrieval"].hits = [RetrievalHit(
        "x", "02_服务器购买与域名备案", "域名", "## 第一步:买域名",
        "在阿里云注册域名并完成实名认证", 0.9,
    )]
    svc = AskService(emb, fakes["retrieval"], explainer,
                     fakes["repo"], query_repo=fakes["repo"])
    result = svc.ask(conversation_id="c6", student_id="s", question="在哪里购买")
    assert result.has_evidence is True
    assert "域名" in emb.texts[0]
    assert "在哪里购买" in emb.texts[0]
    assert "域名" in explainer.questions[0]  # 讲解侧也带主题，避免答成买服务器
    assert fakes["repo"].calls[0]["question"] == "在哪里购买"  # 落库仍是原文


def test_ask_short_followup_survives_history_error(fakes):
    class BrokenQueryRepo:
        def list_messages(self, *, conversation_id):
            raise RuntimeError("db down")

    fakes["retrieval"].hits = [RetrievalHit(
        "x", "02_服务器购买与域名备案", "域名", "## 第一步:买域名",
        "在阿里云注册域名并完成实名认证", 0.9,
    )]
    svc = AskService(fakes["embedding"], fakes["retrieval"],
                     fakes["explainer"], fakes["repo"], query_repo=BrokenQueryRepo())
    result = svc.ask(conversation_id="c7", student_id="s", question="在哪里购买")
    assert result.has_evidence is True


def test_ask_retries_with_previous_topic_when_first_search_empty(fakes):
    from datetime import datetime

    from contexts.teaching_assistant.domain.models import ConversationMessageItem

    class RecordingEmbedding:
        def __init__(self):
            self.texts = []

        def embed(self, texts):
            self.texts.extend(texts)
            return [[0.2, 0.4, 0.6, 0.8] for _ in texts]

    class TwoPassRetrieval:
        def __init__(self):
            self.calls = 0

        def search(self, query_vector, *, top_k, min_score):
            self.calls += 1
            if self.calls == 1:
                return []
            return [RetrievalHit(
                "x", "12_RAG与向量检索", "RAG 流程", "## 总结概述",
                "文档→清洗→切片→Embedding→建立索引→检索→Prompt→大模型", 0.9,
            )]

    fakes["repo"].messages = [ConversationMessageItem(
        role="user", message="RAG的流程是什么", sources=None,
        create_time=datetime(2026, 12, 14, 18, 1),
    )]
    emb = RecordingEmbedding()
    retrieval = TwoPassRetrieval()
    svc = AskService(emb, retrieval, fakes["explainer"], fakes["repo"],
                     query_repo=fakes["repo"])
    result = svc.ask(conversation_id="c8", student_id="s", question="流程图是什么")
    assert result.has_evidence is True
    assert retrieval.calls == 2
    assert "RAG" in emb.texts[1]
    assert "流程图是什么" in emb.texts[1]
    assert fakes["repo"].calls[0]["question"] == "流程图是什么"
