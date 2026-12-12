from __future__ import annotations

import pytest
from contexts.teaching_assistant.domain.models import RetrievalHit
from contexts.teaching_assistant.domain.rules import build_sources
from contexts.teaching_assistant.infrastructure.explanation import LLMExplanation
from contexts.teaching_assistant.infrastructure.retrieval import VectorRetrieval
from contexts.teaching_assistant.infrastructure.vector_store import LocalVectorStore


def test_vector_store_rebuild_and_search(tmp_path, monkeypatch):
    md = tmp_path / "docA.md"
    md.write_text(
        "# 标题\n\n第一段内容关于向量检索与语义相似度。\n\n## 1.1 小节\n第二段内容。",
        encoding="utf-8",
    )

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


def test_rebuild_from_db_uses_chapter_video_content_md(tmp_path):
    """检索来源=content_md：doc_id 精确取 chapter_id/video_id，title 用库内标题。"""
    class FakeEmb:
        model = "fake"
        def embed(self, texts):
            return [[len(t) % 10 / 10.0, 0.5, 0.3] for t in texts]

    class Row:
        def __init__(self, rid, title, md):
            self.chapter_id = self.video_id = rid
            self.title, self.content_md = title, md

    class FakeQuery:
        def __init__(self, rows): self.rows = rows
        def all(self): return self.rows

    class FakeSession:
        def __init__(self, chapters, videos): self.c, self.v = chapters, videos
        def query(self, model):
            name = getattr(model, "__name__", "")
            return FakeQuery(self.c if name == "Chapter" else self.v)

    session = FakeSession(
        [Row("chap_1", "第1章 机器学习", "# 概述\n\n" + "正文内容足够长用于切块。" * 8)],
        [Row("vid_1", "1.1 机器学习视频", "视频讲解内容足够长用于切块。" * 8)],
    )
    store = LocalVectorStore(persist_dir=tmp_path / "dbstore", embedder=FakeEmb())
    info = store.rebuild_from_db(session, "by_heading")
    assert info["source"] == "db"
    assert store._index["count"] >= 2
    doc_ids = {i["doc_id"] for i in store._index["items"]}
    assert {"chap_1", "vid_1"} <= doc_ids
    # md 里的标题被库内标题补全
    assert any(i["title"] == "第1章 机器学习" for i in store._index["items"])


def test_default_vector_dir_is_outside_repo_and_migrates_legacy(tmp_path, monkeypatch):
    """默认目录在仓库外，且首次 load 会从仓库内旧目录迁移索引。"""
    import contexts.teaching_assistant.infrastructure.vector_store as vs

    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.delenv("TA_VECTOR_DIR", raising=False)
    monkeypatch.setattr(vs.Path, "home", staticmethod(lambda: fake_home))
    # 构造仓库内旧索引
    legacy = tmp_path / "data" / "vector_store" / "index.json"
    legacy.parent.mkdir(parents=True)
    legacy.write_text(
        '{"strategy":"paragraph","model":"fake","items":[{"chunk_id":"c1"}]}',
        encoding="utf-8",
    )
    monkeypatch.setattr(vs, "LEGACY_INDEX", legacy)

    class FakeEmb:
        model = "fake"
        def embed(self, texts): return []

    store = LocalVectorStore(embedder=FakeEmb())
    assert store.index_file.parent == fake_home / vs.DEFAULT_VECTOR_SUBDIR
    assert store.load() is True
    assert store.index_file.exists()


def test_vector_store_top_k_boundaries(tmp_path):
    """top_k 边界：0/负数返回空；超过库容量返回全部，不报错。"""
    class FakeEmb:
        model = "fake"
        def embed(self, texts): return [[1.0, 0.0] for _ in texts]

    store = LocalVectorStore(persist_dir=tmp_path / "store", embedder=FakeEmb())
    store._index = {"items": [
        {"chunk_id": f"c{i}", "doc_id": "d", "title": "t", "anchor": "# a",
         "content": f"内容{i}", "strategy": "paragraph", "vector": [1.0, i / 10.0]}
        for i in range(3)
    ]}
    assert store.search([1.0, 0.0], top_k=0, min_score=0.0) == []
    assert store.search([1.0, 0.0], top_k=-1, min_score=0.0) == []
    assert len(store.search([1.0, 0.0], top_k=99, min_score=0.0)) == 3
    assert len(store.search([1.0, 0.0], top_k=2, min_score=0.0)) == 2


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


@pytest.mark.parametrize("bad_result", [
    "answer: 随便写的文本",        # 非 JSON 字符串
    {"wrong_field": "x"},          # JSON 但缺 answer
    {"answer": 123},               # answer 非字符串
])
def test_explanation_degrades_on_non_json_llm(bad_result):
    """LLM 返回非 JSON / 缺有效 answer：重试一次后降级，不把脏数据当答案。"""
    class BadJSONLLM:
        def __init__(self):
            self.calls = 0

        def complete_json(self, *a, **k):
            self.calls += 1
            return bad_result

    llm = BadJSONLLM()
    exp = LLMExplanation(llm)
    ans = exp.explain("问题", "机器学习通过数据训练模型。这是第一条课件依据。")
    assert "课件里的相关内容" in ans
    assert "随便写的文本" not in ans
    assert llm.calls == 2  # 首次失败后重试一次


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
