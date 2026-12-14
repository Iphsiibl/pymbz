"""题干去重（domain 纯函数，不依赖数据库 / 网络 / 框架）。

背景：题量按课件字数映射（FR-014），但知识点密度可能低于题量，
LLM 会换措辞反复考同一考点。本模块作为 Prompt 之外的**确定性兜底**。

## 为什么不用「相似度 + 填充词白名单」

早期版本要求「差异字符全部落在白名单内」才算重复，实测有两个致命问题：

1. **阈值是死参数**：白名单与阈值同时成立，白名单是瓶颈，
   阈值从 0.8 调到 0.65 一道题都不会多删（实测 22 道题首轮丢弃 0 → 0）。
2. **纯相似度会误删考点**：LCS / min(len) 量的是**句式模板重合度**。
   「下列哪些任务属于监督学习常见任务」与「…无监督学习常见任务」
   相似度为 1.000（短的那条被长的完全包含），但考点相反。

## 现在的判定口径

1. **模板剥离**：去掉「关于 / 下列说法正确的是 / 请论述 …」这类提问骨架，
   只留内容槽位。15 道不定项里有 12 道是同一模板，剥离后才看得到考点。
2. **槽位相似度**：LCS 长度 / 较短槽位长度，>= 阈值视为同一考点。
3. **极性保护**：差异里出现否定词（无 / 不 / 非 / 未）或反义词对
   （过拟合 / 欠拟合）时**不判重**——考点相反，不能合并。
4. **过短保护**：剥离后槽位太短（模板吃太多）时不参与判重，避免误删。

阈值这次**真正生效**：它作用在剥离模板后的槽位上。

不使用向量或外部服务——纯字符串计算，结果可复现，便于单测。

**依赖约束**：只允许 import 标准库与 `contexts.self_practice.domain.ports`，
不得 import 任何 infrastructure（`.importlinter` 的 `producer-layers` 契约强制）。
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from contexts.self_practice.domain.ports import Question

#: 判定重复的槽位相似度阈值。
#: 0.85 能区分「ROC 曲线与 AUC」与「PR 曲线与 PR-AUC」这类字面高度相似的不同指标
#: （实测槽位相似度 0.818），同时仍能合并「测试集的使用」与「测试集」这类同考点改写。
_DEFAULT_THRESHOLD = 0.85

#: 归一化时去掉的字符：空白与中英文标点符号
_NOISE_RE = re.compile(r"[\s，。、；：？！“”‘’（）《》【】,.;:?!" r"'()\[\]{}<>—…·\-]+")

#: 提问骨架词组（按长度降序匹配，避免「正确」吃掉「正确率」）。
#: 只放**不携带考点信息**的句式用词；考点词（监督学习、召回率…）不在其中。
_TEMPLATE_WORDS = (
    "下列描述哪一项是符合课件内容的",
    "并分别说明它们的常见成因",
    "在机器学习流程中的不同作用",
    "并给出至少两种改进措施",
    "下列说法正确的有哪些",
    "下列哪些任务属于",
    "下列说法正确的是",
    "下列说法错误的有",
    "下列说法正确的有",
    "下列描述正确的是",
    "下列哪些属于",
    "分析可能的原因",
    "模型出现了什么问题",
    "并简要说明其作用",
    "课件中提到的",
    "并说明其作用",
    "根据课件内容",
    "符合课件内容",
    "下列说法",
    "下列描述",
    "常见任务",
    "常见手段",
    "请论述",
    "请解释",
    "请说明",
    "请列举",
    "请判断",
    "改进措施",
    "简要说明",
    "并说明",
    "关于",
    "以下",
    "下列",
    "哪些",
    "属于",
    "课件内容",
    "课件中",
    "的说法",
    "的含义",
    "的区别",
    "的作用",
    "的用途",
    "的使用",
    "产生原因",
    "可能原因",
    "正确的是",
    "错误的有",
    "正确的有",
    "以及",
    "给出",
    "至少",
    "两种",
    "说法",
)
_TEMPLATE_RE = re.compile("|".join(re.escape(word) for word in _TEMPLATE_WORDS))

#: 否定词：差异里出现说明考点相反（「监督学习」vs「无监督学习」）
_POLAR_CHARS = frozenset("无不非未")

#: 反义词对：出现其中一个在左、另一个在右时，不判重
_POLAR_PAIRS = (("过拟合", "欠拟合"),)

#: 剥离后槽位短于这个长度，说明模板吃太多，不参与判重
_MIN_SLOT = 2


def normalize_stem(text: str) -> str:
    """题干归一化：去掉空白与标点并转小写。"""
    return _NOISE_RE.sub("", text or "").lower()


def extract_slot(text: str) -> str:
    """剥离提问骨架，得到内容槽位（如「训练集验证集和测试集」）。"""
    normalized = normalize_stem(text)
    return _TEMPLATE_RE.sub("", normalized).strip()


def _lcs_length(left: str, right: str) -> int:
    """最长公共子序列长度（滚动数组，题干短，O(n*m) 足够）。"""
    if not left or not right:
        return 0
    previous = [0] * (len(right) + 1)
    for char in left:
        current = [0]
        for index, other in enumerate(right, start=1):
            if char == other:
                current.append(previous[index - 1] + 1)
            else:
                current.append(max(previous[index], current[-1]))
        previous = current
    return previous[-1]


def similarity(left: str, right: str) -> float:
    """两个文本的相似度（LCS / 较短长度），范围 0.0–1.0。

    注意：应在**剥离模板后的槽位**上调用，否则量到的是句式重合度。
    """
    if not left or not right:
        return 0.0
    return _lcs_length(left, right) / min(len(left), len(right))


def _diff_chars(left: str, right: str) -> set[str]:
    """两段文本的差异字符（只取替换 / 新增 / 删除部分）。"""
    diff: set[str] = set()
    if len(left) < len(right):
        left, right = right, left
    # 逐字符求差集即可：题干短，不需要 difflib 的精细对齐
    diff.update(set(left) ^ set(right))
    return diff


def _has_polarity_conflict(left: str, right: str) -> bool:
    """两题考点是否相反（否定词差异或反义词对）。"""
    if _diff_chars(left, right) & _POLAR_CHARS:
        return True
    return any(
        (first in left and second in right) or (second in left and first in right)
        for first, second in _POLAR_PAIRS
    )


def is_duplicate(left: str, right: str, threshold: float = _DEFAULT_THRESHOLD) -> bool:
    """两个**原始题干**是否指向同一考点。

    Args:
        left: 原始题干（未剥离模板）。
        right: 原始题干（未剥离模板）。
        threshold: 槽位相似度阈值。

    Returns:
        True 表示重复；槽位过短或考点相反时一律返回 False。
    """
    slot_left, slot_right = extract_slot(left), extract_slot(right)
    if len(slot_left) < _MIN_SLOT or len(slot_right) < _MIN_SLOT:
        return False  # 模板吃太多，无法判断，不冒险判重
    if _has_polarity_conflict(slot_left, slot_right):
        return False
    return similarity(slot_left, slot_right) >= threshold


def stem_of(question: Question) -> str:
    """取题目用于比较的文本：论述/场景优先用题干，退化为场景描述。"""
    content = question.content or {}
    for key in ("stem", "scenario"):
        value = content.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def partition_questions(
    questions: Sequence[Question],
    *,
    threshold: float = _DEFAULT_THRESHOLD,
    existing: Sequence[Question] = (),
) -> tuple[list[Question], list[Question]]:
    """把题目分成「保留」与「疑似重复」两组。

    **只在同题型内比较**：契约要求四种题型都有题（FR-014 / FR-015），
    同一考点用不定项和论述各问一次是合理的，跨题型去重会破坏题量结构。

    补题场景需要知道哪些被判定为重复：如果补题后题量仍不足，
    由上层决定是否回填（见 `LLMQuestionGenerator._ensure_quota`）。

    Args:
        questions: 待处理的题目。
        threshold: 判定重复的槽位相似度阈值。
        existing: 已保留的题目，用于跨批次比较。

    Returns:
        `(保留列表, 被判定重复的列表)`；无题干的题目一律保留。
    """
    kept: list[Question] = []
    dropped: list[Question] = []
    kept_by_type: dict[object, list[Question]] = {}
    for item in existing:
        kept_by_type.setdefault(item.question_type, []).append(item)

    for question in questions:
        stem = stem_of(question)
        if not stem.strip():
            kept.append(question)
            continue
        same_type = kept_by_type.setdefault(question.question_type, [])
        if any(is_duplicate(stem, stem_of(other), threshold) for other in same_type):
            dropped.append(question)
            continue
        kept.append(question)
        same_type.append(question)
    return kept, dropped


def dedup_questions(
    questions: Sequence[Question],
    *,
    threshold: float = _DEFAULT_THRESHOLD,
) -> list[Question]:
    """按考点去重，保留先出现的题目（生成顺序即优先级）。"""
    return partition_questions(questions, threshold=threshold)[0]
