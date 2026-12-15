"""答疑编排（application 层）。

流程：检索 → 无依据/低相似度如实告知 → 有依据拼上下文 → 讲解 → 落两条会话记录。
只依赖 domain 与端口；配置从环境变量读取（不硬编码）。
"""
from __future__ import annotations

import logging
import os

from contexts.teaching_assistant.domain.models import AskResult, RetrievalHit, SourceRef
from contexts.teaching_assistant.domain.ports import (
    ConversationQueryPort,
    ConversationRepositoryPort,
    EmbeddingPort,
    ExplanationPort,
    RetrievalPort,
)
from contexts.teaching_assistant.domain.rules import (
    NO_EVIDENCE_ANSWER,
    OUT_OF_SCOPE_ANSWER,
    build_sources,
    extract_bridge_terms,
    focused_topic,
    is_context_followup,
    is_out_of_scope,
    is_same_topic,
    merge_hits,
    needs_multihop,
    rerank_hits,
)
from contexts.teaching_assistant.infrastructure.qwen_embedding import _load_dotenv

logger = logging.getLogger(__name__)


class AskService:
    def __init__(self, embedder: EmbeddingPort, retrieval: RetrievalPort,
                 explainer: ExplanationPort, repository: ConversationRepositoryPort,
                 query_repo: ConversationQueryPort | None = None):
        self.embedder = embedder
        self.retrieval = retrieval
        self.explainer = explainer
        self.repository = repository
        self.query_repo = query_repo

    def ask(self, *, conversation_id: str, student_id: str, question: str) -> AskResult:
        _load_dotenv()
        top_k = int(os.getenv("TA_TOP_K", "5"))
        min_score = float(os.getenv("TA_MIN_SCORE", "0.50"))
        excerpt_limit = int(os.getenv("TA_EXCERPT_LIMIT", "200"))
        multihop_hops = int(os.getenv("TA_MULTIHOP_HOPS", "1"))
        multihop_terms = int(os.getenv("TA_MULTIHOP_TERMS", "3"))

        # 0. 实时信息查询守卫：课件只讲"如何查"的举例，不含实时数据。
        #    这类问题不检索、不调 LLM，直接如实告知超范围，杜绝编造天气/股价等数值。
        if is_out_of_scope(question):
            logger.info("问题属于实时信息查询，超出课件答疑范围，不检索不调 LLM")
            result = AskResult(answer=OUT_OF_SCOPE_ANSWER, has_evidence=False)
            self._save(conversation_id, student_id, question, result.answer, [])
            return result

        # 1. 向量化问题 + 宽召回 + 词面重排
        #   "什么是 X"这类短定义问题，Embedding 分数可能只有 0.3~0.4，
        #   但课件里 X 就写在标题上。先用更低的门槛扩大召回池，再按词面命中
        #   加权，最后仍用原 min_score 收口，避免把无关内容当依据。
        pool_size = int(os.getenv("TA_RECALL_POOL", str(max(top_k * 20, 100))))
        pool_min_score = max(0.0, min_score - 0.25)
        search_question = self._search_question(conversation_id, question)
        hits = self._retrieve(search_question, pool_size, pool_min_score,
                              top_k, min_score)

        # 1b. 课件里没有当前核心词面（如"流程图"只在图上、文本里叫"链路"）时，
        #     借上一轮主题词再检索一次；仍按原阈值收口，不会因为重试就编造。
        if not hits and self.query_repo is not None:
            retry_question = self._retry_with_context(conversation_id, question)
            if retry_question and retry_question != search_question:
                retry_hits = self._retrieve(retry_question, pool_size,
                                            pool_min_score, top_k, min_score)
                if retry_hits:
                    logger.info("借上一轮上下文重试命中：%s -> %s", question,
                                retry_question)
                    search_question = retry_question
                    hits = retry_hits

        # 1c. 多跳检索：因果/对比/递进类问题，答案常分散在多个段落。
        #     第一跳命中后，从命中块提取桥接词再检索，合并去重后按原阈值收口。
        #     只扩大依据覆盖面，不改变"课件没有就不编造"的口径。
        if hits and multihop_hops > 0 and needs_multihop(question):
            hits = self._multihop(search_question, hits, pool_size,
                                  pool_min_score, top_k, min_score,
                                  max_hops=multihop_hops, max_terms=multihop_terms)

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
        answer = self.explainer.explain(search_question, context)
        result = AskResult(answer=answer, has_evidence=True, sources=sources)

        # 5. 落两条会话记录
        self._save(conversation_id, student_id, question, answer, sources)
        return result

    def _retrieve(self, question: str, pool_size: int, pool_min_score: float,
                  top_k: int, min_score: float) -> list[RetrievalHit]:
        qv = self.embedder.embed([question])[0]
        candidates = self.retrieval.search(qv, top_k=pool_size,
                                           min_score=pool_min_score)
        return rerank_hits(candidates, question, top_k=top_k, min_score=min_score)

    def _multihop(self, question: str, first_hits: list[RetrievalHit],
                  pool_size: int, pool_min_score: float, top_k: int,
                  min_score: float, *, max_hops: int,
                  max_terms: int) -> list[RetrievalHit]:
        """查询驱动的多跳检索：从已命中块提取桥接词，逐跳扩大依据覆盖面。

        每一跳用「桥接词 + 原问题」检索，与已命中结果合并去重后继续发现新桥接词；
        无新词或达到跳数上限即停止。最终仍按原 min_score / top_k 收口。
        """
        all_hits = list(first_hits)
        used_terms: set[str] = set()
        for hop in range(max(0, max_hops)):
            bridges = extract_bridge_terms(question, all_hits,
                                           max_terms=max_terms)
            fresh = [t for t in bridges if t not in used_terms]
            if not fresh:
                break
            used_terms.update(fresh)
            hop_question = f"{' '.join(fresh)} {question.strip()}".strip()
            hop_hits = self._retrieve(hop_question, pool_size, pool_min_score,
                                      top_k, min_score)
            if not hop_hits:
                continue
            merged = merge_hits(all_hits, hop_hits)
            if len(merged) == len(all_hits):
                continue
            all_hits = merged
            logger.info("多跳第 %s 跳命中，桥接词=%s，累计依据 %s 条",
                        hop + 1, fresh, len(all_hits))

        # 用原问题重排收口：多跳只增加候选，最终排序仍以原问题为准
        return rerank_hits(all_hits, question, top_k=top_k, min_score=min_score)

    def _retry_with_context(self, conversation_id: str, question: str) -> str | None:
        """首轮无依据时，借上一轮主题词再检索一次（覆盖图上才有的词面）。"""
        try:
            messages = self.query_repo.list_messages(conversation_id=conversation_id)
        except Exception:
            logger.warning("读取会话历史失败，跳过重试", exc_info=True)
            return None
        previous = next(
            (m.message for m in reversed(messages)
             if m.role == "user" and m.message.strip() != question.strip()),
            None,
        )
        if not previous:
            return None
        # 关键守卫：只有同一话题才借上一轮上下文。换话题（如从"域名怎么购买"
        # 跳到"雷欧是谁"）时若仍拼入旧问题，会召回旧话题段落导致答非所问。
        if not is_same_topic(previous, question):
            logger.info("上一轮与当前问题非同一话题，不借上下文：%s | %s",
                        previous, question)
            return None
        topic = focused_topic(previous)
        context = topic or previous.strip()
        if not context or context == question.strip():
            return None
        return f"{context} {question.strip()}"

    def _search_question(self, conversation_id: str, question: str) -> str:
        """短追问补上下文：只影响检索文本，不改变展示/落库的用户原文。"""
        if self.query_repo is None or not is_context_followup(question):
            return question
        try:
            messages = self.query_repo.list_messages(conversation_id=conversation_id)
        except Exception:
            logger.warning("读取会话历史失败，短追问按原问题检索", exc_info=True)
            return question
        previous = next(
            (m.message for m in reversed(messages)
             if m.role == "user" and not is_context_followup(m.message)),
            None,
        )
        if not previous or previous.strip() == question.strip():
            return question
        # 换话题时即便当前句形似追问，也不借上一轮上下文，避免串台。
        if not is_same_topic(previous, question):
            logger.info("短追问与上一轮非同一话题，按原问题检索：%s | %s",
                        previous, question)
            return question
        topic = focused_topic(previous)
        context = topic or previous.strip()
        if not context or context == question.strip():
            return question
        merged = f"{context} {question.strip()}"
        logger.info("短追问补全上下文：%s -> %s", question, merged)
        return merged

    def _save(self, conversation_id: str, student_id: str, question: str,
              answer: str, sources: list[SourceRef]) -> None:
        self.repository.save_turn(
            conversation_id=conversation_id,
            user_id=student_id,
            question=question,
            answer=answer,
            sources=sources,
        )
