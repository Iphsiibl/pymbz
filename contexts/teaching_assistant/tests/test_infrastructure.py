from __future__ import annotations

from contexts.teaching_assistant.domain.models import RetrievalHit
from contexts.teaching_assistant.infrastructure.vector_store import LocalVectorStore
from contexts.teaching_assistant.infrastructure.retrieval import VectorRetrieval
from contexts.teaching_assistant.infrastructure.explanation import LLMExplanation
from contexts.teaching_assistant.domain.rules import build_sources


def test_vector_store_rebuild_and_search(tmp_path, monkeypatch):
    md = tmp_path / "docA.md"
    md.write_text("# 标题\n\n第一段内容关于向量检索与语义相似度。\n\n## 1.1 小节\n第二段内容。", encoding="utf-8")

    class FakeEmb:
        model = "fake"
        def embed(self, texts):
            return [[len(t) % 10 / 10.0, 0.5, 0.3] for t in texts]

    store = LocalVectorStore(persist_dir=tmp_path / "store", embedder=FakeEmb())
    info = store.rebuild_from_markdown(tmp_path, strategy="paragraph")
    assert info["count"] >= 1
    assert store.load()
    rows = store.search([0.1, 0.5, 0.3], top_k=3, min_score=0.0)
    assert len(rows) >= 1
    assert "chunk" in rows[0]
    assert "vector" not in rows[0]["chunk"]


def test_vector_retrieval_maps_to_domain(tmp_path):
    class FakeStore:
        def search(self, qv, *, top_k, min_score):
            return [{"chunk": {"chunk_id": "c1", "doc_id": "d", "title": "t",
                               "anchor": "# a", "content": "body", "strategy": "paragraph"},
                     "score": 0.8}]
    ret = VectorRetrieval(FakeStore())
    hits = ret.search([1.0], top_k=1, min_score=0.5)
    assert isinstance(hits[0], RetrievalHit)
    assert hits[0].chunk_id == "c1"
    assert hits[0].score == 0.8


def test_explanation_degrades_on_llm_error():
    class BrokenLLM:
        def complete_json(self, *a, **k):
            raise RuntimeError("down")
    exp = LLMExplanation(BrokenLLM())
    ans = exp.explain("q", "课件依据内容")
    assert "课件里的相关内容" in ans


def test_explanation_uses_answer_field():
    class OKLLM:
        def complete_json(self, *a, **k):
            return {"answer": "基于课件的讲解"}
    exp = LLMExplanation(OKLLM())
    assert exp.explain("q", "ctx") == "基于课件的讲解"


def test_build_sources_score_rounded():
    hit = RetrievalHit("c", "d", "t", "# a", "content", 0.91234)
    s = build_sources([hit])[0]
    assert s.score == 0.9123
