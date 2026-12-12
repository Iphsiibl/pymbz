"""云端 Qwen Embedding 适配器（infrastructure 层）。

用标准库 urllib 调 OpenAI-compatible /embeddings，零新增依赖，便于上云。
- 批量上限 25（Qwen 接口限制）
- 失败重试一次
- 可选磁盘缓存（语料向量固定，避免评测反复付费）
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path


def _load_dotenv(path: str | Path = ".env") -> None:
    """极简 .env 加载：仅填充未设置的环境变量，不覆盖系统环境。"""
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


class QwenEmbedding:
    """EmbeddingPort 的云端实现。"""

    # Qwen 接口的 batch 上限在不同模型/负载下为 20~25，取 16 留安全余量
    MAX_BATCH = 16

    def __init__(self, base_url: str | None = None, api_key: str | None = None,
                 model: str | None = None, timeout: int = 60,
                 cache_dir: str | Path | None = None):
        _load_dotenv()
        # D-15 二次修订 / 自检清单第 2 条：配置用供应商无关的 EMBEDDING_* 三行；
        # QWEN_* 保留为兼容别名，存量 .env 无需改名即可继续工作。
        self.base_url = (base_url or os.getenv("EMBEDDING_BASE_URL")
                         or os.getenv("QWEN_BASE_URL", "")).rstrip("/")
        self.api_key = (api_key or os.getenv("EMBEDDING_API_KEY")
                        or os.getenv("QWEN_API_KEY", ""))
        self.model = (model or os.getenv("EMBEDDING_MODEL")
                      or os.getenv("QWEN_EMBEDDING_MODEL", ""))
        self.timeout = timeout
        self.cache_dir = Path(cache_dir) if cache_dir else None
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        if not (self.base_url and self.api_key and self.model):
            raise RuntimeError(
                "Embedding 配置缺失：需要 EMBEDDING_BASE_URL / EMBEDDING_API_KEY / "
                "EMBEDDING_MODEL（兼容 QWEN_BASE_URL / QWEN_API_KEY / QWEN_EMBEDDING_MODEL）"
            )

    def _cache_path(self, texts: Sequence[str]) -> Path | None:
        if not self.cache_dir:
            return None
        digest = hashlib.sha1(
            (self.model + "\x00" + "\x00".join(texts)).encode("utf-8")
        ).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """批量生成向量，返回与输入等长、等序的向量列表。"""
        texts = list(texts)
        if not texts:
            return []

        # 缓存：整批命中直接返回
        cp = self._cache_path(texts)
        if cp and cp.exists():
            return json.loads(cp.read_text(encoding="utf-8"))

        result: list[list[float]] = []
        for i in range(0, len(texts), self.MAX_BATCH):
            batch = texts[i:i + self.MAX_BATCH]
            result.extend(self._embed_batch(batch))

        if cp:
            cp.write_text(json.dumps(result), encoding="utf-8")
        return result

    def _embed_batch(self, batch: Sequence[str]) -> list[list[float]]:
        batch = list(batch)
        if not batch:
            return []
        try:
            return self._embed_once(batch)
        except Exception:
            # 批次失败：拆半递归，直到单条仍失败才抛错（兼容动态 batch 上限）
            if len(batch) == 1:
                return self._embed_once(batch)
            mid = len(batch) // 2
            return self._embed_batch(batch[:mid]) + self._embed_batch(batch[mid:])

    def _embed_once(self, batch: Sequence[str]) -> list[list[float]]:
        url = self.base_url + "/embeddings"
        payload = json.dumps({"model": self.model, "input": list(batch)}).encode("utf-8")
        last_err: Exception | None = None
        for attempt in range(2):  # 失败重试一次
            try:
                req = urllib.request.Request(
                    url,
                    data=payload,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                items = sorted(data["data"], key=lambda x: x.get("index", 0))
                return [it["embedding"] for it in items]
            except (urllib.error.URLError, urllib.error.HTTPError, KeyError, ValueError) as e:
                last_err = e
                if attempt == 0:
                    time.sleep(1.0)
        raise RuntimeError(f"Qwen Embedding 调用失败: {last_err}")

    @staticmethod
    def cosine(a: Sequence[float], b: Sequence[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        na = sum(x * x for x in a) ** 0.5
        nb = sum(y * y for y in b) ** 0.5
        return dot / (na * nb) if na and nb else 0.0
