from __future__ import annotations

import io
import json
from unittest.mock import patch

import pytest

from contexts.teaching_assistant.infrastructure.qwen_embedding import QwenEmbedding, _load_dotenv


def _resp(vectors):
    data = {"data": [{"index": i, "embedding": v} for i, v in enumerate(vectors)]}
    return io.BytesIO(json.dumps(data).encode())


def test_load_dotenv_reads_env(monkeypatch, tmp_path):
    monkeypatch.delenv("TA_TEST_KEY", raising=False)
    env = tmp_path / ".env"
    env.write_text("# 注释\nTA_TEST_KEY=abc123\nQWEN_BASE_URL=https://x\n", encoding="utf-8")
    import os
    _load_dotenv(env)
    assert os.getenv("TA_TEST_KEY") == "abc123"


def test_init_requires_config(monkeypatch):
    monkeypatch.setenv("QWEN_BASE_URL", "")
    monkeypatch.setenv("QWEN_API_KEY", "")
    monkeypatch.setenv("QWEN_EMBEDDING_MODEL", "")
    # 让 _load_dotenv 不覆盖为空的环境变量（值是空串，仍在 os.environ 中）
    with patch("contexts.teaching_assistant.infrastructure.qwen_embedding._load_dotenv"):
        with pytest.raises(RuntimeError, match="配置缺失"):
            QwenEmbedding(cache_dir=None)


def test_embed_with_cache_and_batch_split(monkeypatch):
    emb = QwenEmbedding(base_url="https://api.example.com/v1", api_key="k",
                        model="m", cache_dir=None)
    emb.MAX_BATCH = 2
    texts = ["a", "b", "c"]  # 需拆成 2+1 批
    calls = []

    def fake_urlopen(req, timeout=None):
        body = json.loads(req.data)
        calls.append(body["input"])
        # 用文本对应的全局序号；按 index 乱序返回，验证内部按 index 重排
        data = {"data": [{"index": j, "embedding": [float(texts.index(t)), 1.0]}
                         for j, t in enumerate(body["input"])][::-1]}
        return io.BytesIO(json.dumps(data).encode())

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        out = emb.embed(texts)
    assert len(out) == 3
    assert out[0] == [0.0, 1.0]
    assert out[2] == [2.0, 1.0]
    assert [len(c) for c in calls] == [2, 1]


def test_embed_uses_disk_cache(monkeypatch, tmp_path):
    emb = QwenEmbedding(base_url="https://api.example.com/v1", api_key="k",
                        model="m", cache_dir=tmp_path / "cache")
    texts = ["hello", "world"]
    calls = []

    def fake_urlopen(req, timeout=None):
        calls.append(1)
        body = json.loads(req.data)
        data = {"data": [{"index": i, "embedding": [1.0, float(i)]}
                         for i in range(len(body["input"]))]}
        return io.BytesIO(json.dumps(data).encode())

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        emb.embed(texts)
        emb.embed(texts)  # 第二次应命中缓存
    assert len(calls) == 1


def test_embed_batch_failure_splits_recursively(monkeypatch):
    emb = QwenEmbedding(base_url="https://api.example.com/v1", api_key="k",
                        model="m", cache_dir=None)
    emb.MAX_BATCH = 4
    texts = ["a", "b", "c"]

    def fake_urlopen(req, timeout=None):
        body = json.loads(req.data)
        if len(body["input"]) > 1:
            raise __import__("urllib.error", fromlist=["HTTPError"]).HTTPError(
                "url", 400, "bad", None, None)
        idx = texts.index(body["input"][0])
        data = {"data": [{"index": 0, "embedding": [float(idx)]}]}
        return io.BytesIO(json.dumps(data).encode())

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        out = emb.embed(texts)
    assert len(out) == 3
    assert out[0] == [0.0] and out[2] == [2.0]


def test_cosine():
    assert QwenEmbedding.cosine([1, 0], [1, 0]) == pytest.approx(1.0)
    assert QwenEmbedding.cosine([1, 0], [0, 1]) == pytest.approx(0.0)
    assert QwenEmbedding.cosine([0, 0], [1, 1]) == 0.0
