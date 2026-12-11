"""TA-02 本地中文 Embedding 适配器单测（假向量验证流程，不依赖真实模型）。"""
from __future__ import annotations

import math
from unittest.mock import patch

from contexts.teaching_assistant.infrastructure.local_embedding import (
    LocalEmbedding,
    get_local_embedder,
)


def _no_model(monkeypatch):
    """强制走确定性哈希后端（不依赖任何可选库）。"""
    monkeypatch.setattr(
        "contexts.teaching_assistant.infrastructure.local_embedding.importlib.util.find_spec",
        lambda name: None,
    )


def test_embed_batch_deterministic_and_normalized(monkeypatch):
    _no_model(monkeypatch)
    emb = LocalEmbedding(dim=64)
    vecs = emb.embed(["向量检索", "什么是RAG", "过拟合"])
    assert len(vecs) == 3
    assert all(len(v) == 64 for v in vecs)
    # 等序：相同输入两次结果一致（确定性）
    assert vecs == emb.embed(["向量检索", "什么是RAG", "过拟合"])
    # L2 归一化
    assert all(abs(math.sqrt(sum(x * x for x in v)) - 1.0) < 1e-6 for v in vecs)


def test_embed_empty(monkeypatch):
    _no_model(monkeypatch)
    assert LocalEmbedding(dim=32).embed([]) == []


def test_similarity_related_higher_than_unrelated(monkeypatch):
    _no_model(monkeypatch)
    emb = LocalEmbedding(dim=256)
    base = emb.embed(["向量检索和关键词检索的区别"])[0]
    related = emb.embed(["关键词检索与向量检索差异"])[0]
    unrelated = emb.embed(["今天天气很好适合出去玩"])[0]
    assert emb.cosine(base, related) > emb.cosine(base, unrelated)


def test_model_loaded_once(monkeypatch):
    """模型/会话只初始化一次（TA-02：加载一次复用）。"""
    _no_model(monkeypatch)
    emb = LocalEmbedding(dim=16)
    with patch.object(emb, "_ensure_loaded", wraps=emb._ensure_loaded) as spy:
        emb.embed(["a"])
        emb.embed(["b", "c"])
    assert spy.call_count == 2  # 每次 embed 调一次，但内部 _loaded 拦截
    assert emb._loaded is True


def test_fake_model_flow(monkeypatch):
    """用假向量验证 sentence-transformers 分支的批量产出流程。"""
    emb = LocalEmbedding(dim=3)

    class FakeModel:
        def encode(self, texts, **kwargs):
            return [[float(len(t)), 1.0, 0.0] for t in texts]

    monkeypatch.setattr(emb, "_backend", "sentence-transformers")
    monkeypatch.setattr(emb, "_model", FakeModel())
    monkeypatch.setattr(emb, "_loaded", True)
    out = emb.embed(["ab", "abcd"])
    assert out == [[2.0, 1.0, 0.0], [4.0, 1.0, 0.0]]


def test_fastembed_bge_branch_normalizes(monkeypatch):
    """真本地模型 fastembed/BGE 分支：批量产出、逐条 L2 归一化、不调 API。"""
    emb = LocalEmbedding(dim=3)

    class FakeBGE:
        def embed(self, texts, **kwargs):
            return iter([[float(len(t)), 3.0, 0.0] for t in texts])

    monkeypatch.setattr(emb, "_backend", "fastembed-bge")
    monkeypatch.setattr(emb, "_model", FakeBGE())
    monkeypatch.setattr(emb, "_loaded", True)
    out = emb.embed(["ab", "abcd"])
    assert len(out) == 2
    for v in out:
        assert abs(math.sqrt(sum(x * x for x in v)) - 1.0) < 1e-6


def test_singleton_reused(monkeypatch):
    _no_model(monkeypatch)
    get_local_embedder.cache_clear()
    a = get_local_embedder()
    b = get_local_embedder()
    assert a is b
    get_local_embedder.cache_clear()


def test_backend_property(monkeypatch):
    _no_model(monkeypatch)
    assert LocalEmbedding().backend == "hash-fallback"
