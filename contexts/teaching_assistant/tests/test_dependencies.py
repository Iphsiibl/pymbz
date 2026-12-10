from __future__ import annotations

from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from contexts.teaching_assistant.application.ask_service import AskService
from contexts.teaching_assistant.interface import dependencies as deps
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models import ConversationMessage  # noqa: F401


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
         patch.object(deps, "LocalVectorStore", return_value=FakeStore()):
        # 清空 retrieval 缓存避免跨测试污染
        deps._shared_retrieval.cache_clear()
        svc = deps.get_ask_service(session=session)
    assert isinstance(svc, AskService)
    session.close()


def test_shared_singletons_reused():
    deps._shared_embedder.cache_clear()
    deps._shared_explainer.cache_clear()
    e1 = deps._shared_embedder()
    e2 = deps._shared_embedder()
    assert e1 is e2
