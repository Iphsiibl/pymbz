"""后台出题服务（决策 D-26）：预占会话、提交后台任务、记录失败状态。

流程：
1. 接口层先做权限与参数校验，再调用本服务；
2. 本服务同步校验出题上下文（课件缺失 / 摘要为空）与每日限额，创建一条
   `generation_state='generating'` 的会话并提交事务；
3. 通过注入的 `GenerationTaskRunner` 提交后台任务，接口立即返回
   `practiceId + generationStatus`；前端轮询 `GET /practice/{practiceId}`；
4. 后台任务调用 `execute_generation_job` 运行状态机：
   - 成功：`_persist_questions` 落题并把 `generation_state` 置为 `ready`；
   - 失败：回滚事务后写入 `failed` 与可读原因，释放每日次数额度。
"""

from __future__ import annotations

import threading
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import uuid4

from contexts.self_practice.application.graph import PracticeGraph
from contexts.self_practice.application.limits import daily_limit
from contexts.self_practice.domain.repositories import PracticeRepository
from shared.common.enums import GenerationStatus, SessionType
from shared.common.exception import (
    AppError,
    DailyLimitExceededError,
    ErrorCode,
    ValidationError,
)
from shared.common.util.date_util import now_cn_naive
from shared.infrastructure.observability import get_logger

logger = get_logger(__name__)

#: 出题预占锁：同一学员同类型同时只允许一个请求做「查生成中会话 + 查限额 + 建会话」。
#: 进程内有效；多 worker 部署需数据库唯一约束 / 行锁串行化。
_GENERATION_LOCKS: dict[tuple[str, str], threading.Lock] = {}
_GENERATION_LOCKS_GUARD = threading.Lock()


def _generation_lock_for(student_id: str, session_type: SessionType) -> threading.Lock:
    key = (student_id, session_type.value)
    with _GENERATION_LOCKS_GUARD:
        return _GENERATION_LOCKS.setdefault(key, threading.Lock())


class GenerationTaskRunner(Protocol):
    """后台出题任务执行器（interface 层注入线程池 / 测试注入同步执行器）。"""

    def submit(self, *, practice_id: str, state: dict[str, Any]) -> None:
        """提交后台生成任务；实现方负责异步执行或同步内联执行。"""
        ...


@dataclass(frozen=True, slots=True)
class StartGenerationResult:
    """发起出题的结果；`resumed=True` 表示复用了已有 generating 会话。"""

    practice_id: str
    session_type: SessionType
    course_title: str | None
    resumed: bool = False


def _video_warnings(video_ids: Sequence[str], contents: dict[str, str]) -> list[dict[str, str]]:
    return [
        {
            "videoId": video_id,
            "code": "VIDEO_CONTENT_MISSING",
            "message": "该视频暂无讲解内容，已跳过",
        }
        for video_id in video_ids
        if video_id not in contents
    ]


