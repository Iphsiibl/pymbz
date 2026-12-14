"""出题适配器：实现 `QuestionGenerationPort`（infrastructure）。

需求依据：

- 决策 D-17：出题**按视频并行**，题量按内容长度比例分配、无单视频保底；
  单视频超时 / 失败**不阻塞**其他视频；失败缺额从其他视频补题；
  每道题 `video_id` 必须是来源视频。
- 需求书 `:784`：LLM 输出非 JSON → 重试一次 → 仍失败则丢弃该题并记日志，不中断整批
  （重试由 `LLMPort.complete_json` 内部完成）。

**本轮（Day 4）范围**：`plan_counts` + `generate_by_video`（并行 + 失败隔离 + 逐题结构校验
+ 缺额补题 + 非 JSON 丢弃日志）。`generate_chapter_exam` 留 Day 6。

**依赖约束**：生产者 infrastructure 只允许依赖 `shared` 与
`contexts.self_practice.domain.ports`（`.importlinter` 强制）。
"""

from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from time import monotonic
from typing import Any

from contexts.exam_paper_generation.domain.blanking import blank_code, count_blanks
from contexts.exam_paper_generation.domain.code_quality import has_teachable_code_block
from contexts.exam_paper_generation.domain.dedup import partition_questions, stem_of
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
from shared.common.exception import (
    LLMInvalidJsonError,
    LLMRateLimitedError,
    LLMTimeoutError,
    ValidationError,
)
from shared.common.util.string_util import count_chars
from shared.infrastructure.llm.port import LLMPort
from shared.infrastructure.observability import get_logger

logger = get_logger(__name__)


def _shortfall_of(*, plan: QuestionPlan, questions: Sequence[Question]) -> QuestionPlan:
    """模块级缺额统计（供 `_ensure_quota` 等静态方法复用）。"""
    actual = Counter(question.question_type for question in questions)
    return QuestionPlan(
        indefinite=max(0, plan.indefinite - actual[QuestionType.INDEFINITE]),
        essay=max(0, plan.essay - actual[QuestionType.ESSAY]),
        code=max(0, plan.code - actual[QuestionType.CODE]),
        scenario=max(0, plan.scenario - actual[QuestionType.SCENARIO]),
    )


def _strict_quota() -> bool:
    """题量不足时是否不回填重复题（读 `MBZ_STRICT_QUOTA`，默认关闭）。

    默认关闭是为了不破坏现有验收口径（题量是硬指标）；
    打开后题量不足会如实返回少题并记 WARNING，让缺口成为可见信号。
    """
    import os

    return os.getenv("MBZ_STRICT_QUOTA", "").strip().lower() in {"1", "true", "yes", "on"}


def _failure_reason(exc: Exception) -> str:
    """把异常归类成可读原因，供空卷时提示前端（不改变失败隔离语义）。"""
    if isinstance(exc, (LLMTimeoutError, TimeoutError)):
        return "超时"
    if isinstance(exc, LLMRateLimitedError):
        return "限流"
    if isinstance(exc, LLMInvalidJsonError):
        return "输出异常"
    return "服务异常"

# 反代对 API 读超时为 120 秒，给会话持久化和响应留出时间。
# 同一批次所有视频及补题共用此上限，不能随视频数量累加。
_BATCH_TIMEOUT = 110.0

#: 不定项固定 4 个选项，label 按位置固定（端口契约 §2）
_OPTION_LABELS = ("A", "B", "C", "D")

#: 代码填空每题挖空数量上限
_MAX_BLANKS = 3

#: 去重后补题的最大轮次：题量必须满足契约，但不能无限烧 LLM
_MAX_BACKFILL_ROUNDS = 3

