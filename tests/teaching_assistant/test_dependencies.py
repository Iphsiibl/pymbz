from __future__ import annotations

from unittest.mock import patch

from contexts.teaching_assistant.application.ask_service import AskService
from contexts.teaching_assistant.interface import dependencies as deps
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models import ConversationMessage  # noqa: F401
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


def test_get_ask_service_assembles_all_ports(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()

    class FakeEmbedder:
        def embed(self, texts):
            return [[0.1, 0.2] for _ in texts]

    class FakeStore:
        def load(self):
            return True
        def search(self, qv, *, top_k, min_score):
            return []

    class FakeRetrieval:
        pass

    with patch.object(deps, "_shared_embedder", return_value=FakeEmbedder()), \
         patch.object(deps, "_shared_explainer", return_value=object()), \
         patch.object(deps, "build_vector_store", return_value=FakeStore()):
        # 清空 retrieval 缓存避免跨测试污染
        deps._shared_retrieval.cache_clear()
        svc = deps.get_ask_service(session=session)
    assert isinstance(svc, AskService)
    session.close()


def _fake_qwen_env(monkeypatch):
    """给 qwen 后端补一份假配置：只走构造函数，不发任何网络请求。

    CI/本地默认都没有 QWEN_* 环境变量，QwenEmbedding.__init__ 会直接抛
    「配置缺失」，导致这两个单测在 CI 上必红。这里用假值占位即可——
    被测的是「后端切换 + 单例复用」，不是真的调用云端。
    """
    monkeypatch.setenv("QWEN_BASE_URL", "https://qwen.example.com/v1")
    monkeypatch.setenv("QWEN_API_KEY", "test-key")
    monkeypatch.setenv("QWEN_EMBEDDING_MODEL", "text-embedding-v3")


def test_shared_singletons_reused(monkeypatch):
    _fake_qwen_env(monkeypatch)
    deps._shared_embedder.cache_clear()
    deps._shared_explainer.cache_clear()
    e1 = deps._shared_embedder()
    e2 = deps._shared_embedder()
    assert e1 is e2


def test_embedder_backend_switch(monkeypatch):
    """TA_EMBEDDING_BACKEND 可在 qwen / local 间切换，默认 qwen。"""
    from contexts.teaching_assistant.infrastructure.local_embedding import LocalEmbedding
    from contexts.teaching_assistant.infrastructure.qwen_embedding import QwenEmbedding

    # 强制无可选模型库，local 走哈希后端即可（不触发真实推理）
    monkeypatch.setattr(
        "contexts.teaching_assistant.infrastructure.local_embedding.importlib.util.find_spec",
        lambda name: None,
    )
    monkeypatch.setenv("TA_EMBEDDING_BACKEND", "local")
    deps._shared_embedder.cache_clear()
    local = deps._shared_embedder()
    assert isinstance(local, LocalEmbedding)

    monkeypatch.setenv("TA_EMBEDDING_BACKEND", "qwen")
    _fake_qwen_env(monkeypatch)
    deps._shared_embedder.cache_clear()
    qwen = deps._shared_embedder()
    assert isinstance(qwen, QwenEmbedding)
    deps._shared_embedder.cache_clear()
