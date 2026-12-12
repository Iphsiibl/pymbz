"""批改 Prompt 模板（domain 纯字符串，不依赖任何基础设施）。

需求依据：

- FR-019 `:448`：论述 / 场景题调批改 Agent 回填 isCorrect / score / feedback。
- 需求书 `:523`：批改 Agent 的职责是「rubric 确定性校验 + LLM 评分解释」；
  `:682` 要求判分统计用确定性代码，LLM 只做评分与解释。
- 端口契约 §3 关键约定 3：判分规则用确定性代码兜底，LLM 只做评分与解释。

因此这里只让 LLM 返回「是否达标」与「反馈文字」，`score` 由适配器按口径 A
（答对 1 分、答错 0 分）确定性计算，不信任模型给的分值。

**依赖约束**：只允许 import 标准库、`shared.common` 与
`contexts.self_practice.domain.ports`（`.importlinter` 的 `producer-layers` 契约强制）。
"""

from __future__ import annotations

import json

from contexts.self_practice.domain.ports import Question
from shared.common.enums import QuestionType

#: 系统提示：约束角色、判分依据与输出格式。
GRADING_SYSTEM_PROMPT = """你是教育批改专家。请依据题目与参考答案要点批改学生作答，只输出 JSON。

硬性要求：
1. 只依据给定的题目与参考要点判断，不得引入外部知识。
2. is_correct 必须是布尔值：要点基本齐全为 true，否则为 false。
3. feedback 用中文指出具体不足或肯定，不要空泛；不要输出解释文字、Markdown 围栏或补充说明。
4. 评分只看是否覆盖参考要点；学生用关键词或短句罗列要点也算覆盖，不因表达方式、逻辑结构、
   语言组织扣分（本项目论述 / 场景题按知识点覆盖判分）。"""

#: 传给 `LLMPort.complete_json(schema=...)` 的结构约束。
#: 注意：`shared` 侧只做 required + 顶层粗类型校验，字段取值仍由适配器自校验。
GRADING_SCHEMA: dict[str, object] = {
    "type": "object",
    "required": ["is_correct", "feedback"],
    "properties": {
        "is_correct": {"type": "boolean"},
        "feedback": {"type": "string"},
    },
}


def build_grading_prompt(*, question: Question, answer: str) -> str:
    """组装主观题批改 Prompt。

    Args:
        question: 待批改的论述 / 场景题，`reference_answer` 提供 rubric 要点。
        answer: 学生自然作答文本。

    Returns:
        完整用户提示词，包含题干、场景、参考要点、学生作答与输出要求。
    """
    points = question.reference_answer.get("points")
    rubric = (
        json.dumps(points, ensure_ascii=False)
        if isinstance(points, list)
        else "（无参考要点）"
    )
    kind = "场景分析题" if question.question_type is QuestionType.SCENARIO else "论述题"
    lines = [f"题型：{kind}", f"题干：{question.content.get('stem', '')}"]
    scenario = question.content.get("scenario")
    if scenario:
        lines.append(f"场景：{scenario}")
    lines.extend(
        [
            f"参考答案要点：{rubric}",
            f"学生作答：{answer}",
            '请判断是否答对并给出具体反馈，输出 JSON：{"is_correct": true, "feedback": "..."}',
        ]
    )
    return "\n".join(lines)
