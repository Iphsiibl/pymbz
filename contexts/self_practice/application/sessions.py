"""练习会话服务：暂存草稿与复用旧卷再次练习 / 考试（决策 D-25）。

- 暂存：仅自主练习且 `in_progress` 的会话可保存草稿，不判分、不扣次数；
- 再次练习 / 考试：归档旧会话 + 新建复用会话 + 复制旧卷题目，不调用 LLM；
  开始时只预检查当日次数，提交判分时才扣当天 1 次（在 graph 的判分入口再校验）。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import uuid4

from contexts.self_practice.application.limits import daily_limit
from contexts.self_practice.domain.repositories import PracticeRepository
from shared.common.enums import GenerationStatus, PracticeStatus, SessionType
from shared.common.exception import (
    ConflictError,
    DailyLimitExceededError,
    ErrorCode,
    NotFoundError,
    ValidationError,
)
from shared.common.util.date_util import now_cn_naive


@dataclass(frozen=True, slots=True)
class RetryResult:
    """复用旧卷创建新会话的结果（题目已脱敏）。"""

    practice_id: str
    session_type: SessionType
    course_title: str | None
    questions: list[dict[str, Any]]
    warnings: list[dict[str, Any]]


class PracticeSessionService:
    """练习会话级用例；仓储由 interface 层注入。"""

    def __init__(self, repository: PracticeRepository) -> None:
        self._repo = repository

    def save_draft(self, practice_id: str, answers: list[dict[str, Any]]) -> datetime:
        """保存练习草稿，返回暂存时间（naive 北京时间）。"""
        session = self._repo.get_session(practice_id=practice_id)
        if session is None:
            raise NotFoundError("练习不存在", code=ErrorCode.PRACTICE_NOT_FOUND)
        if session.archived_at is not None or session.status == PracticeStatus.SUBMITTED.value:
            raise ConflictError("该练习已提交", code=ErrorCode.PRACTICE_ALREADY_SUBMITTED)
        if session.generation_state in (
            GenerationStatus.GENERATING.value,
            GenerationStatus.FAILED.value,
        ):
            raise ConflictError("试卷尚未生成完成，请稍后再试")
        if session.session_type != SessionType.PRACTICE:
            raise ValidationError("章节考试不支持暂存")
        question_ids = {
            question.question_id
            for question in self._repo.get_questions(practice_id=practice_id)
        }
        normalized: list[dict[str, Any]] = []
        for item in answers:
            if not isinstance(item, dict):
                raise ValidationError("answers 格式不正确")
            question_id = str(item.get("questionId") or "")
            if question_id not in question_ids:
                raise NotFoundError(
                    "答案包含不属于该练习的题目",
                    code=ErrorCode.PRACTICE_QUESTION_NOT_FOUND,
                )
            normalized.append({"questionId": question_id, "answer": item.get("answer")})
        saved_at = now_cn_naive()
        self._repo.save_draft(
            practice_id=practice_id,
            student_id=session.student_id,
            answers=normalized,
            saved_at=saved_at,
        )
        self._repo.commit()
        return saved_at

    def retry(self, practice_id: str) -> RetryResult:
        """基于已提交旧卷新建一次作答会话（复制题目，不调用 LLM）。"""
        source = self._repo.get_session(practice_id=practice_id)
        if source is None:
            raise NotFoundError("练习不存在", code=ErrorCode.PRACTICE_NOT_FOUND)
        if source.status != PracticeStatus.SUBMITTED.value or source.archived_at is not None:
            raise ConflictError("该记录当前不能再次练习或考试")
        if (
            self._repo.count_today(student_id=source.student_id, session_type=source.session_type)
            >= daily_limit(source.session_type)
        ):
            raise DailyLimitExceededError()
        source_questions = self._repo.get_questions(practice_id=source.practice_id)
        if not source_questions:
            raise ConflictError("原试卷没有可复用的题目")

        now = now_cn_naive()
        new_practice_id = f"pr_{uuid4().hex[:12]}"
        new_question_ids = [f"q_{uuid4().hex[:12]}" for _ in source_questions]
        try:
            archived = self._repo.archive_session(
                practice_id=source.practice_id, archived_at=now
            )
            if not archived:
                raise ConflictError("该记录当前不能再次练习或考试")
            self._repo.create_session(
                practice_id=new_practice_id,
                student_id=source.student_id,
                session_type=source.session_type,
                course_id=source.course_id,
                course_title=source.course_title,
                chapter_id=source.chapter_id,
                video_ids=list(source.video_ids),
                started_at=now,
                reused_from=source.practice_id,
            )
            self._repo.clone_questions(
                source_practice_id=source.practice_id,
                target_practice_id=new_practice_id,
                new_question_ids=new_question_ids,
            )
            self._repo.commit()
        except Exception:
            self._repo.rollback()
            raise

        questions = [
            {
                "questionId": question.question_id,
                "videoId": question.video_id,
                "type": question.question_type,
                **question.content,
            }
            for question in self._repo.get_questions(practice_id=new_practice_id)
        ]
        return RetryResult(
            practice_id=new_practice_id,
            session_type=SessionType(source.session_type),
            course_title=source.course_title,
            questions=questions,
            warnings=[],
        )


__all__ = ["PracticeSessionService", "RetryResult"]
