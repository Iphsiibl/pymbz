"""出题 Prompt 模板（domain 纯字符串，不依赖任何基础设施）。

需求依据：

- 端口契约 §3 关键约定 6：出题 Prompt 必须写明
  「概念类题型忽略代码块，只基于文字讲解出题」与
  「按正确语义理解并纠正 OCR / 转写错字，不照搬错字」（需求书 `:465-467`）。
- 需求书 `:460-464`：不定项固定 4 选项；论述要点 3-5 条；
  代码填空按编号 `___(N)___` 挖空；场景题含场景描述与题干。
- 需求书 `:784`：LLM 输出非 JSON → 重试一次 → 仍失败丢弃该题并记日志
  （重试由 `LLMPort.complete_json` 内部完成）。

**依赖约束**：只允许 import 标准库与 `contexts.self_practice.domain.ports`。
"""

from __future__ import annotations

import json
from collections.abc import Sequence

from contexts.self_practice.domain.ports import QuestionPlan

#: 系统提示：约束角色与硬性要求（端口契约 §3 关键约定 6）
SYSTEM_PROMPT = """你是教育出题专家。请严格基于给定的课件内容出题，只输出 JSON。

硬性要求：
1. 只依据给定内容出题，不得引入外部知识，不得编造事实。
2. 概念类题型忽略代码块，只基于文字讲解出题。
3. **先纠错再出题**：出题前先在心里把课件改写规整——纠正 OCR / 转写错字、
   补全残缺断句、统一术语写法；若原文表述明显矛盾，按上下文取合理语义，
   不要照搬错误，也不要在题干里出现错字。
4. 不要输出任何解释文字、Markdown 围栏之外的补充说明或结尾注释。
5. **严禁重复**：不同题目的题干不得高度相似，不得只换措辞重复同一问法。
6. **题型与考点分离**：同一个知识点不要用两种题型重复考；
   不定项、论述、场景三种题应尽量覆盖**不同**知识点或不同维度。

当课件知识点数量少于题量时，**不要重复出题，也不要引入课件外知识**，
而是对同一知识点换不同的考察维度。可用的考察维度（按需选用，不必全部覆盖）：
- 概念理解：定义、核心特征、它解决什么问题
- 对比辨析：两个易混概念的区别与联系
- 适用场景：什么情况下该用它、什么情况下不该用
- 因果推理：为什么会这样、会导致什么结果
- 原因追溯：给出结果或现象，追问导致它的原因
- 常见误区：哪些说法看起来对但其实错
- 前后顺序：步骤的先后、流程中的关键环节
- 反向判断：给出结论或现象，反推它属于哪一类
- 应用辨析：给一个具体小例子，判断它属于哪种情况
- **情景分析**：给一个具体场景（带数据或现象，如「训练集 99%、测试集 62%」），
  让学生先判断出了什么问题，再分析可能原因，最后给出改进措施

注意：换维度只是换**提问角度**，判断依据必须仍然来自课件原文，
不得借机引入课件之外的通识、常识或领域知识。"""

#: 传给 `LLMPort.complete_json(schema=...)` 的顶层结构约束。
#: 注意：`shared` 侧只做 required + 顶层粗类型校验，单题内部结构由适配器自校验。
QUESTION_LIST_SCHEMA: dict[str, object] = {
    "type": "object",
    "required": ["questions"],
    "properties": {"questions": {"type": "array"}},
}

#: 单道题的输出形状示例（写进 Prompt，让模型照着产出）
_OUTPUT_SHAPE: dict[str, object] = {
    "questions": [
        {
            "type": "indefinite",
            "stem": "题干",
            "options": [
                {"label": "A", "text": "选项内容"},
                {"label": "B", "text": "选项内容"},
                {"label": "C", "text": "选项内容"},
                {"label": "D", "text": "选项内容"},
            ],
            "answer": [0, 2],
            "explanation": "解析，可为空字符串",
        },
        {
            "type": "essay",
            "stem": "题干",
            "points": ["要点 1", "要点 2", "要点 3"],
            "explanation": "解析，可为空字符串",
        },
        {
            "type": "code",
            "stem": "补全下列代码",
            "code": "完整可运行代码，不要自己挖空",
            "blanks": 1,
            "explanation": "解析，可为空字符串",
        },
        {
            "type": "scenario",
            "scenario": "场景描述",
            "stem": "提问",
            "points": ["思路要点 1", "思路要点 2", "思路要点 3"],
            "explanation": "解析，可为空字符串",
        },
    ]
}

_FIELD_RULES = """字段要求：
- indefinite：options 固定 4 个（A/B/C/D）；answer 为正确选项下标数组（从 0 起），可多选。
- essay：points 为 3-5 条要点。
- code：code 必须是完整代码，不要自己挖空（系统会按 blanks 挖空）；blanks 为 1-3 的整数。
  代码题要求：
  * 优先使用课件中**真实出现**的代码；不要为了凑行数而堆砌 `a = 1`、`b = 2` 这类无意义赋值；
  * 代码必须围绕一个明确的功能（如「把输入值乘以 17」），且核心计算只有一处，便于挖空；
  * stem 必须说明补全的那一处做什么，例如「补全 `result = ___`，
    使函数返回输入值乘以 17 的结果」；
  * 不要写 `step_0 = ...`、`step_1 = ...` 这种递增命名的示例堆砌。
- scenario：scenario 为场景描述，stem 为提问；points 为 3-5 条解题思路要点。
- explanation：解析，可为空字符串。"""


def build_generation_prompt(
    *,
    content: str,
    plan: QuestionPlan,
    existing_stems: Sequence[str] = (),
) -> str:
    """组装单个视频的出题 Prompt。

    Args:
        content: 该视频的课件正文（`courseDocument`）。
        plan: 分配给该视频的题量。
        existing_stems: 本套题里**已经出现过**的题干；补题时传入，
            让模型换考点 / 换维度，而不是重复出题。

    Returns:
        完整的用户提示词。
    """
    counts = [
        f"- 不定项选择 {plan.indefinite} 道",
        f"- 论述题 {plan.essay} 道",
        f"- 代码填空 {plan.code} 道",
        f"- 场景分析 {plan.scenario} 道",
    ]
    shape = json.dumps(_OUTPUT_SHAPE, ensure_ascii=False, indent=2)
    avoid = ""
    if existing_stems:
        listed = "\n".join(f"- {stem}" for stem in existing_stems)
        avoid = (
            "\n\n以下题干**已经考过**，新题不得与它们重复，请换知识点或换考察维度：\n"
            f"{listed}\n"
        )
    return (
        f"课件内容：\n---\n{content}\n---\n\n"
        f"请基于以上内容出题，题量要求：\n" + "\n".join(counts) + "\n\n"
        f"输出 JSON，结构如下（字段顺序不限）：\n{shape}\n\n{_FIELD_RULES}"
        f"{avoid}"
    )
