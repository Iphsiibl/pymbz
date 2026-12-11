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

from contexts.self_practice.domain.ports import QuestionPlan

#: 系统提示：约束角色与三条硬性要求（端口契约 §3 关键约定 6）
SYSTEM_PROMPT = """你是教育出题专家。请严格基于给定的课件内容出题，只输出 JSON。

硬性要求：
1. 只依据给定内容出题，不得引入外部知识，不得编造事实。
2. 概念类题型忽略代码块，只基于文字讲解出题。
3. 按正确语义理解并纠正 OCR / 转写错字，不要照搬错字。
4. 不要输出任何解释文字、Markdown 围栏之外的补充说明或结尾注释。"""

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
- scenario：scenario 为场景描述，stem 为提问；points 为 3-5 条解题思路要点。
- explanation：解析，可为空字符串。"""


def build_generation_prompt(*, content: str, plan: QuestionPlan) -> str:
    """组装单个视频的出题 Prompt。

    Args:
        content: 该视频的课件正文（`courseDocument`）。
        plan: 分配给该视频的题量。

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
    return (
        f"课件内容：\n---\n{content}\n---\n\n"
        f"请基于以上内容出题，题量要求：\n" + "\n".join(counts) + "\n\n"
        f"输出 JSON，结构如下（字段顺序不限）：\n{shape}\n\n{_FIELD_RULES}"
    )
