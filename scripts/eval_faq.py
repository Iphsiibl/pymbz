"""FAQ 检索评测：用标注集跑 recall@1 / recall@3 / MRR 与负样本误报，校准 HIT_THRESHOLD。

用法（项目根目录）：
    python -m scripts.eval_faq              # 阈值扫描 + 当前阈值基线
    python -m scripts.eval_faq --at 0.60    # 只看某个阈值
    python -m scripts.eval_faq --no-embed   # 纯关键词基线（离线/无 key）

依赖 `tests/fixtures/faq_eval.json`：expect 为期望 faq_id，null 为负样本。
评测不写库、不改配置，只读。
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from contexts.sales_assistant.infrastructure.faq_index import (
    HIT_THRESHOLD,
    FaqHit,
    LocalFaqIndex,
    QwenEmbedder,
)

FIXTURE = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "faq_eval.json"
# 取 5 条候选：recall@3 够了，多留两条便于看排名与阈值敏感度
TOP_K = 5


def load_eval(path: Path = FIXTURE) -> tuple[list[dict], list[dict], list[dict]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return raw["items"], raw["negative"], raw.get("edge", [])


def score_all(index: LocalFaqIndex, cases: Sequence[dict]) -> list[tuple[dict, list[FaqHit]]]:
    """跑一遍检索，保留原始打分（阈值在外面过滤，方便同一次检索扫多个阈值）。"""
    return [(case, index.search_topk(case["query"], k=TOP_K)) for case in cases]


def metrics(
    scored: Sequence[tuple[dict, list[FaqHit]]],
    negatives: Sequence[tuple[dict, list[FaqHit]]],
    threshold: float,
) -> dict[str, float | int]:
    def effective(hits: Sequence[FaqHit]) -> list[FaqHit]:
        return [hit for hit in hits if hit.score >= threshold]

    positives = [(case, effective(hits)) for case, hits in scored]
    recall1 = sum(1 for case, hits in positives if hits and hits[0].faq_id == case["expect"])
    recall3 = sum(1 for case, hits in positives if case["expect"] in [h.faq_id for h in hits[:3]])
    reciprocal = 0.0
    for case, hits in positives:
        ids = [h.faq_id for h in hits]
        if case["expect"] in ids:
            reciprocal += 1.0 / (ids.index(case["expect"]) + 1)

    false_pos = sum(1 for _, hits in negatives if effective(hits))
    total = max(len(positives), 1)
    return {
        "threshold": round(threshold, 3),
        "recall@1": recall1 / total,
        "recall@3": recall3 / total,
        "mrr": reciprocal / total,
        "false_pos": false_pos,
        "neg_total": len(negatives),
        "hit1": recall1,
        "hit3": recall3,
        "pos_total": len(positives),
    }


def scan_metrics(
    scored: Sequence[tuple[dict, list[FaqHit]]],
    negatives: Sequence[tuple[dict, list[FaqHit]]],
    *,
    start: float = 0.30,
    stop: float = 0.80,
    step: float = 0.02,
) -> list[dict[str, float | int]]:
    rows: list[dict[str, float | int]] = []
    threshold = start
    while threshold <= stop + 1e-9:
        rows.append(metrics(scored, negatives, threshold))
        threshold = round(threshold + step, 4)
    return rows


def _pct(value: float | int) -> str:
    return f"{float(value) * 100:5.1f}%"


def print_scan(
    rows: Sequence[dict[str, float | int]],
    hard_rows: Sequence[dict[str, float | int]],
) -> None:
    print("\n== 阈值扫描 ==")
    print(" 阈值   R@1     R@3      MRR   误报   R@1(hard)")
    for row, hard in zip(rows, hard_rows, strict=True):
        hard_total = int(hard["pos_total"]) or 1
        print(
            f" {row['threshold']:.2f}  {_pct(row['recall@1'])}  {_pct(row['recall@3'])}"
            f"  {row['mrr']:.3f}  {row['false_pos']}/{row['neg_total']}"
            f"   {int(hard['hit1'])}/{hard_total}"
        )


def pick_threshold(rows: Sequence[dict[str, float | int]]) -> dict[str, float | int]:
    """推荐阈值：先保证零误报，再最大化 recall@1，同分取更保守（更高阈值）。

    理由：FAQ 误命中会把无关条目当答案读给用户，比漏答更伤信任；
    漏答还有关键词退路与留资兜底。
    """
    clean = [row for row in rows if row["false_pos"] == 0] or list(rows)
    return max(clean, key=lambda row: (row["recall@1"], row["recall@3"], row["threshold"]))


def print_misses(
    scored: Sequence[tuple[dict, list[FaqHit]]],
    negatives: Sequence[tuple[dict, list[FaqHit]]],
    threshold: float,
) -> None:
    print(f"\n== 未命中明细（阈值 {threshold:.2f}）==")
    for case, hits in scored:
        ids = [hit.faq_id for hit in hits if hit.score >= threshold]
        if case["expect"] in ids[:1]:
            continue
        top = [f"{hit.faq_id}:{hit.score:.3f}" for hit in hits[:3]] or ["-"]
        print(f" MISS {case['query'][:24]:<26} 期望 {case['expect']:<8} 实际 {', '.join(top)}")
    for case, hits in negatives:
        ids = [hit.faq_id for hit in hits if hit.score >= threshold]
        if ids:
            top = [f"{hit.faq_id}:{hit.score:.3f}" for hit in hits[:3]]
            print(f" 误报 {case['query'][:24]:<26} 命中 {', '.join(top)}")


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv()  # 评测要读 .env 里的 QWEN_* / EMBEDDING_*（与 api 启动同口径）

    parser = argparse.ArgumentParser(description="FAQ 检索评测")
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--at", type=float, default=None, help="只评估指定阈值")
    parser.add_argument("--no-embed", action="store_true", help="纯关键词模式（跳过 embedding）")
    args = parser.parse_args()

    positives, negatives, edge = load_eval(args.fixture)
    print(f"评测集：正样本 {len(positives)}、负样本 {len(negatives)}、边缘 {len(edge)}")

    if args.no_embed:
        # 构造一个"未配置"的 embedder：内部走纯关键词兜底，模拟线上无 key 的样子
        index = LocalFaqIndex(
            embedder=QwenEmbedder(base_url="", api_key="", model=""),
            threshold=-1.0,
        )
    else:
        index = LocalFaqIndex(threshold=-1.0)  # 阈值放开，先拿全部分数

    scored = score_all(index, positives)
    scored_neg = score_all(index, negatives)
    hard_scored = [(case, hits) for case, hits in scored if case.get("hard")]
    total_queries = len(scored) + len(scored_neg)
    print(f"检索完成：{total_queries} 个 query（其中 hard 子集 {len(hard_scored)} 条）")

    if args.at is not None:
        row = metrics(scored, scored_neg, args.at)
        hard = metrics(hard_scored, [], args.at)
        print(
            f"\n阈值 {row['threshold']:.2f}: R@1 {_pct(row['recall@1'])}"
            f"  R@3 {_pct(row['recall@3'])}  MRR {row['mrr']:.3f}"
            f"  误报 {row['false_pos']}/{row['neg_total']}"
            f"  hard R@1 {int(hard['hit1'])}/{int(hard['pos_total'])}"
        )
        print_misses(scored, scored_neg, args.at)
        return

    rows = scan_metrics(scored, scored_neg)
    hard_rows = scan_metrics(hard_scored, [])
    print_scan(rows, hard_rows)
    best = pick_threshold(rows)
    print(
        f"\n推荐阈值 {best['threshold']:.2f}：R@1 {_pct(best['recall@1'])}"
        f"  R@3 {_pct(best['recall@3'])}  MRR {best['mrr']:.3f}  误报 {best['false_pos']}"
    )
    print(f"当前配置 HIT_THRESHOLD={HIT_THRESHOLD:.2f}")
    print_misses(scored, scored_neg, float(best["threshold"]))

    if edge:
        print("\n== 边缘样本（不计入指标）==")
        for case, hits in score_all(index, edge):
            top = [f"{hit.faq_id}:{hit.score:.3f}" for hit in hits[:3]] or ["-"]
            print(f" {case['query'][:24]:<26} -> {', '.join(top)}")


if __name__ == "__main__":
    main()
