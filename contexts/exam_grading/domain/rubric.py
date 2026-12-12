"""rubric 确定性兜底判分（domain 纯函数，不调 LLM）。

口径：论述 / 场景题**按知识点覆盖判分**，表达方式、逻辑结构、语言组织不扣分。
LLM 不可用或输出异常时用本函数兜底，保证每道题都有结果，不转人工。

匹配规则：

- 每个要点按标点拆成短语，长度 >= 2 的片段作为匹配单元；
- 学生答案包含任一短语，即视为该要点命中；
- 整条要点是答案子串时直接命中；
- 命中率 >= threshold 判对，默认 0.6（多数要点命中）。

局限：中文未分词，只做子串匹配；要点与作答措辞差异大时可能漏判。
作为故障降级路径，阈值取 0.6 而不是 0.8，避免把答对判成错。

**依赖约束**：只用标准库，不 import 任何 infrastructure / 第三方包。
"""

from __future__ import annotations

import re
from typing import Any

#: 多数要点命中即判对
DEFAULT_THRESHOLD = 0.6

#: 短语最短长度，过滤「的」「与」这类无意义片段
_MIN_FRAGMENT = 2

#: 兜底匹配的 n-gram 长度；3 字在中文里误命中率较低
_NGRAM = 3

#: 要点拆分标点：中英文逗号、分号、顿号、句号、斜杠、换行
_SPLIT_RE = re.compile(r"[、，,；;。.／/\n\r]+")
_SPACE_RE = re.compile(r"\s+")

#: 无要点时的反馈文案
_NO_RUBRIC = "无参考要点，无法自动判定"


def _normalize(text: str) -> str:
    """去掉所有空白并转小写，消除排版差异。"""
    return _SPACE_RE.sub("", text).lower()


def _point_hit(point: str, normalized_answer: str) -> bool:
    """单个要点是否被作答覆盖。

    三级匹配（逐级放宽）：

    1. 整条要点是作答子串（最严格）；
    2. 要点按标点拆出的短语是作答子串；
    3. 要点的 3-gram 出现在作答里（处理「训练数据不足」vs「数据不足」这类省略）。
    """
    cleaned = _normalize(point)
    if not cleaned:
        return False
    if cleaned in normalized_answer:
        return True

    for fragment in _SPLIT_RE.split(point):
        normalized = _normalize(fragment)
        if len(normalized) >= _MIN_FRAGMENT and normalized in normalized_answer:
            return True

    # 中文要点常是「修饰 + 核心」，学生可能省略修饰语，用 3-gram 兜住
    if len(cleaned) >= _NGRAM:
        return any(
            cleaned[index : index + _NGRAM] in normalized_answer
            for index in range(len(cleaned) - _NGRAM + 1)
        )
    return False


def grade_by_rubric(
    *,
    reference_answer: dict[str, Any],
    answer: str,
    threshold: float = DEFAULT_THRESHOLD,
) -> tuple[bool, str]:
    """按参考要点覆盖率判分。

    Args:
        reference_answer: 题目参考答案，形如 `{"points": ["要点1", "要点2"]}`。
        answer: 学生作答文本。
        threshold: 命中率阈值，默认 0.6。

    Returns:
        `(是否判对, 反馈文案)`；无可用要点时返回 `(False, 无参考要点...)`。
    """
    points = reference_answer.get("points")
    if not isinstance(points, list):
        return False, _NO_RUBRIC
    cleaned = [str(point) for point in points if str(point).strip()]
    if not cleaned:
        return False, _NO_RUBRIC

    normalized_answer = _normalize(answer)
    hits = sum(1 for point in cleaned if _point_hit(point, normalized_answer))
    total = len(cleaned)
    return hits / total >= threshold, f"要点命中 {hits}/{total}"


__all__ = ["DEFAULT_THRESHOLD", "grade_by_rubric"]
