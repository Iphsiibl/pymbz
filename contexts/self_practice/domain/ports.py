"""冻结的端口契约（Day 1 冻结，规划 :135）。

**改这个文件必须组长同意，并同步组员 1 与所有受影响的人。**

依赖方向（规划 :126-127、决策 D-09）：
- `self_practice` 在这里**定义**端口；
- `exam_paper_generation` / `exam_grading` **实现**端口，并只允许 import 本模块的类型；
- 生产者不得依赖其它叶子上下文；`self_practice` 不得依赖生产者（import-linter 强制）。

题量与判分规则（需求书）：
- FR-014 :428 题量按内容总长度映射：<1500 字 → 10+3；1500–4000 → 12+4；>4000 → 15+5。
- FR-015 :432 场景分析固定 1 道；代码填空固定 1 道，仅当存在 ≥15 行代码块。
- FR-037 :634 章节考试固定 20 不定项 + 5 论述 + 1 代码填空 + 1 场景。
- FR-019 :448 不定项选择 / 代码填空走确定性判分；论述 / 场景题调批改 Agent。

作答格式（需求书 FR-019 :448、接口示例 :1021-1026）：
- indefinite → `list[int]` 选中选项下标，如 `[0, 2]`
- code       → `list[str]` 按挖空顺序的答案，如 `["len(arr)", "-1"]`
- essay / scenario → `str`
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, Sequence, runtime_checkable

from shared.common.enums import QuestionType


@dataclass(frozen=True, slots=True)
class QuestionPlan:
    """一次出题的题量分配。"""

    indefinite: int
    essay: int
    code: int
    scenario: int

    @property
    def total(self) -> int:
        return self.indefinite + self.essay + self.code + self.scenario


#: 章节考试固定题量（需求书 FR-037 :634）
CHAPTER_EXAM_PLAN = QuestionPlan(indefinite=20, essay=5, code=1, scenario=1)


@dataclass(frozen=True, slots=True)
class VideoSummary:
    """章节考试的出题素材（需求书 FR-036 :621-626）。"""

    video_id: str
    title: str
    summary: str


@dataclass(frozen=True, slots=True)
class VideoContent:
    """自主练习里单个视频的出题上下文（需求书 FR-012 :420）。"""

    video_id: str
    content: str


@dataclass(frozen=True, slots=True)
class Question:
    """一道题目。

    content 按题型不同（需求书接口示例 :1007-1010）：
    - indefinite: {"stem": str, "options": [{"label": "A", "text": str}, ...]}
    - essay:      {"stem": str}
    - code:       {"stem": str, "code": str, "blanks": int}   # code 里用 ___(N)___ 挖空
    - scenario:   {"scenario": str, "stem": str}

    reference_answer 同构：indefinite 为正确下标数组，code 为答案数组，
    essay / scenario 为 {"points": [str, ...]}（论述题要点 3-5 条，:461）。
    """

    question_id: str
    video_id: str | None
    question_type: QuestionType
    content: dict[str, Any]
    reference_answer: dict[str, Any]
    explanation: str = ""


@dataclass(frozen=True, slots=True)
class GradeResult:
    """一道题的判分结果（需求书 FR-019 :448、FR-020 :452）。"""

    question_id: str
    is_correct: bool
    score: float
    feedback: str


@runtime_checkable
class QuestionGenerationPort(Protocol):
    """出题端口，由 `exam_paper_generation` 实现。"""

    def plan_counts(self, *, content_length: int, has_code_block: bool) -> QuestionPlan:
        """按内容长度与是否含代码块给出题量分配。

        content_length 用 `shared.common.util.string_util.count_chars` 的口径（去掉代码块与标记）。
        has_code_block 用 `has_long_code_block` 的口径（≥15 行）。
        """
        ...

    def generate_by_video(
        self,
        *,
        video_contents: Sequence[VideoContent],
        plan: QuestionPlan,
    ) -> list[Question]:
        """按视频**并行**出题，再合并为一套题（需求书 :331-332、:822-823）。

        - `plan` 由调用方按**合并后总长度**用 `plan_counts` 算出（FR-014 :428、FR-016 :436）；
          `has_code_block` 取「任一视频含 ≥15 行代码块」。
        - 实现必须**按视频并行**调用 LLM；题量按各视频内容长度**比例分配**，
          **无单视频保底**（FR-016 :436）。
        - 单视频超时 / 失败**不影响其他视频**（:781、:823、:832）。
        - 失败视频的缺额从其他视频**补题**（:781）。
        - 每道题的 `video_id` 必须是对应视频，支撑溯源与分组展示（:332、:864）。
        - 返回题目数**可能少于** `plan.total`（代码填空静默跳过、失败未补足）。
        """
        ...

    def generate_chapter_exam(
        self,
        *,
        summaries: Sequence[VideoSummary],
        plan: QuestionPlan,
    ) -> list[Question]:
        """按视频摘要聚合出章节考试题（需求书 FR-037 :628-637）。

        调用方传 CHAPTER_EXAM_PLAN。
        """
        ...


@runtime_checkable
class GradingPort(Protocol):
    """批改端口，由 `exam_grading` 实现。"""

    def grade(self, *, question: Question, answer: Any) -> GradeResult:
        """判一道题。

        确定性判分（indefinite / code）必须不调 LLM；
        论述 / 场景题走 LLM 批改，LLM 不可用时抛 LLMUnavailableError，
        由调用方标记异常转人工、不阻塞其它题（需求书 :785、ACC-013 :1140）。
        """
        ...


__all__ = [
    "CHAPTER_EXAM_PLAN",
    "GradeResult",
    "GradingPort",
    "Question",
    "QuestionGenerationPort",
    "QuestionPlan",
    "VideoContent",
    "VideoSummary",
]