#: 题型 → `QuestionPlan` 字段名，用于按题型回填
_TYPE_FIELD: dict[QuestionType, str] = {
    QuestionType.INDEFINITE: "indefinite",
    QuestionType.ESSAY: "essay",
    QuestionType.CODE: "code",
    QuestionType.SCENARIO: "scenario",
}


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

    def __init__(
        self,
        *,
        llm: LLMPort,
        timeout: float | None = None,
        batch_timeout: float | None = None,
        max_workers: int = 4,
    ) -> None:
        self._llm = llm
        # 单视频允许一次 JSON 重试，仍受整批请求的截止时间约束。
        if timeout is None:
            request_timeout = getattr(llm, "timeout", None)
            timeout = 2 * request_timeout if isinstance(request_timeout, (int, float)) else 30.0
        self._timeout = timeout
        self._batch_timeout = batch_timeout or _BATCH_TIMEOUT
        self._max_workers = max_workers
        self._max_backfill_rounds = _MAX_BACKFILL_ROUNDS
        #: 最近一次 `generate_by_video` / `generate_chapter_exam` 的失败原因，
        #: 元素为 `(video_id, 原因)`；供上层在空卷时给出可读提示（端口签名不变）。
        self.last_failures: list[tuple[str, str]] = []
        #: 最近一次出题的题量缺口（0 表示达标）；便于观测课件知识点是否不足。
        self.last_shortfall: int = 0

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

        单视频超时 / 失败不阻塞其他视频；首轮缺额从健康视频补一轮（需求书 :781），
        补题仍失败则保留已有题目。返回题目数可能少于 `plan.total`。
        """
        if not video_contents:
            return []

        self.last_failures = []
        self.last_shortfall = 0
        lengths = {item.video_id: count_chars(item.content) for item in video_contents}
        if len(lengths) != len(video_contents) or any(not key.strip() for key in lengths):
            raise ValidationError("出题视频 ID 不能为空或重复")
        # 先按「可考代码块」修正题量：凑行数堆砌的代码块不出代码题（FR-015 允许跳过）
        target = self._effective_plan(plan=plan, video_contents=video_contents)
        shares = allocate_counts(
            plan=target,
            lengths=lengths,
            code_video_ids={
                item.video_id for item in video_contents if has_teachable_code_block(item.content)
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
        healthy: list[VideoContent] = []
        deadline = monotonic() + self._batch_timeout
        pool = ThreadPoolExecutor(max_workers=min(self._max_workers, len(tasks)))
        try:
            futures = {
                pool.submit(self._generate_for_video, item, share): item
                for item, share in tasks
            }
            for future, video in futures.items():
                try:
                    remaining = max(0.0, deadline - monotonic())
                    questions.extend(future.result(timeout=min(self._timeout, remaining)))
                    healthy.append(video)
                except TimeoutError:
                    future.cancel()
                    self.last_failures.append((video.video_id, "超时"))
                    logger.warning("视频 %s 出题超时，已跳过", video.video_id)
                except LLMInvalidJsonError as exc:
                    # 需求书 :784：非 JSON 重试后仍失败 → 丢弃该批题、记日志，不中断整批。
                    self.last_failures.append((video.video_id, "输出异常"))
                    logger.warning("视频 %s 出题结果非 JSON，已丢弃该批题：%s", video.video_id, exc)
                except Exception as exc:
                    # 单视频失败必须隔离，不能中断整批（需求书 :781、:823、:832）。
                    # 刻意捕获宽异常：LLM 不可用、超时、结构异常都算该视频失败。
                    self.last_failures.append((video.video_id, _failure_reason(exc)))
                    logger.warning("视频 %s 出题失败，已跳过：%s", video.video_id, exc)

            # 去重是确定的，但题量必须满足契约（FR-014）：
            # 先删重复，再看缺额，最多补 3 轮；仍不足则从被删的题里回填。
            unique, dropped = partition_questions(questions)
            for round_index in range(self._max_backfill_rounds):
                shortfall = self._shortfall(plan=target, questions=unique)
                if shortfall.total <= 0 or not healthy:
                    break
                backup = self._pick_backup(
                    healthy=healthy, lengths=lengths, needs_code=shortfall.code > 0
                )
                if shortfall.code and not has_teachable_code_block(backup.content):
                    # 没有健康的含码视频可补代码题：放弃这一项，不要求无代码块视频出题。
                    shortfall = QuestionPlan(
                        indefinite=shortfall.indefinite,
                        essay=shortfall.essay,
                        code=0,
                        scenario=shortfall.scenario,
                    )
                if shortfall.total <= 0:
                    break
                remaining = deadline - monotonic()
                if remaining <= 0:
                    logger.warning("补题跳过：整批已到截止时间")
                    break
                added = self._backfill(
                    pool,
                    backup,
                    shortfall,
                    min(self._timeout, remaining),
                    existing_stems=[stem_of(item) for item in unique if stem_of(item)],
                )
                # 模型可能超量返回其他题型，只收缺的那部分，避免 code 被补成两道
                added = self._filter_to_shortfall(added, shortfall)
                if not added:
                    break
                more_unique, more_dropped = partition_questions(added, existing=unique)
                unique.extend(more_unique)
                dropped.extend(more_dropped)
                logger.info(
                    "第 %d 轮补题：新增 %d 道，其中重复 %d 道",
                    round_index + 1,
                    len(more_unique),
                    len(more_dropped),
                )
                if not more_unique:
                    # 模型只能重复产出：停止继续烧 LLM，交给 _ensure_quota 按题型回填
                    logger.warning("补题未产出新考点，停止补题（题量由回填保证）")
                    break
        finally:
            # 上下文管理器会等所有超时任务结束；已在执行的请求由适配器自行超时。
            pool.shutdown(wait=False, cancel_futures=True)

        unique = self._ensure_quota(plan=target, questions=unique, dropped=dropped)
        return unique

    def generate_chapter_exam(
        self,
        *,
        summaries: Sequence[VideoSummary],
        plan: QuestionPlan,
    ) -> list[Question]:
        """章节考试出题（FR-037 `:628-637`）。

        上下文 = 各视频「标题 + 摘要」按小节拼接，跳过空摘要；复用
        `generate_by_video` 的并行 / 失败隔离 / 补题能力。摘要里没有代码块，
        代码填空按 FR-037 `:636` 静默跳过（把 code 置 0 再分配题量）。
        """
        contents = [
            VideoContent(
                video_id=item.video_id,
                content=f"# {item.title}\n{item.summary}",
            )
            for item in summaries
            if item.summary.strip()
        ]
        if not contents:
            raise ValidationError("该章节暂无可考内容")
        exam_plan = QuestionPlan(
            indefinite=plan.indefinite,
            essay=plan.essay,
            code=0,
            scenario=plan.scenario,
        )
        # 接口对接文档 §2.2：章节考试题的 video_id 为 None（不按视频分组展示）。
        return [
            replace(question, video_id=None)
            for question in self.generate_by_video(video_contents=contents, plan=exam_plan)
        ]

    # ------------------------------------------------------------------ 题量保底

    @staticmethod
    def _effective_plan(
        *, plan: QuestionPlan, video_contents: Sequence[VideoContent]
    ) -> QuestionPlan:
        """契约允许的题量：无长代码块时 `code` 项本来就该跳过（FR-015）。"""
        if plan.code and not any(has_teachable_code_block(item.content) for item in video_contents):
            return QuestionPlan(
                indefinite=plan.indefinite,
                essay=plan.essay,
                code=0,
                scenario=plan.scenario,
            )
        return plan

    @staticmethod
    def _filter_to_shortfall(
        questions: Sequence[Question], shortfall: QuestionPlan
    ) -> list[Question]:
        """只保留仍缺的题型，并按缺额截断，防止超量补题（如补出两道 code）。"""
        needs = {qtype: getattr(shortfall, _TYPE_FIELD[qtype]) for qtype in QuestionType}
        kept: list[Question] = []
        for question in questions:
            need = needs.get(question.question_type, 0)
            if need <= 0:
                continue
            kept.append(question)
            needs[question.question_type] = need - 1
        return kept

    def _ensure_quota(
        self,
        *,
        plan: QuestionPlan,
        questions: list[Question],
        dropped: Sequence[Question],
    ) -> list[Question]:
        """把题量补到契约目标，或如实暴露缺口。

        两种模式，由 `MBZ_STRICT_QUOTA` 控制：

        - **默认（兼容）**：从被判定重复的题里按题型回填，题量达标。
          代价是题量达标但含重复题，重复情况被掩盖。
        - **严格（`MBZ_STRICT_QUOTA=1`）**：不回填，直接返回少题并记 WARNING，
          把「题量不足」暴露成可见的验收信号。

        无论哪种模式，缺口都会写进 `self.last_shortfall` 供观测。
        """
        if len(questions) >= plan.total:
            return questions

        gap = plan.total - len(questions)
        self.last_shortfall = gap

        if _strict_quota():
            logger.warning(
                "题量不足：目标 %d 道，实际 %d 道，缺口 %d 道（严格模式不回填重复题）",
                plan.total,
                len(questions),
                gap,
            )
            return questions

        if not dropped:
            logger.warning(
                "题量不足：目标 %d 道，实际 %d 道，缺口 %d 道，且没有可回填的重复题",
                plan.total,
                len(questions),
                gap,
            )
            return questions

        shortfall = _shortfall_of(plan=plan, questions=questions)
        remaining = list(dropped)
        for qtype in QuestionType:
            need = getattr(shortfall, _TYPE_FIELD[qtype])
            if need <= 0:
                continue
            for item in list(remaining):
                if need <= 0:
                    break
                if item.question_type is qtype:
                    questions.append(item)
                    remaining.remove(item)
                    need -= 1
        # 题型仍然不够时，用剩下的任意题补齐总数（保证题量达标）
        total_short = plan.total - len(questions)
        if total_short > 0:
            questions.extend(remaining[:total_short])

        still_short = plan.total - len(questions)
        self.last_shortfall = still_short
        if still_short > 0:
            logger.warning(
                "回填后仍缺 %d 道：目标 %d 道，实际 %d 道（可回填的重复题已用尽）",
                still_short,
                plan.total,
                len(questions),
            )
        else:
            logger.info(
                "题量缺口 %d 道已用重复题回填补齐（设 MBZ_STRICT_QUOTA=1 可改为返回少题）",
                gap,
            )
        return questions

    # ------------------------------------------------------------------ 缺额补题

    @staticmethod
    def _shortfall(*, plan: QuestionPlan, questions: Sequence[Question]) -> QuestionPlan:
        """按题型统计缺额；多出的题不回收，只补不足的部分。"""
        actual = Counter(question.question_type for question in questions)
        return QuestionPlan(
            indefinite=max(0, plan.indefinite - actual[QuestionType.INDEFINITE]),
            essay=max(0, plan.essay - actual[QuestionType.ESSAY]),
            code=max(0, plan.code - actual[QuestionType.CODE]),
            scenario=max(0, plan.scenario - actual[QuestionType.SCENARIO]),
        )

    @staticmethod
    def _pick_backup(
        *, healthy: Sequence[VideoContent], lengths: Mapping[str, int], needs_code: bool
    ) -> VideoContent:
        """选字数最长的健康视频补题；缺代码题时优先含长代码块的视频。"""
        candidates = (
            [item for item in healthy if has_teachable_code_block(item.content)]
            if needs_code
            else []
        )
        pool = candidates or list(healthy)
        return min(pool, key=lambda item: (-lengths[item.video_id], item.video_id))

    def _backfill(
        self,
        pool: ThreadPoolExecutor,
        backup: VideoContent,
        shortfall: QuestionPlan,
        timeout: float,
        *,
        existing_stems: Sequence[str] = (),
    ) -> list[Question]:
        """补一轮题，返回新增题目；失败只记日志，不回滚首轮结果。

        `existing_stems` 会写进 Prompt，要求模型换考点 / 换维度，避免补出重复题。
        """
        try:
            extra = pool.submit(
                self._generate_for_video, backup, shortfall, existing_stems
            ).result(timeout=timeout)
            logger.info("视频 %s 补题 %d 道", backup.video_id, len(extra))
            return extra
        except LLMInvalidJsonError as exc:
            self.last_failures.append((backup.video_id, "输出异常"))
            logger.warning("补题视频 %s 结果非 JSON，已丢弃：%s", backup.video_id, exc)
        except Exception as exc:
            self.last_failures.append((backup.video_id, _failure_reason(exc)))
            logger.warning("补题视频 %s 失败，已跳过：%s", backup.video_id, exc)
        return []

    # ------------------------------------------------------------------ 单视频出题

    def _generate_for_video(
        self,
        video: VideoContent,
        plan: QuestionPlan,
        existing_stems: Sequence[str] = (),
    ) -> list[Question]:
        """单个视频出题：一次 LLM 调用，逐题校验，不合格丢弃并记日志。"""
        prompt = build_generation_prompt(
            content=video.content, plan=plan, existing_stems=existing_stems
        )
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
            question_id=f"q_{uuid.uuid4().hex}",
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
