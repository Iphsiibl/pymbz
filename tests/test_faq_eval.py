"""FAQ 评测集的完整性与其指标逻辑（纯离线，进 CI）。

真实召回评测要调 embedding（`python -m scripts.eval_faq`，需 QWEN_API_KEY）；
这里守的是两件容易腐坏的事：
1. 评测集本身别失真——期望 id 必须存在、每条 FAQ 都被覆盖、问法必须是改写；
2. 指标算法别算错——不然阈值校准就是拿错尺子量。
"""

from __future__ import annotations

import json
from pathlib import Path

from contexts.sales_assistant.infrastructure.faq_index import FaqHit, load_faq_items
from scripts.eval_faq import load_eval, metrics, pick_threshold, scan_metrics

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "faq_eval.json"


def _hit(faq_id: str, score: float) -> FaqHit:
    return FaqHit(faq_id, "问", "答", "study", score)


def _case(query: str, expect: str | None, **extra: bool) -> dict:
    return {"query": query, "expect": expect, **extra}


# ------------------------------------------------------------------ 评测集完整性


def test_fixture_expect_ids_all_exist() -> None:
    known = {item.faq_id for item in load_faq_items()}
    positives, negatives, edge = load_eval(FIXTURE)
    unknown = {
        case["expect"]
        for case in [*positives, *negatives, *edge]
        if case["expect"] is not None and case["expect"] not in known
    }
    assert unknown == set(), f"评测集引用了不存在的 FAQ：{unknown}"


def test_fixture_covers_every_faq() -> None:
    """新增 FAQ 忘了配问法，评测就会出现盲区——这里直接拦住。"""
    known = {item.faq_id for item in load_faq_items()}
    positives, _, _ = load_eval(FIXTURE)
    covered = {case["expect"] for case in positives}
    assert known - covered == set(), f"这些 FAQ 没有评测问法：{sorted(known - covered)}"


def test_fixture_queries_are_rewrites_not_copies() -> None:
    """照抄原问题测不出泛化；query 必须与 question 不同。"""
    by_id = {item.faq_id: item for item in load_faq_items()}
    positives, _, _ = load_eval(FIXTURE)
    copied = [
        case["query"]
        for case in positives
        if case["expect"] and case["query"].strip() == by_id[case["expect"]].question.strip()
    ]
    assert copied == [], f"评测问法照抄了原问题：{copied}"


def test_fixture_has_hard_samples() -> None:
    """全是接近原句的问法会虚高；保留一批口语/超短样本才有区分度。"""
    positives, _, _ = load_eval(FIXTURE)
    assert sum(1 for case in positives if case.get("hard")) >= 10


def test_fixture_negative_samples_present() -> None:
    _, negatives, _ = load_eval(FIXTURE)
    assert len(negatives) >= 5
    assert all(case["expect"] is None for case in negatives)


# ------------------------------------------------------------------ 指标逻辑


def test_metrics_counts_recall_at_1() -> None:
    scored = [(_case("q", "faq_001"), [_hit("faq_001", 0.9)])]
    row = metrics(scored, [], 0.6)
    assert row["recall@1"] == 1.0 and row["hit1"] == 1


def test_metrics_threshold_filters_hits() -> None:
    """阈值高于分数时该条不算命中——这正是校准阈值要观察的取舍。"""
    scored = [(_case("q", "faq_001"), [_hit("faq_001", 0.55)])]
    assert metrics(scored, [], 0.5)["recall@1"] == 1.0
    assert metrics(scored, [], 0.6)["recall@1"] == 0.0


def test_metrics_recall_at_3_and_mrr_use_rank() -> None:
    scored = [
        (_case("q", "faq_001"), [_hit("faq_002", 0.9), _hit("faq_001", 0.8)]),
    ]
    row = metrics(scored, [], 0.6)
    assert row["recall@1"] == 0.0
    assert row["recall@3"] == 1.0
    assert row["mrr"] == 0.5


def test_metrics_counts_negative_false_positives() -> None:
    negatives = [(_case("q", None), [_hit("faq_003", 0.7)])]
    assert metrics([], negatives, 0.6)["false_pos"] == 1
    assert metrics([], negatives, 0.8)["false_pos"] == 0


def test_metrics_ignores_hits_below_threshold_for_negatives() -> None:
    negatives = [(_case("q", None), [_hit("faq_003", 0.5)])]
    assert metrics([], negatives, 0.6)["false_pos"] == 0


def test_scan_metrics_covers_requested_range() -> None:
    rows = scan_metrics([], [], start=0.5, stop=0.6, step=0.05)
    assert [row["threshold"] for row in rows] == [0.5, 0.55, 0.6]


def test_pick_threshold_prefers_zero_false_positive() -> None:
    """推荐阈值先保零误报，即使那会让 recall 略低。"""
    rows = [
        {"threshold": 0.5, "recall@1": 1.0, "recall@3": 1.0, "false_pos": 2, "neg_total": 7},
        {"threshold": 0.6, "recall@1": 0.9, "recall@3": 0.95, "false_pos": 0, "neg_total": 7},
        {"threshold": 0.7, "recall@1": 0.8, "recall@3": 0.9, "false_pos": 0, "neg_total": 7},
    ]
    assert pick_threshold(rows)["threshold"] == 0.6


def test_pick_threshold_breaks_tie_with_higher_threshold() -> None:
    """同分取更保守的阈值，避免误命中。"""
    rows = [
        {"threshold": 0.6, "recall@1": 0.9, "recall@3": 0.9, "false_pos": 0, "neg_total": 7},
        {"threshold": 0.65, "recall@1": 0.9, "recall@3": 0.9, "false_pos": 0, "neg_total": 7},
    ]
    assert pick_threshold(rows)["threshold"] == 0.65


def test_fixture_file_is_valid_json_with_meta() -> None:
    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert raw["meta"]["purpose"]
    assert raw["items"]
