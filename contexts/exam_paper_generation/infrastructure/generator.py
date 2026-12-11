"""出题适配器：实现 `QuestionGenerationPort`（infrastructure）。

需求依据：

- 决策 D-17：出题**按视频并行**，题量按内容长度比例分配、无单视频保底；
  单视频超时 / 失败**不阻塞**其他视频；失败缺额从其他视频补题；
  每道题 `video_id` 必须是来源视频。
- 需求书 `:784`：LLM 输出非 JSON → 重试一次 → 仍失败则丢弃该题并记日志，不中断整批
  （重试由 `LLMPort.complete_json` 内部完成）。

**本轮（Day 3）范围**：`plan_counts` + `generate_by_video`（并行 + 失败隔离 + 逐题结构校验）。
缺额补题留 Day 4，`generate_chapter_exam` 留 Day 6。

**依赖约束**：生产者 infrastructure 只允许依赖 `shared` 与
`contexts.self_practice.domain.ports`（`.importlinter` 强制）。
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from contexts.exam_paper_generation.domain.blanking import blank_code, count_blanks
from contexts.exam_paper_generation.domain.planning import allocate_counts, plan_counts
from contexts.exam_paper_generation.domain.prompts import (
    QUESTION_LIST_SCHEMA,
    SYSTEM_PROMPT,
    build_generation_prompt,
)
from contexts.self_practice.domain.ports import (
    Question,
    QuestionPlan,
    VideoContent,
    VideoSummary,
)
from shared.common.enums import QuestionType
from shared.common.exception import ValidationError
from shared.common.util.string_util import count_chars, has_long_code_block
from shared.infrastructure.llm.port import LLMPort
from shared.infrastructure.observability import get_logger

logger = get_logger(__name__)

#: 不定项固定 4 个选项，label 按位置固定（端口契约 §2）
_OPTION_LABELS = ("A", "B", "C", "D")

#: 代码填空每题挖空数量上限
_MAX_BLANKS = 3


def _require_str(item: dict[str, Any], key: str) -> str:
    value = item.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"字段 {key} 必须是非空字符串")
    return value.strip()


def _require_points(item: dict[str, Any]) -> list[str]:
    points = item.get("points")
    if not isinstance(points, list):
        raise ValidationError("points 必须是字符串数组")
    cleaned = [point.strip() for point in points if isinstance(point, str) and point.strip()]
    if not cleaned:
        raise ValidationError("points 必须是非空字符串数组")
    return cleaned


class LLMQuestionGenerator:
    """实现 `QuestionGenerationPort`：按视频并行出题，单视频失败隔离。"""

    def __init__(self, *, llm: LLMPort, timeout: float = 30.0, max_workers: int = 4) -> None:
        self._llm = llm
        self._timeout = timeout
        self._max_workers = max_workers

    # ------------------------------------------------------------------ 端口方法

    def plan_counts(self, *, content_length: int, has_code_block: bool) -> QuestionPlan:
        """题量映射，委托给 domain 纯函数。"""
        return plan_counts(content_length=content_length, has_code_block=has_code_block)

    def generate_by_video(
        self,
        *,
        video_contents: Sequence[VideoContent],
        plan: QuestionPlan,
    ) -> list[Question]:
        """按视频并行出题，再合并为一套题（决策 D-17）。

        单视频超时 / 失败不阻塞其他视频；返回题目数可能少于 `plan.total`。
        """
        if not video_contents:
            return []

        shares = allocate_counts(
            plan=plan,
            lengths={item.video_id: count_chars(item.content) for item in video_contents},
            code_video_ids={
                item.video_id for item in video_contents if has_long_code_block(item.content)
            },
        )
        tasks = [
            (item, shares[item.video_id])
            for item in video_contents
            if shares[item.video_id].total > 0
        ]
        if not tasks:
            return []

        questions: list[Question] = []
        with ThreadPoolExecutor(max_workers=min(self._max_workers, len(tasks))) as pool:
            futures = {
                pool.submit(self._generate_for_video, item, share): item.video_id
                for item, share in tasks
            }
            for future, video_id in futures.items():
                try:
                    questions.extend(future.result(timeout=self._timeout))
                except Exception as exc:
                    # 单视频失败必须隔离，不能中断整批（需求书 :781、:823、:832）。
                    # 这里刻意捕获宽异常：LLM 不可用、JSON 非法、超时、结构异常都算该视频失败。
                    logger.warning("视频 %s 出题失败，已跳过：%s", video_id, exc)

        return questions

    def generate_chapter_exam(
        self,
        *,
        summaries: Sequence[VideoSummary],
        plan: QuestionPlan,
    ) -> list[Question]:
        """章节考试出题（Day 6 实现）。"""
        raise NotImplementedError

    # ------------------------------------------------------------------ 单视频出题

    def _generate_for_video(self, video: VideoContent, plan: QuestionPlan) -> list[Question]:
        """单个视频出题：一次 LLM 调用，逐题校验，不合格丢弃并记日志。"""
        prompt = build_generation_prompt(content=video.content, plan=plan)
        data = self._llm.complete_json(prompt, schema=QUESTION_LIST_SCHEMA, system=SYSTEM_PROMPT)
        return self._parse_questions(data, video_id=video.video_id)

    def _parse_questions(self, data: Any, *, video_id: str) -> list[Question]:
        items = data.get("questions") if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise ValidationError("LLM 出题结果缺少 questions 数组")

        questions: list[Question] = []
        for item in items:
            try:
                questions.append(self._build_question(item, video_id=video_id))
            except (ValidationError, KeyError, TypeError, ValueError) as exc:
                # 丢弃该题并记日志，不中断整批（需求书 :784）
                logger.warning("丢弃不合格题目 video=%s reason=%s item=%s", video_id, exc, item)
        return questions

    def _build_question(self, item: Any, *, video_id: str) -> Question:
        if not isinstance(item, dict):
            raise ValidationError("题目不是对象")
        question_type = QuestionType(item["type"])
        builders = {
            QuestionType.INDEFINITE: self._build_indefinite,
            QuestionType.ESSAY: self._build_essay,
            QuestionType.CODE: self._build_code,
            QuestionType.SCENARIO: self._build_scenario,
        }
        content, reference = builders[question_type](item)
        explanation = item.get("explanation")
        return Question(
            question_id=f"q_{uuid.uuid4().hex[:8]}",
            video_id=video_id,
            question_type=question_type,
            content=content,
            reference_answer=reference,
            explanation=explanation.strip() if isinstance(explanation, str) else "",
        )

    # ------------------------------------------------------------------ 各题型结构

    @staticmethod
    def _build_indefinite(item: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        stem = _require_str(item, "stem")
        options = item.get("options")
        if not isinstance(options, list) or len(options) != len(_OPTION_LABELS):
            raise ValidationError("不定项必须固定 4 个选项")

        normalized: list[dict[str, str]] = []
        for index, option in enumerate(options):
            if not isinstance(option, dict):
                raise ValidationError("选项不是对象")
            # label 按位置固定为 A/B/C/D，不信任模型给的 label（答案用下标，不依赖 label）
            normalized.append(
                {"label": _OPTION_LABELS[index], "text": _require_str(option, "text")}
            )

        answer = item.get("answer")
        if not isinstance(answer, list) or not answer:
            raise ValidationError("不定项答案必须是非空下标数组")
        if not all(
            isinstance(index, int) and not isinstance(index, bool) and 0 <= index < 4
            for index in answer
        ):
            raise ValidationError("不定项答案下标必须是 0-3 的整数")

        return {"stem": stem, "options": normalized}, {"answer": list(answer)}

    @staticmethod
    def _build_essay(item: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        return {"stem": _require_str(item, "stem")}, {"points": _require_points(item)}

    @staticmethod
    def _build_code(item: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        stem = _require_str(item, "stem")
        code = _require_str(item, "code")
        if count_blanks(code):
            raise ValidationError("code 里已含挖空占位符，应提供完整代码")

        blanks = item.get("blanks", 1)
        if (
            not isinstance(blanks, int)
            or isinstance(blanks, bool)
            or not 1 <= blanks <= _MAX_BLANKS
        ):
            raise ValidationError(f"blanks 必须是 1-{_MAX_BLANKS} 的整数")

        blanked, answers = blank_code(code=code, blanks=blanks)
        return {"stem": stem, "code": blanked, "blanks": blanks}, {"answer": answers}

    @staticmethod
    def _build_scenario(item: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        content = {
            "scenario": _require_str(item, "scenario"),
            "stem": _require_str(item, "stem"),
        }
        return content, {"points": _require_points(item)}
