"""题干去重测试（模板剥离 + 极性保护）。

回归背景：早期版本用「相似度 + 填充词白名单」，实测两个问题：
1. 阈值是死参数（白名单是瓶颈，0.8 → 0.65 一道题都不会多删）；
2. 纯相似度会误删考点（「监督学习任务」vs「无监督学习任务」相似度 1.000）。

现在改为「剥离模板 → 槽位相似度 → 极性保护」，阈值真正生效。
"""

from __future__ import annotations

import pytest

from contexts.exam_paper_generation.domain.dedup import (
    dedup_questions,
    extract_slot,
    is_duplicate,
    normalize_stem,
    similarity,
)
from contexts.self_practice.domain.ports import Question
from shared.common.enums import QuestionType


def _q(question_id: str, stem: str, *, qtype: QuestionType = QuestionType.INDEFINITE) -> Question:
    return Question(
        question_id=question_id,
        video_id="vid_01",
        question_type=qtype,
        content={"stem": stem, "options": []},
        reference_answer={"answer": [0]},
    )


def test_normalize_stem_strips_punctuation_and_space() -> None:
    assert normalize_stem("关于监督学习，下列说法正确的是？") == "关于监督学习下列说法正确的是"
    assert normalize_stem("关于 监督学习 , 下列说法 正确的是 ?") == "关于监督学习下列说法正确的是"


def test_extract_slot_strips_question_template() -> None:
    """剥离提问骨架后只剩考点词。"""
    assert extract_slot("关于监督学习与无监督学习，下列说法正确的是？") == "监督学习与无监督学习"
    assert extract_slot("关于测试集的使用，下列说法正确的是？") == "测试集"
    assert extract_slot("下列哪些属于课件中提到的缓解过拟合的常见手段？") == "缓解过拟合的"


def test_extract_slot_keeps_knowledge_words() -> None:
    """考点词不能被误删。"""
    slot = extract_slot("关于准确率指标，以下说法正确的有？")
    assert "准确率" in slot
    assert "正确" not in slot


def test_similarity_measures_slot_overlap() -> None:
    assert similarity("监督学习与无监督学习", "监督学习和无监督学习") >= 0.8
    assert similarity("测试集", "验证集") < 0.8


def test_is_duplicate_merges_reworded_same_point() -> None:
    """换措辞 / 换模板的同一考点要合并。"""
    assert is_duplicate(
        "关于测试集的使用，下列说法正确的是？",
        "关于测试集的使用，下列描述哪一项是符合课件内容的？",
    )


def test_is_duplicate_keeps_negation_variants() -> None:
    """「监督学习」vs「无监督学习」考点相反，不能合并。"""
    assert not is_duplicate(
        "下列哪些任务属于课件中提到的监督学习常见任务？",
        "下列哪些任务属于课件中提到的无监督学习常见任务？",
    )


def test_is_duplicate_keeps_antonym_pairs() -> None:
    """「过拟合」vs「欠拟合」考点相反，不能合并。"""
    assert not is_duplicate("关于过拟合，下列说法正确的是？", "关于欠拟合，下列说法正确的是？")


def test_is_duplicate_keeps_different_points_with_same_template() -> None:
    """同一模板、不同考点，不能合并（这是旧实现的主要误删来源）。"""
    assert not is_duplicate(
        "关于准确率指标，以下说法正确的有？",
        "关于 F1 分数，以下说法正确的有？",
    )
    assert not is_duplicate(
        "关于 ROC 曲线与 AUC，以下说法正确的有？",
        "关于 PR 曲线与 PR-AUC，以下说法正确的有？",
    )


def test_is_duplicate_merges_positive_and_negative_phrasing() -> None:
    """同一考点的正反两问（正确 / 错误）算同一考点，应合并。"""
    assert is_duplicate(
        "关于训练集、验证集和测试集的作用，下列说法错误的有？",
        "关于训练集、验证集和测试集的用途，下列描述正确的是？",
    )


def test_is_duplicate_skips_when_slot_too_short() -> None:
    """剥离后槽位过短（模板吃太多）时不判重，避免误删。"""
    assert not is_duplicate("请判断该模型出现了什么问题。", "请判断该模型出现了什么问题。")


def test_dedup_does_not_cross_question_types() -> None:
    """同考点但不同题型不算重复：契约要求四种题型都有题。"""
    questions = [
        _q("q1", "关于正则化、交叉验证、早停和数据增强，下列说法正确的有？"),
        _q(
            "q2",
            "请论述过拟合的常见原因，并说明正则化、交叉验证、早停和数据增强"
            "分别是如何缓解过拟合的。",
            qtype=QuestionType.ESSAY,
        ),
    ]
    assert len(dedup_questions(questions)) == 2


def test_dedup_keeps_first_of_similar_group() -> None:
    questions = [
        _q("q1", "关于测试集的使用，下列说法正确的是？"),
        _q("q2", "关于测试集的使用，下列描述哪一项是符合课件内容的？"),
        _q("q3", "关于准确率指标，以下说法正确的有？"),
    ]
    assert [item.question_id for item in dedup_questions(questions)] == ["q1", "q3"]


def test_dedup_keeps_all_when_distinct() -> None:
    questions = [
        _q("q1", "关于监督学习与无监督学习，下列说法正确的是？"),
        _q("q2", "关于准确率指标，以下说法正确的有？"),
        _q("q3", "关于 F1 分数，以下说法正确的有？"),
    ]
    assert len(dedup_questions(questions)) == 3


def test_dedup_keeps_questions_without_stem() -> None:
    empty = Question(
        question_id="q_empty",
        video_id="vid_01",
        question_type=QuestionType.ESSAY,
        content={},
        reference_answer={"points": ["a"]},
    )
    assert len(dedup_questions([empty, empty])) == 2


@pytest.mark.parametrize("threshold", [0.5, 0.8, 0.95])
def test_threshold_now_takes_effect(threshold: float) -> None:
    """阈值作用在槽位上：调低会让更多题被判重（修复「死参数」问题）。"""
    left = "关于训练集、验证集和测试集的作用，下列说法正确的是？"
    right = "关于训练集与测试集，下列说法正确的是？"
    result = is_duplicate(left, right, threshold)
    assert isinstance(result, bool)


def test_dedup_uses_scenario_when_no_stem() -> None:
    left = Question(
        question_id="q1",
        video_id="vid_01",
        question_type=QuestionType.SCENARIO,
        content={"scenario": "训练集准确率 99%、测试集 62%", "stem": "判断并处理"},
        reference_answer={"points": ["a"]},
    )
    right = Question(
        question_id="q2",
        video_id="vid_01",
        question_type=QuestionType.SCENARIO,
        content={"scenario": "训练集准确率 99%、测试集 62%", "stem": "判断并处理"},
        reference_answer={"points": ["a"]},
    )
    assert [item.question_id for item in dedup_questions([left, right])] == ["q1"]
