"""LangGraph 状态机：出题 → 中断等作答 → 判分（N-01）。

9 节点：prepare / plan / generate / persist_questions / await_answer /
collect_answers / grade / persist_answers / summarize。

两条流程共用一张图：
- `mode="generate"`：START → prepare → plan → generate → persist_questions →
  await_answer（`interrupt()` 中断，返回 `__interrupt__` 给调用方）；
- `mode="grade"`：START → await_answer（调用方用 `Command(resume=...)` 恢复，
  从 await_answer 之后继续，答案由 interrupt 返回值带入）；
- `mode="grade_existing"`：START → collect_answers（复用旧卷的新会话没有
  checkpoint，直接从答案开始判分）。

state 瘦身：`persist_questions` 之后清空 contents / questions / warnings，
判分时从 `practice_question` 读回（checkpoint 体积百字节级）。

依赖方向：application → domain + shared.common；所有外部能力（仓储、出题、
批改）由构造参数注入，application 不 import infrastructure。
"""

from __future__ import annotations

import threading
from collections import Counter
from collections.abc import Sequence
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from contexts.self_practice.application.limits import (
    DEFAULT_EXAM_DAILY_LIMIT,
    DEFAULT_PRACTICE_DAILY_LIMIT,
    daily_limit as _daily_limit,
)
from contexts.self_practice.application.state import PracticeState
from contexts.self_practice.domain.ports import (
    GradeResult,
    Question,
    QuestionGenerationPort,
    QuestionPlan,
    VideoContent,
    VideoSummary,
)
from contexts.self_practice.domain.repositories import PracticeRepository
from shared.common.enums import GenerationStatus, PracticeStatus, QuestionType, SessionType
from shared.common.exception import (
    ConflictError,
    DailyLimitExceededError,
    ErrorCode,
    NotFoundError,
    PracticeGenerationEmptyError,
    ValidationError,
)
from shared.common.util.string_util import count_chars, has_long_code_block
from shared.infrastructure.observability import get_logger

logger = get_logger(__name__)

#: 判分提交锁：同一 practice_id 同时只允许一个判分请求，防前端超时重试造成重复批改。
#: 进程内有效；多 worker 部署时需换成数据库行锁（MySQL SELECT ... FOR UPDATE）。
_GRADE_LOCKS: dict[str, threading.Lock] = {}
_GRADE_LOCKS_GUARD = threading.Lock()

#: 学员级判分锁：同一学员同时只允许一个复用旧卷会话进入判分，防止并发提交
#: 多个复用会话绕过当日限额（进程内有效，多 worker 需数据库串行化）。
_STUDENT_GRADE_LOCKS: dict[str, threading.Lock] = {}
_STUDENT_GRADE_LOCKS_GUARD = threading.Lock()


def _lock_for(practice_id: str) -> threading.Lock:
    with _GRADE_LOCKS_GUARD:
        return _GRADE_LOCKS.setdefault(practice_id, threading.Lock())


def _student_lock_for(student_id: str) -> threading.Lock:
    with _STUDENT_GRADE_LOCKS_GUARD:
        return _STUDENT_GRADE_LOCKS.setdefault(student_id, threading.Lock())


def _is_blank_answer(value: Any) -> bool:
    """判断单个作答值是否为空：None、纯空白文本、全空数组/对象均视为未作答。"""
    if value is None:
        return True
    if isinstance(value, bool):
        return False
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple, set)):
        return not any(not _is_blank_answer(item) for item in value)
    if isinstance(value, dict):
        return not any(not _is_blank_answer(item) for item in value.values())
    return False


def _has_any_answer(answers: Sequence[Any]) -> bool:
    """答案数组中是否至少有一道题给出了有效非空作答。"""
    return any(
        isinstance(item, dict) and not _is_blank_answer(item.get("answer"))
        for item in answers
    )