class PracticeGenerationService:
    """发起练习 / 章节考试的用例；仓储与后台执行器由 interface 层注入。"""

    def __init__(
        self,
        repository: PracticeRepository,
        runner: GenerationTaskRunner,
    ) -> None:
        self._repo = repository
        self._runner = runner

    def start_practice(
        self,
        *,
        student_id: str,
        course_id: str | None,
        course_title: str | None,
        video_ids: Sequence[str],
        auth_token: str | None = None,
    ) -> StartGenerationResult:
        """校验并预占一次自主练习出题，立即提交后台任务。"""
        ids = list(dict.fromkeys(item for item in video_ids if item))
        if not ids:
            raise ValidationError("请选择至少一个视频")
        contents = self._repo.get_video_contents(video_ids=ids)
        if not contents:
            raise ValidationError(
                "所选视频暂无讲解内容，无法出题",
                code=ErrorCode.PRACTICE_VIDEO_CONTENT_MISSING,
            )
        warnings = _video_warnings(ids, contents)
        state: dict[str, Any] = {
            "student_id": student_id,
            "course_id": course_id,
            "course_title": course_title,
            "session_type": SessionType.PRACTICE.value,
            "video_ids": ids,
            "auth_token": auth_token,
        }
        return self._start(
            student_id=student_id,
            session_type=SessionType.PRACTICE,
            course_id=course_id,
            course_title=course_title,
            chapter_id=None,
            video_ids=ids,
            warnings=warnings,
            state=state,
        )

    def start_chapter_exam(
        self,
        *,
        student_id: str,
        chapter_id: str | None,
        course_id: str | None,
        course_title: str | None,
        videos: Sequence[dict[str, str]],
        auth_token: str | None = None,
    ) -> StartGenerationResult:
        """校验并预占一次章节考试出题，立即提交后台任务。"""
        usable: dict[str, dict[str, str]] = {}
        for item in videos:
            video_id = str(item.get("videoId") or item.get("video_id") or "").strip()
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
                "该章节暂无可考内容",
                code=ErrorCode.PRACTICE_NO_EXAMABLE_CONTENT,
            )
        ids = list(usable)
        state: dict[str, Any] = {
            "student_id": student_id,
            "course_id": course_id,
            "course_title": course_title,
            "chapter_id": chapter_id,
            "session_type": SessionType.CHAPTER_EXAM.value,
            "video_ids": ids,
            "summaries": list(usable.values()),
            "auth_token": auth_token,
        }
        return self._start(
            student_id=student_id,
            session_type=SessionType.CHAPTER_EXAM,
            course_id=course_id,
            course_title=course_title,
            chapter_id=chapter_id,
            video_ids=ids,
            warnings=[],
            state=state,
        )

    def _start(
        self,
        *,
        student_id: str,
        session_type: SessionType,
        course_id: str | None,
        course_title: str | None,
        chapter_id: str | None,
        video_ids: Sequence[str],
        warnings: list[dict[str, Any]],
        state: dict[str, Any],
    ) -> StartGenerationResult:
        lock = _generation_lock_for(student_id, session_type)
        with lock:
            existing = self._repo.find_generating_session(
                student_id=student_id, session_type=session_type
            )
            if existing is not None:
                # 同一学员同类型已有生成中任务：幂等返回原会话，不重复扣次 / 调 LLM。
                return StartGenerationResult(
                    practice_id=existing.practice_id,
                    session_type=session_type,
                    course_title=existing.course_title,
                    resumed=True,
                )
            if (
                self._repo.count_today(student_id=student_id, session_type=session_type)
                >= daily_limit(session_type)
            ):
                raise DailyLimitExceededError()

            practice_id = f"pr_{uuid4().hex[:12]}"
            self._repo.create_session(
                practice_id=practice_id,
                student_id=student_id,
                session_type=session_type,
                course_id=course_id,
                course_title=course_title,
                chapter_id=chapter_id,
                video_ids=video_ids,
                started_at=now_cn_naive(),
                generation_state=GenerationStatus.GENERATING.value,
                generation_warnings=warnings,
            )
            # 必须先提交，后台任务使用独立 Session 才能读到会话行。
            self._repo.commit()
            self._runner.submit(
                practice_id=practice_id,
                state={**state, "practice_id": practice_id},
            )
            return StartGenerationResult(
                practice_id=practice_id,
                session_type=session_type,
                course_title=course_title,
                resumed=False,
            )


def execute_generation_job(
    *,
    graph: PracticeGraph,
    repository: PracticeRepository,
    practice_id: str,
    state: dict[str, Any],
) -> None:
    """执行一次后台出题任务；失败时标记 failed 并把异常继续抛出给执行器处理。"""
    try:
        graph.invoke_generate(
            {**state, "practice_id": practice_id, "session_prepared": True},
            thread_id=practice_id,
        )
    except Exception as exc:
        message = exc.message if isinstance(exc, AppError) else "出题失败，请稍后重试"
        try:
            repository.rollback()
            repository.update_generation_state(
                practice_id=practice_id,
                state=GenerationStatus.FAILED.value,
                error=message,
            )
            repository.commit()
        except Exception:
            repository.rollback()
            logger.exception("标记出题失败状态时出错：%s", practice_id)
        logger.warning("出题任务失败：%s：%s", practice_id, message)
        raise


__all__ = [
    "GenerationTaskRunner",
    "PracticeGenerationService",
    "StartGenerationResult",
    "execute_generation_job",
]
