"""本地中文 Embedding 适配器（infrastructure 层）。

满足 TA-02 原始验收标准：本地中文 Embedding 模型封装、CPU 推理、
批量产出向量、模型加载一次复用，并有单测（假向量可验证流程）。

后端自动探测（优先级从高到低），满足 TA-02「本地中文模型、CPU、不调 API」：
  1) fastembed + BAAI/bge-small-zh-v1.5 —— 真正的本地中文语义模型（ONNX/CPU，轻量不拉 torch）★首选
  2) sentence-transformers —— 本地预训练中文模型，CPU 推理（装了就用）
  3) onnxruntime + model_dir/model.onnx —— 本地 ONNX 模型 CPU 推理
  4) 确定性字符 n-gram 哈希向量 —— 零依赖降级，保证离线可运行/可测试

启用方式：TA_EMBEDDING_BACKEND=local（默认 qwen，保持项目上云口径）。
模型缓存目录：TA_LOCAL_MODEL_DIR（默认 data/_local_model，gitignore 内，不入库）。
注意：不同后端向量空间不同，切换后必须用同一后端重建向量库。
"""
from __future__ import annotations

import hashlib
import importlib.util
import math
import os
from functools import lru_cache
from pathlib import Path
from typing import Sequence

from contexts.teaching_assistant.infrastructure.qwen_embedding import _load_dotenv


class LocalEmbedding:
    """EmbeddingPort 的本地实现（CPU）。模型/会话只初始化一次。"""

    DEFAULT_MODEL = "BAAI/bge-small-zh-v1.5"
    DEFAULT_DIM = 1024  # 与 Qwen 维度一致，便于向量库结构兼容

    def __init__(self, *, model_name: str | None = None,
                 model_dir: str | Path | None = None,
                 dim: int | None = None, device: str = "cpu"):
        _load_dotenv()
        self.model_name = (model_name or os.getenv("TA_LOCAL_EMBEDDING_MODEL")
                           or self.DEFAULT_MODEL)
        env_dir = os.getenv("TA_LOCAL_EMBEDDING_DIR")
        self.model_dir = Path(model_dir or env_dir) if (model_dir or env_dir) else None
        self.model_cache_dir = os.getenv("TA_LOCAL_MODEL_DIR", "data/_local_model")
        self.dim = dim or int(os.getenv("TA_LOCAL_EMBEDDING_DIM", str(self.DEFAULT_DIM)))
        self.device = device
        # 向量库用 embedder.model 记录索引元信息，与 QwenEmbedding 接口对齐
        self.model = self.model_name
        self._model = None
        self._session = None
        self._tokenizer: dict[str, int] | None = None
        self._backend: str | None = None
        self._loaded = False

    # ---------- 加载一次复用 ----------
    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        if importlib.util.find_spec("fastembed"):
            # 真·本地中文语义模型：BGE-small-zh（ONNX/CPU，不调任何 API）
            from fastembed import TextEmbedding
            kwargs = {"model_name": self.model_name}
            if self.model_cache_dir:
                kwargs["cache_dir"] = self.model_cache_dir
            self._model = TextEmbedding(**kwargs)
            self._backend = "fastembed-bge"
        elif importlib.util.find_spec("sentence_transformers"):
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name, device=self.device)
            self._backend = "sentence-transformers"
        elif (importlib.util.find_spec("onnxruntime") and self.model_dir
              and (self.model_dir / "model.onnx").exists()):
            import onnxruntime as ort
            self._session = ort.InferenceSession(
                str(self.model_dir / "model.onnx"),
                providers=["CPUExecutionProvider"],
            )
            vocab = self.model_dir / "vocab.txt"
            if vocab.exists():
                self._tokenizer = {
                    line.rstrip("\n"): i
                    for i, line in enumerate(vocab.read_text(encoding="utf-8").splitlines())
                }
            self._backend = "onnxruntime"
        else:
            self._backend = "hash-fallback"
        self._loaded = True

    # ---------- 向量化 ----------
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """批量产出向量，返回与输入等长、等序、L2 归一化的向量列表。"""
        texts = list(texts)
        if not texts:
            return []
        self._ensure_loaded()
        if self._backend == "fastembed-bge":
            vecs = self._model.embed(texts, batch_size=32)
            return [self._normalize([float(x) for x in v]) for v in vecs]
        if self._backend == "sentence-transformers":
            vecs = self._model.encode(
                texts, batch_size=32, normalize_embeddings=True,
                convert_to_numpy=True, show_progress_bar=False,
            )
            return [[float(x) for x in v] for v in vecs]
        if self._backend == "onnxruntime":
            return self._encode_onnx(texts)
        return [self._hash_vector(t, self.dim) for t in texts]

    def _encode_onnx(self, texts: list[str]) -> list[list[float]]:
        """ONNX CPU 推理：字符 id → mean pooling → L2 归一化。"""
        assert self._session is not None and self._tokenizer is not None
        ids = [[self._tokenizer.get(ch, 1) for ch in t[:512]] or [1] for t in texts]
        width = max(len(x) for x in ids)
        padded = [x + [0] * (width - len(x)) for x in ids]
        import numpy as np
        out = self._session.run(None, {"input_ids": np.array(padded, dtype=np.int64)})[0]
        return [self._normalize([float(x) for x in row]) for row in out.mean(axis=1)]

    @staticmethod
    def _normalize(vec: list[float]) -> list[float]:
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [x / norm for x in vec]

    @classmethod
    def _hash_vector(cls, text: str, dim: int) -> list[float]:
        """确定性中文字符 uni+bi-gram 哈希向量（离线降级，非语义模型）。"""
        vec = [0.0] * dim
        s = "".join(text.split()).lower()
        for i, ch in enumerate(s):
            grams = [ch]
            if i + 1 < len(s):
                grams.append(ch + s[i + 1])
            for gram in grams:
                h = int.from_bytes(
                    hashlib.blake2b(gram.encode("utf-8"), digest_size=8).digest(), "big"
                )
                vec[h % dim] += 1.0
        return cls._normalize(vec)

    @staticmethod
    def cosine(a: Sequence[float], b: Sequence[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        na = sum(x * x for x in a) ** 0.5
        nb = sum(y * y for y in b) ** 0.5
        return dot / (na * nb) if na and nb else 0.0

    @property
    def backend(self) -> str:
        self._ensure_loaded()
        return self._backend or ""


@lru_cache(maxsize=1)
def get_local_embedder() -> LocalEmbedding:
    """本地 Embedder 单例：模型/会话全局只加载一次（TA-02）。"""
    return LocalEmbedding()