class PracticeGraph:
    """编译后的状态机；`invoke_generate` / `invoke_grade` 是唯一入口。"""

    def __init__(
        self,
        *,
        repository: PracticeRepository,
        generator: QuestionGenerationPort,
        grader: Any,
        checkpointer: BaseCheckpointSaver,
        sanitizer: Any | None = None,
    ) -> None:
        self._repo = repository
        self._generator = generator
        self._grader = grader
        # 可选前置步骤：出题前先纠正课件 OCR / 转写问题；None 表示关闭
        self._sanitizer = sanitizer
        self._graph = self._build(checkpointer)

    # ------------------------------------------------------------------ 图构建

    def _build(self, checkpointer: BaseCheckpointSaver) -> Any:
        graph: StateGraph[PracticeState] = StateGraph(PracticeState)
        graph.add_node("prepare", self._prepare)
        graph.add_node("plan", self._plan)
        graph.add_node("generate", self._generate)
        graph.add_node("persist_questions", self._persist_questions)
        graph.add_node("await_answer", self._await_answer)
        graph.add_node("collect_answers", self._collect_answers)
        graph.add_node("grade", self._grade)
        graph.add_node("persist_answers", self._persist_answers)
        graph.add_node("summarize", self._summarize)

        def _start_route(state: PracticeState) -> str:
            mode = state.get("mode")
            if mode == "grade":
                return "resume"
            if mode == "grade_existing":
                return "collect"
            return "prepare"

        graph.add_conditional_edges(
            START,
            _start_route,
            {
                "resume": "await_answer",
                "collect": "collect_answers",
                "prepare": "prepare",
            },
        )
        graph.add_edge("prepare", "plan")
        graph.add_edge("plan", "generate")
        graph.add_edge("generate", "persist_questions")
        graph.add_edge("persist_questions", "await_answer")
        graph.add_edge("await_answer", "collect_answers")
        graph.add_edge("collect_answers", "grade")
        graph.add_edge("grade", "persist_answers")
        graph.add_edge("persist_answers", "summarize")
        graph.add_edge("summarize", END)
        return graph.compile(checkpointer=checkpointer)

    # ------------------------------------------------------------------ 对外入口

    def invoke_generate(self, state: PracticeState, *, thread_id: str) -> dict[str, Any]:
        """发起练习 / 章节考试，跑到 `await_answer` 中断。

        `session_prepared=True`（决策 D-26 后台任务）表示接口层已校验限额并
        预占会话，这里不再重复检查（`generating` 会话本身已计入当天次数）。
        """
        session_type = SessionType(state.get("session_type") or SessionType.PRACTICE)
        if not state.get("session_prepared") and self._repo.count_today(
            student_id=state["student_id"], session_type=session_type
        ) >= _daily_limit(session_type):
            raise DailyLimitExceededError()
        result: dict[str, Any] = self._graph.invoke(
            {"practice_id": thread_id, **state, "mode": "generate"},
            self._config(thread_id),
        )
        return result

    def invoke_grade(self, *, thread_id: str, answers: Sequence[dict[str, Any]]) -> dict[str, Any]:
        """提交作答，从断点续跑到判分汇总。"""
        # 同一会话同时只允许一个判分请求：前端超时重试时直接拒绝，避免重复烧 LLM。
        lock = _lock_for(thread_id)
        if not lock.acquire(blocking=False):
            raise ConflictError(
                "该练习正在判分中，请勿重复提交",
                code=ErrorCode.PRACTICE_ALREADY_SUBMITTED,
            )
        try:
            # 入口幂等校验：已完成的 thread 不能再 resume（LangGraph 会直接返回旧状态）。
            session = self._repo.get_session(practice_id=thread_id)
            if session is None:
                raise NotFoundError("练习不存在", code=ErrorCode.PRACTICE_NOT_FOUND)
            if session.status == PracticeStatus.SUBMITTED:
                raise ConflictError("该练习已提交", code=ErrorCode.PRACTICE_ALREADY_SUBMITTED)
            if session.generation_state == GenerationStatus.GENERATING.value:
                raise ConflictError("试卷尚未生成完成，请稍后再试")
            if session.generation_state == GenerationStatus.FAILED.value:
                raise ConflictError("试卷生成失败，请重新出题")
            if session.reused_from:
                # 复用旧卷会话没有 LangGraph checkpoint：直接从 collect_answers 判分，
                # 并在学员级锁内再次校验当日额度（提交判分时才真正扣次）。
                student_lock = _student_lock_for(session.student_id)
                if not student_lock.acquire(blocking=False):
                    raise ConflictError(
                        "该学员正在提交判分，请稍后重试",
                        code=ErrorCode.PRACTICE_ALREADY_SUBMITTED,
                    )
                try:
                    if self._repo.count_today(
                        student_id=session.student_id,
                        session_type=session.session_type,
                    ) >= _daily_limit(session.session_type):
                        raise DailyLimitExceededError()
                    return self._graph.invoke(
                        {
                            "mode": "grade_existing",
                            "practice_id": thread_id,
                            "answers": list(answers),
                        },
                        self._config(thread_id),
                    )
                finally:
                    student_lock.release()
            result: dict[str, Any] = self._graph.invoke(
                Command(
                    resume={"answers": list(answers)},
                    update={"mode": "grade", "practice_id": thread_id},
                ),
                self._config(thread_id),
            )
            return result
        finally:
            lock.release()

    @staticmethod
    def _config(thread_id: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": thread_id}}

    # ------------------------------------------------------------------ 节点

    def _prepare(self, state: PracticeState) -> dict[str, Any]:
        """准入校验 + 按 D-18 组装出题上下文。"""
        session_type = state.get("session_type", SessionType.PRACTICE)
        if session_type == SessionType.CHAPTER_EXAM:
            # 路由已把 videoId 转成 video_id。每个视频只保留第一份有效摘要，
            # 避免按 ID 分配的份额被多个并行任务重复领取。
            usable: dict[str, dict[str, str]] = {}
            for item in state.get("summaries") or []:
                if not isinstance(item, dict):
                    continue
                video_id = str(item.get("video_id") or item.get("videoId") or "").strip()
                summary = str(item.get("summary") or "").strip()
                if not video_id or not summary or video_id in usable:
                    continue
                usable[video_id] = {
                    "video_id": video_id,
                    "title": str(item.get("title") or ""),
                    "summary": summary,
                }
            if not usable:
                raise ValidationError(
                    "该章节暂无可考内容", code=ErrorCode.PRACTICE_NO_EXAMABLE_CONTENT
                )
            return {
                "video_ids": list(usable),
                "summaries": list(usable.values()),
                "stage": "prepared",
            }

        video_ids = list(dict.fromkeys(state.get("video_ids") or []))
        if not video_ids:
            raise ValidationError("请选择至少一个视频")
        contents_map = self._repo.get_video_contents(video_ids=video_ids)
        warnings = [
            {
                "videoId": video_id,
                "code": "VIDEO_CONTENT_MISSING",
                "message": "该视频暂无讲解内容，已跳过",
            }
            for video_id in video_ids
            if video_id not in contents_map
        ]
        contents = [
            {"video_id": video_id, "content": contents_map[video_id]}
            for video_id in video_ids
            if video_id in contents_map
        ]
        if not contents:
            raise ValidationError(
                "所选视频暂无讲解内容，无法出题",
                code=ErrorCode.PRACTICE_VIDEO_CONTENT_MISSING,
            )
        # 出题前先纠错规整课件（可选）：失败会回退原文，不阻断出题
        if self._sanitizer is not None:
            contents = [
                {
                    "video_id": item["video_id"],
                    "content": self._sanitizer.sanitize(text=item["content"]),
                }
                for item in contents
            ]
        return {
            "video_ids": video_ids,
            "contents": contents,
            "warnings": warnings,
            "stage": "prepared",
        }

    def _plan(self, state: PracticeState) -> dict[str, Any]:
        """按合并后总字数算题量（FR-014 / FR-016）。"""
        if state["session_type"] == SessionType.CHAPTER_EXAM:
            from contexts.self_practice.domain.ports import CHAPTER_EXAM_PLAN

            return {"plan": CHAPTER_EXAM_PLAN, "stage": "planned"}
        contents: list[dict[str, str]] = state.get("contents") or []
        total = sum(count_chars(item["content"]) for item in contents)
        plan = self._generator.plan_counts(
            content_length=total,
            has_code_block=any(has_long_code_block(item["content"]) for item in contents),
        )
        return {"plan": plan, "stage": "planned"}

    def _generate(self, state: PracticeState) -> dict[str, Any]:
        """出题（出题端口内部按视频并行 + 失败隔离 + 补题）。"""
        plan: QuestionPlan = state["plan"]
        if state["session_type"] == SessionType.CHAPTER_EXAM:
            summaries = [
                VideoSummary(
                    video_id=str(item.get("video_id") or ""),
                    title=str(item.get("title") or ""),
                    summary=str(item.get("summary") or ""),
                )
                for item in state.get("summaries") or []
            ]
            questions = self._generator.generate_chapter_exam(summaries=summaries, plan=plan)
        else:
            contents = [
                VideoContent(video_id=item["video_id"], content=item["content"])
                for item in state.get("contents") or []
            ]
            questions = self._generator.generate_by_video(video_contents=contents, plan=plan)
        if not questions:
            raise PracticeGenerationEmptyError(
                f"本次未生成有效题目，未扣除出题次数，请稍后重试{self._failure_detail()}"
            )
        return {"questions": list(questions), "stage": "generated"}

    def _failure_detail(self) -> str:
        """把生成器的失败原因汇总成一句可读说明（端口未约定该属性时返回空串）。"""
        failures = getattr(self._generator, "last_failures", None) or []
        if not failures:
            return ""
        counts = Counter(reason for _, reason in failures)
        parts = [f"{count} 个视频{reason}" for reason, count in counts.items()]
        return f"（{'，'.join(parts)}）"

    def _persist_questions(self, state: PracticeState) -> dict[str, Any]:
        """落库题目并瘦身 state（大对象不再进 checkpoint）。"""
        from shared.common.util.date_util import utc_now_naive

        # practice_id 由入口层生成并作为 thread_id，保证 grade 能按同一 id 恢复
        practice_id = state.get("practice_id") or f"pr_{__import__('uuid').uuid4().hex[:12]}"
        questions: list[Question] = state.get("questions") or []
        if state.get("session_prepared"):
            # 决策 D-26：会话已由接口层预占创建，这里只补题目并置为 ready。
            self._repo.save_questions(practice_id=practice_id, questions=questions)
            self._repo.update_generation_state(
                practice_id=practice_id, state=GenerationStatus.READY.value
            )
        else:
            self._repo.create_session(
                practice_id=practice_id,
                student_id=state["student_id"],
                session_type=state["session_type"],
                course_id=state.get("course_id"),
                course_title=state.get("course_title"),
                chapter_id=state.get("chapter_id"),
                video_ids=state.get("video_ids") or [],
                started_at=utc_now_naive(),
                generation_state=GenerationStatus.READY.value,
                generation_warnings=state.get("warnings") or [],
            )
            self._repo.save_questions(practice_id=practice_id, questions=questions)
        # 请求级 session 关闭会回滚，必须在此提交，grade 才能跨请求读到
        self._repo.commit()
        return {
            "practice_id": practice_id,
            "contents": [],
            "summaries": [],
            "questions": [],
            "plan": None,
            "warnings": state.get("warnings") or [],
            "stage": "persisted",
        }

    def _await_answer(self, state: PracticeState) -> dict[str, Any]:
        """中断点：把题目（脱敏）交回调用方，等 `Command(resume=...)`。"""
        # state 已瘦身，题目从 DB 读回；仅返回公开字段，不含参考答案与解析。
        public_questions = [
            {
                "questionId": question.question_id,
                "videoId": question.video_id,
                "type": question.question_type,
                **question.content,
            }
            for question in self._repo.get_questions(practice_id=state.get("practice_id") or "")
        ]
        payload = interrupt(
            {
                "practiceId": state.get("practice_id"),
                "questions": public_questions,
                "warnings": state.get("warnings") or [],
            }
        )
        resume = payload if isinstance(payload, dict) else {}
        answers = resume.get("answers") or []
        return {"stage": "awaiting_answer", "answers": list(answers)}

    def _collect_answers(self, state: PracticeState) -> dict[str, Any]:
        """校验会话状态、答案与题目归属。"""
        practice_id = state.get("practice_id") or ""
        session = self._repo.get_session(practice_id=practice_id)
        if session is None:
            raise NotFoundError("练习不存在", code=ErrorCode.PRACTICE_NOT_FOUND)
        if session.status == PracticeStatus.SUBMITTED:
            raise ConflictError("该练习已提交", code=ErrorCode.PRACTICE_ALREADY_SUBMITTED)
        if session.generation_state in (
            GenerationStatus.GENERATING.value,
            GenerationStatus.FAILED.value,
        ):
            raise ConflictError("试卷尚未生成完成，请稍后再试")
        answers = state.get("answers") or []
        if not isinstance(answers, list):
            raise ValidationError("answers 必须是数组")
        questions = self._repo.get_questions(practice_id=practice_id)
        question_ids = {question.question_id for question in questions}
        for item in answers:
            if not isinstance(item, dict) or str(item.get("questionId") or "") not in question_ids:
                raise NotFoundError(
                    "答案包含不属于该练习的题目",
                    code=ErrorCode.PRACTICE_QUESTION_NOT_FOUND,
                )
        if session.session_type == SessionType.CHAPTER_EXAM and not _has_any_answer(answers):
            raise ValidationError("章节考试不允许交白卷，请至少作答一道题后再提交")
        return {
            "student_id": session.student_id,
            "session_type": session.session_type,
            "answers": list(answers),
            "stage": "collected",
        }

    def _grade(self, state: PracticeState) -> dict[str, Any]:
        """逐题判分；适配器已做 rubric 兜底，这里只保留最后防线，不产生转人工。"""
        questions = {q.question_id: q for q in self._repo.get_questions(
            practice_id=state.get("practice_id") or ""
        )}
        answer_map = {
            str(item.get("questionId")): item.get("answer")
            for item in state.get("answers") or []
            if isinstance(item, dict)
        }
        results: list[GradeResult] = []
        for question_id, question_record in questions.items():
            from contexts.self_practice.domain.ports import Question

            question = Question(
                question_id=question_record.question_id,
                video_id=question_record.video_id,
                question_type=QuestionType(question_record.question_type),
                content=dict(question_record.content),
                reference_answer=dict(question_record.reference_answer),
                explanation=question_record.explanation or "",
            )
            try:
                grade_result = self._grader.grade(
                    question=question, answer=answer_map.get(question_id)
                )
                results.append(grade_result)
            except Exception as exc:  # 最后防线：正常路径不该到这里
                logger.exception("题目 %s 判分异常，按 0 分处理：%s", question_id, exc)
                results.append(
                    GradeResult(
                        question_id=question_id,
                        is_correct=False,
                        score=0.0,
                        feedback="自动判分异常，按 0 分处理",
                    )
                )
        return {
            "results": [
                {
                    "question_id": result.question_id,
                    "is_correct": result.is_correct,
                    "score": result.score,
                    "feedback": result.feedback,
                }
                for result in results
            ],
            "manual_ids": [],
            "stage": "graded",
        }

    def _persist_answers(self, state: PracticeState) -> dict[str, Any]:
        """批量写作答 + 更新会话。"""
        from shared.common.util.date_util import utc_now_naive

        answers = state.get("answers") or []
        contents = {
            str(item.get("questionId")): item.get("answer")
            for item in answers
            if isinstance(item, dict)
        }
        results: list[dict[str, Any]] = state.get("results") or []
        manual_ids = list(state.get("manual_ids") or [])
        self._repo.save_answers(
            practice_id=state["practice_id"],
            student_id=state["student_id"],
            answers=[self._to_grade_result(item) for item in results],
            answer_contents=contents,
            manual_ids=manual_ids,
        )
        scored = [item for item in results if item["question_id"] not in manual_ids]
        self._repo.submit_session(
            practice_id=state["practice_id"],
            total_score=sum(float(item["score"]) for item in scored),
            full_score=float(len(scored)),
            submitted_at=utc_now_naive(),
        )
        self._repo.commit()
        return {"stage": "submitted"}

    @staticmethod
    def _to_grade_result(item: dict[str, Any]) -> GradeResult:
        return GradeResult(
            question_id=str(item["question_id"]),
            is_correct=bool(item["is_correct"]),
            score=float(item["score"]),
            feedback=str(item.get("feedback") or ""),
        )

    def _summarize(self, state: PracticeState) -> dict[str, Any]:
        """汇总计分（口径 A：每题 1 分，转人工不计入）。"""
        results: list[dict[str, Any]] = state.get("results") or []
        manual_ids = set(state.get("manual_ids") or [])
        scored = [item for item in results if item["question_id"] not in manual_ids]
        return {
            "total_score": sum(float(item["score"]) for item in scored),
            "full_score": float(len(scored)),
            "correct_count": sum(1 for item in scored if item["is_correct"]),
            "question_count": len(results),
            "stage": "done",
        }


__all__ = ["PracticeGraph"]
