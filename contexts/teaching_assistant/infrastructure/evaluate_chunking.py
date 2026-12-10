"""切块方案召回率评测工具（infrastructure 层，离线评测）。

方法（文档内自检索代理指标，无需人工标注）：
1. 对每种切块方案，把全语料切成块并 Qwen-Embedding 向量化。
2. 从每个文档随机抽取若干段落作为 query（用段落原文，模拟学员就某知识点提问）。
   正例 = 与该 query 文本重叠度最高的块（基于字符 n-gram Jaccard），
   确保正例是"包含该知识点的块"而非硬编码。
3. 用 query 向量对全库做余弦检索，统计正例是否进入 top-k -> Recall@k。
4. 多种子多轮，取平均，选召回率最高的方案。

用法：
    python -m contexts.teaching_assistant.infrastructure.evaluate_chunking \
        --src data/clean --cache data/_embedding_cache --topk 3 5 \
        --rounds 3 --queries-per-doc 3
"""
from __future__ import annotations

import argparse
import json
import random
import re
import statistics
from collections import defaultdict
from pathlib import Path

from contexts.teaching_assistant.domain.chunking import (
    ALL_STRATEGIES, Chunk, chunk_corpus,
)
from contexts.teaching_assistant.infrastructure.qwen_embedding import QwenEmbedding


def _paragraphs(md: str) -> list[str]:
    """抽取可当 query 的段落（跳过标题行与过短片段）。"""
    paras: list[str] = []
    for seg in re.split(r"\n\s*\n", md):
        seg = seg.strip()
        if not seg:
            continue
        lines = [l for l in seg.splitlines()
                 if l.strip() and not l.lstrip().startswith("#")]
        text = " ".join(lines).strip()
        if len(text) >= 40:
            paras.append(text)
    return paras


def _ngrams(s: str, n: int = 3) -> set[str]:
    s = re.sub(r"\s+", "", s)
    return {s[i:i + n] for i in range(max(len(s) - n + 1, 1))}


def _best_positive(query: str, candidates: list[Chunk]) -> int | None:
    """找"包含该 query 提问点"的块作为正例。

    只用 query 前 60 字（模拟一句提问），按字符 3-gram 覆盖率匹配，
    避免整段过长导致小块策略系统性吃亏；阈值取 0.2 保证各策略可公平命中。
    """
    qg = _ngrams(query[:60])
    if not qg:
        return None
    best, best_score = None, 0.0
    for i, c in enumerate(candidates):
        cg = _ngrams(c.content)
        if not cg:
            continue
        score = len(qg & cg) / len(qg)
        if score > best_score:
            best, best_score = i, score
    return best if best_score > 0.2 else None


def evaluate(strategy: str, docs: dict[str, str], queries_by_doc: dict[str, list[str]],
             embedder: QwenEmbedding, topks: list[int]) -> dict:
    chunks = chunk_corpus(docs, strategy, chunk_size=500, overlap=80)
    if not chunks:
        return {"strategy": strategy, "error": "无切块"}

    vectors = embedder.embed([c.content for c in chunks])

    # query -> 正例块（全局索引）
    positives: list[tuple[str, int]] = []
    for doc_id, queries in queries_by_doc.items():
        doc_idx = [i for i, c in enumerate(chunks) if c.doc_id == doc_id]
        if not doc_idx:
            continue
        doc_chunks = [chunks[i] for i in doc_idx]
        for q in queries:
            local_pos = _best_positive(q, doc_chunks)
            if local_pos is not None:
                positives.append((q, doc_idx[local_pos]))

    if not positives:
        return {"strategy": strategy, "error": "无有效正例"}

    q_vectors = embedder.embed([q for q, _ in positives])

    hits = {k: 0 for k in topks}
    for (q, pos), qv in zip(positives, q_vectors):
        scored = [(embedder.cosine(qv, v), i) for i, v in enumerate(vectors)]
        scored.sort(key=lambda x: x[0], reverse=True)
        ranking = [i for _, i in scored]
        for k in topks:
            if pos in ranking[:k]:
                hits[k] += 1

    total = len(positives)
    return {
        "strategy": strategy,
        "chunk_count": len(chunks),
        "query_count": total,
        "avg_chunk_chars": round(statistics.mean(len(c.content) for c in chunks), 1),
        "recall": {f"@{k}": round(hits[k] / total, 4) for k in topks},
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="切块方案召回率评测")
    ap.add_argument("--src", default="data/clean")
    ap.add_argument("--cache", default="data/_embedding_cache")
    ap.add_argument("--topk", type=int, nargs="+", default=[1, 3, 5])
    ap.add_argument("--rounds", type=int, default=3, help="随机轮数")
    ap.add_argument("--queries-per-doc", type=int, default=3)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    docs = {p.stem: p.read_text(encoding="utf-8")
            for p in sorted(Path(args.src).glob("*.md"))}
    embedder = QwenEmbedding(cache_dir=args.cache)

    # 多轮：每轮每个文档抽不同段落作为 query
    rng = random.Random(args.seed)
    all_queries: dict[str, list[str]] = defaultdict(list)
    para_pool = {doc: _paragraphs(md) for doc, md in docs.items()}
    for r in range(args.rounds):
        for doc, paras in para_pool.items():
            if not paras:
                continue
            pick = rng.sample(paras, min(args.queries_per_doc, len(paras)))
            all_queries[doc].extend(pick)

    results: list[dict] = []
    for strategy in ALL_STRATEGIES:
        print(f"评测策略: {strategy} ...", flush=True)
        res = evaluate(strategy, docs, all_queries, embedder, args.topk)
        results.append(res)
        print(f"  块数={res.get('chunk_count')} 正例={res.get('query_count')} "
              f"Recall={res.get('recall')}", flush=True)

    # 选最优：以最大 top-k（如 @5）召回率为主，其次 @3、@1
    primary = f"@{max(args.topk)}"
    ranked = sorted(results, key=lambda r: r.get("recall", {}).get(primary, 0), reverse=True)
    best = ranked[0]["strategy"] if ranked else ALL_STRATEGIES[0]

    payload = {
        "metrics": "文档内自检索代理（query=段落原文，正例=字符3-gram覆盖率最高块）",
        "rounds": args.rounds,
        "queries_per_doc_per_round": args.queries_per_doc,
        "total_queries": sum(len(v) for v in all_queries.values()),
        "topk": args.topk,
        "primary_metric": primary,
        "results": results,
        "ranking": [r["strategy"] for r in ranked],
        "best_strategy": best,
    }
    out = Path("data/chunking_eval_report.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n最优方案: {best}（按 {primary} 召回率）")
    print(f"报告: {out}")


if __name__ == "__main__":
    main()
