"""答疑编排（application 层）。

流程：检索 → 无依据/低相似度如实告知 → 有依据拼上下文 → 讲解 → 落两条会话记录。
只依赖 domain 与端口；配置从环境变量读取（不硬编码）。
"""
from __future__ import annotations

import logging
import os

from contexts.teaching_assistant.domain.models import AskResult, SourceRef
from contexts.teaching_assistant.domain.ports import (
    ConversationRepositoryPort, EmbeddingPort, ExplanationPort, RetrievalPort,
)
from contexts.teaching_assistant.domain.rules import (
    NO_EVIDENCE_ANSWER, OUT_OF_SCOPE_ANSWER, build_sources, is_out_of_scope,
)
from contexts.teaching_assistant.infrastructure.qwen_embedding import _load_dotenv

logger = logging.getLogger(__name__)


class AskService:
    def __init__(self, embedder: EmbeddingPort, retrieval: RetrievalPort,
                 explainer: ExplanationPort, repository: ConversationRepositoryPort):
        self.embedder = embedder
        self.retrieval = retrieval
        self.explainer = explainer
        self.repository = repository

    def ask(self, *, conversation_id: str, student_id: str, question: str) -> AskResult:
        _load_dotenv()
        top_k = int(os.getenv("TA_TOP_K", "5"))
        min_score = float(os.getenv("TA_MIN_SCORE", "0.50"))
        excerpt_limit = int(os.getenv("TA_EXCERPT_LIMIT", "200"))

        # 0. 实时信息查询守卫：课件只讲"如何查"的举例，不含实时数据。
        #    这类问题不检索、不调 LLM，直接如实告知超范围，杜绝编造天气/股价等数值。
        if is_out_of_scope(question):
            logger.info("问题属于实时信息查询，超出课件答疑范围，不检索不调 LLM")
            result = AskResult(answer=OUT_OF_SCOPE_ANSWER, has_evidence=False)
            self._save(conversation_id, student_id, question, result.answer, [])
            return result

        # 1. 向量化问题 + 检索
        qv = self.embedder.embed([question])[0]
        hits = self.retrieval.search(qv, top_k=top_k, min_score=min_score)

        # 2. 无依据：如实告知，不编造；仍落两条记录（assistant sources 为空）
        if not hits:
            logger.info("问题未检索到依据（top_k=%s min_score=%s）", top_k, min_score)
            result = AskResult(answer=NO_EVIDENCE_ANSWER, has_evidence=False)
            self._save(conversation_id, student_id, question, result.answer, [])
            return result

        # 3. 有依据：组装 sources + 上下文
        sources: list[SourceRef] = build_sources(hits, excerpt_limit=excerpt_limit)
        context = "\n\n".join(
            f"[{i + 1}] 来源《{h.title}》 位置：{h.anchor}\n{h.content}"
            for i, h in enumerate(hits)
        )

        # 4. 讲解（异常/非 JSON 由 ExplanationPort 内部重试与降级）
        answer = self.explainer.explain(question, context)
        result = AskResult(answer=answer, has_evidence=True, sources=sources)

        # 5. 落两条会话记录
        self._save(conversation_id, student_id, question, answer, sources)
        return result

    def _save(self, conversation_id: str, student_id: str, question: str,
              answer: str, sources: list[SourceRef]) -> None:
        self.repository.save_turn(
            conversation_id=conversation_id,
            user_id=student_id,
            question=question,
            answer=answer,
            sources=sources,
        )
