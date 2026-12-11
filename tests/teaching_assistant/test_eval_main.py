from __future__ import annotations

import json
from unittest.mock import patch

from contexts.teaching_assistant.infrastructure import evaluate_chunking as ev
from contexts.teaching_assistant.infrastructure.qwen_embedding import QwenEmbedding


class FakeEmbedder:
    model = "fake"

    def __init__(self, cache_dir=None):
        pass

    def embed(self, texts):
        # 依据文本首字产生不同向量，便于打分
        out = []
        for t in texts:
            c = ord(t[0]) if t else 0
            out.append([float(c % 97) / 97.0, 0.5, 0.2])
        return out

    @staticmethod
    def cosine(a, b):
        dot = sum(x * y for x, y in zip(a, b))
        na = sum(x * x for x in a) ** 0.5
        nb = sum(y * y for y in b) ** 0.5
        return dot / (na * nb) if na and nb else 0.0


def test_evaluate_returns_metrics():
    docs = {"d1": "# 标题\n\n" + "向量检索与语义相似度内容。" * 6}
    queries = {"d1": ["向量检索"]
    }
    res = ev.evaluate("paragraph", docs, queries, FakeEmbedder(), [1, 3])
    assert res["strategy"] == "paragraph"
    assert res["chunk_count"] >= 1
    assert "@1" in res["recall"] and "@3" in res["recall"]


def test_evaluate_no_chunks():
    res = ev.evaluate("paragraph", {"d1": ""}, {}, FakeEmbedder(), [1])
    assert "error" in res


def test_evaluate_main_writes_report(tmp_path, monkeypatch):
    clean = tmp_path / "clean"
    clean.mkdir()
    (clean / "d1.md").write_text("# 标题\n\n" + "正文内容足够长用于测试。" * 5, encoding="utf-8")

    argv = ["prog", "--src", str(clean), "--cache", str(tmp_path / "cache"),
            "--rounds", "1", "--queries-per-doc", "1", "--topk", "1", "3"]
    monkeypatch.chdir(tmp_path)  # 让报告写到 tmp_path/data/chunking_eval_report.json
    with patch("sys.argv", argv), patch.object(ev, "QwenEmbedding", FakeEmbedder):
        ev.main()

    report = tmp_path / "data" / "chunking_eval_report.json"
    assert report.exists()
    payload = json.loads(report.read_text(encoding="utf-8"))
    assert payload["best_strategy"] in ev.ALL_STRATEGIES
    assert len(payload["results"]) == len(ev.ALL_STRATEGIES)
