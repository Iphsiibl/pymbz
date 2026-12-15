from __future__ import annotations

import pytest

from contexts.teaching_assistant.domain.models import RetrievalHit
from contexts.teaching_assistant.domain.ports import (
    EmbeddingPort,
    ExplanationPort,
    RetrievalPort,
)


class FakeEmbedding(EmbeddingPort):
    """确定性假向量：不同文本产生不同方向，便于测试。"""
    def embed(self, texts):
        out = []
        for t in texts:
            h = hash(t) % 997 / 997.0
            out.append([h, 1.0 - h, (h * 7) % 1.0, 0.5])
        return out


class FakeRetrieval(RetrievalPort):
    def __init__(self, hits):
        self.hits = hits

    def search(self, query_vector, *, top_k, min_score):
        return [h for h in self.hits if h.score >= min_score][:top_k]


class FakeExplainer(ExplanationPort):
    def __init__(self, answer="这是依据课件讲解的答案。"):
        self.answer = answer

    def explain(self, question, context):
        return self.answer


class FakeRepo:
    def __init__(self, messages=None):
        self.calls = []
        self.messages = messages or []

    def list_messages(self, *, conversation_id):
        return self.messages

    def save_turn(self, *, conversation_id, user_id, question, answer, sources):
        self.calls.append({
            "conversation_id": conversation_id, "user_id": user_id,
            "question": question, "answer": answer, "sources": sources,
        })


def make_hit(score=0.9, doc_id="chap_001", anchor="# 标题"):
    return RetrievalHit(
        chunk_id=f"{doc_id}::0001", doc_id=doc_id, title="测试章节",
        anchor=anchor, content="这是一段课件内容用于测试溯源与拼接。", score=score,
    )


@pytest.fixture
def fakes():
    return {
        "embedding": FakeEmbedding(),
        "retrieval": FakeRetrieval([make_hit()]),
        "explainer": FakeExplainer(),
        "repo": FakeRepo(),
    }
