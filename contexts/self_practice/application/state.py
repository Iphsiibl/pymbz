"""LangGraph 状态定义（N-01）。

设计要点：

- **state 瘦身**：`courseDocument` 全文与题目列表在 `persist_questions` 之后清空，
  判分时从 `practice_question` 读回；checkpoint 只留标识与结果，体积百字节级。
- **9 节点**：prepare / plan / generate / persist_questions / await_answer /
  collect_answers / grade / persist_answers / summarize；`stage` 记录进度。
- **一条图三条入口**：`mode="generate"` 在 `await_answer` 处 interrupt；
  `mode="grade"` 由 `Command(resume=...)` 从断点恢复；
  `mode="grade_existing"` 用于复用旧卷的新会话（无 checkpoint），从
  `collect_answers` 开始。
"""

from __future__ import annotations

from typing import Any, TypedDict

from contexts.self_practice.domain.ports import Question, QuestionPlan


class PracticeState(TypedDict, total=False):
    """一次练习 / 考试的图状态。所有字段可选，节点自行校验必需项。"""

    # —— 控制 ——
    mode: str  # "generate" | "grade" | "grade_existing"
    stage: str
    error: str | None
    session_prepared: bool  # 决策 D-26：会话已由接口层预占创建

    # —— 入参 ——
    student_id: str
    course_id: str | None
    course_title: str | None
    chapter_id: str | None
    session_type: str  # SessionType 的 value；存 str 避免自定义类型进 checkpoint
    video_ids: list[str]  # 原始 id（D-18：后端读 content_md）
    summaries: list[dict[str, Any]]  # 章节考试：前端传的 title + summary
    auth_token: str | None  # 鉴权预留，不校验

    # —— 出题（persist_questions 后清空）——
    contents: list[dict[str, str]]  # {"video_id": ..., "content": ...}
    warnings: list[dict[str, Any]]
    plan: QuestionPlan | None  # 落库后清空，避免自定义类型进 checkpoint
    questions: list[Question]

    # —— 会话 ——
    practice_id: str

    # —— 判分 ——
    answers: list[dict[str, Any]]
    # 存 dict 而非 dataclass：checkpoint 用 msgpack 序列化，自定义类型未来会被禁
    results: list[dict[str, Any]]
    manual_ids: list[str]  # 批改异常转人工的题；不计入分数

    # —— 汇总 ——
    total_score: float
    full_score: float
    correct_count: int
    question_count: int


__all__ = ["PracticeState"]
