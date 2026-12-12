from __future__ import annotations

import json
import sys
import types

import pytest
from contexts.teaching_assistant.infrastructure import vector_store as vs
from contexts.teaching_assistant.infrastructure.chroma_vector_store import ChromaVectorStore


class FakeEmb:
    model = "fake"

    def embed(self, texts):
        return [[len(t) % 10 / 10.0, 0.5, 0.3] for t in texts]


class FakeCollection:
    """最小 Chroma Collection 假实现：覆盖 add/get/delete/query/count。"""

    def __init__(self):
        self.ids: list[str] = []
        self.embeddings: list[list[float]] = []
        self.metadatas: list[dict] = []
        self.documents: list[str] = []

    def count(self) -> int:
        return len(self.ids)

    def get(self):
        return {"ids": list(self.ids)}

    def delete(self, *, ids):
        drop = set(ids)
        keep = [i for i in self.ids if i not in drop]
        self.embeddings = [
            e for i, e in zip(self.ids, self.embeddings, strict=False) if i not in drop
        ]
        self.metadatas = [
            m for i, m in zip(self.ids, self.metadatas, strict=False) if i not in drop
        ]
        self.documents = [
            d for i, d in zip(self.ids, self.documents, strict=False) if i not in drop
        ]
        self.ids = keep

    def add(self, *, ids, embeddings, metadatas, documents):
        self.ids.extend(ids)
        self.embeddings.extend(embeddings)
        self.metadatas.extend(metadatas)
        self.documents.extend(documents)

    def query(self, *, query_embeddings, n_results, include):
        n = min(n_results, len(self.ids))
        return {
            "ids": [self.ids[:n]],
            "metadatas": [self.metadatas[:n]],
            # 固定距离 0.2 => 相似度 0.8，便于断言阈值过滤
            "distances": [[0.2] * n],
        }


class FakeClient:
    def __init__(self, collection: FakeCollection):
        self.collection = collection

    def get_or_create_collection(self, *, name, metadata=None):
        self.last_name = name
        self.last_metadata = metadata
        return self.collection


def _fake_chromadb(client: FakeClient):
    module = types.ModuleType("chromadb")
    module.PersistentClient = lambda *, path: client  # type: ignore[attr-defined]
    return module


def test_chroma_rebuild_and_search(tmp_path):
    md = tmp_path / "doc.md"
    md.write_text(
        "# 标题\n\n第一段关于向量检索的说明。\n\n## 1.1 小节\n第二段内容。",
        encoding="utf-8",
    )
    client = FakeClient(FakeCollection())
    store = ChromaVectorStore(
        persist_dir=tmp_path / "store", embedder=FakeEmb(), client=client,
    )

    info = store.rebuild_from_markdown(tmp_path, strategy="paragraph")

    assert info["backend"] == "chroma"
    assert info["count"] == client.collection.count()
    assert info["count"] >= 1
    assert store.load() is True
    assert client.last_metadata == {"hnsw:space": "cosine"}

    rows = store.search([0.1, 0.5, 0.3], top_k=3, min_score=0.5)
    assert rows and rows[0]["score"] == pytest.approx(0.8)
    assert "vector" not in rows[0]["chunk"]
    assert rows[0]["chunk"]["doc_id"] == "doc"
    assert store.search([0.1, 0.5, 0.3], top_k=3, min_score=0.9) == []


def test_chroma_search_top_k_boundaries(tmp_path):
    """top_k 边界：0/负数返回空；超过库容量返回全部，n_results 被夹到总量。"""
    md = tmp_path / "doc.md"
    md.write_text("# 标题\n\n第一段内容。\n\n## 1.1 小节\n第二段内容。", encoding="utf-8")
    client = FakeClient(FakeCollection())
    store = ChromaVectorStore(
        persist_dir=tmp_path / "store", embedder=FakeEmb(), client=client,
    )
    store.rebuild_from_markdown(tmp_path, strategy="paragraph")

    assert store.search([0.1, 0.5, 0.3], top_k=0) == []
    assert store.search([0.1, 0.5, 0.3], top_k=-3) == []
    total = client.collection.count()
    assert len(store.search([0.1, 0.5, 0.3], top_k=total + 100)) == total


def test_chroma_rebuild_replaces_old_chunks(tmp_path):
    md = tmp_path / "doc.md"
    md.write_text("内容一", encoding="utf-8")
    client = FakeClient(FakeCollection())
    store = ChromaVectorStore(
        persist_dir=tmp_path / "store", embedder=FakeEmb(), client=client,
    )
    store.rebuild_from_markdown(tmp_path, strategy="paragraph")
    first_count = client.collection.count()

    info = store.rebuild_from_markdown(tmp_path, strategy="paragraph")

    assert info["count"] == first_count  # 全量重建不会重复累积旧块


def test_build_vector_store_prefers_chroma_when_available(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "chromadb", _fake_chromadb(FakeClient(FakeCollection())))
    monkeypatch.setenv("TA_VECTOR_BACKEND", "chroma")

    store = vs.build_vector_store(persist_dir=tmp_path / "store", embedder=FakeEmb())

    assert isinstance(store, ChromaVectorStore)


def test_build_vector_store_auto_falls_back_to_json(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "chromadb", None)  # 模拟未安装 chromadb
    monkeypatch.setenv("TA_VECTOR_BACKEND", "auto")

    store = vs.build_vector_store(persist_dir=tmp_path / "store", embedder=FakeEmb())

    assert type(store) is vs.LocalVectorStore


def test_build_vector_store_explicit_chroma_requires_dependency(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "chromadb", None)
    monkeypatch.setenv("TA_VECTOR_BACKEND", "chroma")

    with pytest.raises(RuntimeError, match="chromadb"):
        vs.build_vector_store(persist_dir=tmp_path / "store", embedder=FakeEmb())


def test_rebuild_cli_uses_factory_and_prints_result(monkeypatch, capsys):
    calls = {}

    class FakeStore:
        def rebuild(self, **kwargs):
            calls.update(kwargs)
            return {"count": 7, "backend": "json"}

    def fake_build(*, persist_dir=None, embedder=None, backend=None):
        calls["backend"] = backend
        calls["persist_dir"] = persist_dir
        return FakeStore()

    monkeypatch.setattr(vs, "build_vector_store", fake_build)
    monkeypatch.setattr(vs, "_build_embedder", lambda: object())
    monkeypatch.setenv("TA_MATERIAL_SOURCE", "file")

    code = vs.main(["--backend", "json", "--source", "file", "--md-dir", "data/clean"])

    assert code == 0
    assert calls["backend"] == "json"
    assert calls["md_dir"] == "data/clean"
    assert json.loads(capsys.readouterr().out)["count"] == 7
