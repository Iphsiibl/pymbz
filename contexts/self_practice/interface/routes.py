"""自主练习 / 章节考试 REST 路由（决策 D-03 / D-25）。

路径以 `docs/契约/API契约.md` 为准：generate / chapter-exam / grade / history /
{practiceId}，以及 D-25 新增的 draft / retry。
路由函数一律 `return ok(...)`，不写 try/except（决策 D-04）；业务异常由
`api/handlers.py` 统一转信封。

出题上下文由后端按 D-18 从 `video.content_md` 读取，前端一般不传 courseDocument。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from contexts.self_practice.application.generation import (
    PracticeGenerationService,
    StartGenerationResult,
)
from contexts.self_practice.application.graph import PracticeGraph
from contexts.self_practice.application.sessions import PracticeSessionService
from contexts.self_practice.domain.repositories import PracticeRepository
from contexts.self_practice.interface.auth import get_token
from contexts.self_practice.interface.dependencies import (
    get_generation_service,
    get_graph,
    get_repository,
    get_session_service,
)
from contexts.self_practice.interface.schemas import (
    ChapterExamRequest,
    GenerateRequest,
    GradeRequest,
    SaveDraftRequest,
)
from shared.common.enums import GenerationStatus, PracticeStatus, SessionType
from shared.common.exception import ErrorCode, NotFoundError, ValidationError
from shared.common.util.date_util import to_cn
from shared.infrastructure.web.response import ok

router = APIRouter()


def _generation_payload(
    repository: PracticeRepository, result: StartGenerationResult
) -> dict[str, Any]:
    """出题接口即时快照（决策 D-26）：生成中/失败返回空题目，已完成返回脱敏题目。"""
    session = repository.get_session(practice_id=result.practice_id)
    if session is None:
        raise NotFoundError("练习不存在", code=ErrorCode.PRACTICE_NOT_FOUND)
    generation_status = session.generation_state or GenerationStatus.READY.value
    questions: list[dict[str, Any]] = []
    if generation_status == GenerationStatus.READY.value:
        questions = [
            {
                "questionId": question.question_id,
                "videoId": question.video_id,
                "type": question.question_type,
                **question.content,
            }
            for question in repository.get_questions(practice_id=result.practice_id)
        ]
    return {
        "practiceId": session.practice_id,
        "sessionType": SessionType(session.session_type).value,
        "courseTitle": session.course_title,
        "generationStatus": generation_status,
        "generationError": session.generation_error,
        "questions": questions,
        "warnings": session.generation_warnings or [],
    }


@router.post("/generate")
def generate(
    request: GenerateRequest,
    service: PracticeGenerationService = Depends(get_generation_service),
    repository: PracticeRepository = Depends(get_repository),
    token: str | None = Depends(get_token),
) -> dict[str, Any]:
    """发起自主练习（D-18：后端按 videoId 读 content_md；D-26：后台出题）。"""
    result = service.start_practice(
        student_id=request.studentId,
        course_id=request.courseId,
        course_title=request.courseTitle,
        video_ids=[item.videoId for item in request.videos],
        auth_token=token,
    )
    return ok(_generation_payload(repository, result))


@router.post("/chapter-exam")
def chapter_exam(
    request: ChapterExamRequest,
    service: PracticeGenerationService = Depends(get_generation_service),
    repository: PracticeRepository = Depends(get_repository),
    token: str | None = Depends(get_token),
) -> dict[str, Any]:
    """发起章节考试（固定 20+5+1+1；D-26：后台出题）。"""
    result = service.start_chapter_exam(
        student_id=request.studentId,
        chapter_id=request.chapterId,
        course_id=request.courseId,
        course_title=request.courseTitle,
        videos=[
            {
                "videoId": item.videoId,
                "title": item.title or "",
                "summary": item.summary or "",
            }
            for item in request.videos
        ],
        auth_token=token,
    )
    return ok(_generation_payload(repository, result))


@router.post("/grade")
def grade(
    request: GradeRequest,
    graph: PracticeGraph = Depends(get_graph),
    repository: PracticeRepository = Depends(get_repository),
    token: str | None = Depends(get_token),
) -> dict[str, Any]:
    """提交作答并判分；判分响应才返回参考答案与解析（防作弊）。"""
    result = graph.invoke_grade(
        thread_id=request.practiceId,
        answers=[item.model_dump() for item in request.answers],
    )
    records = {
        record.question_id: record
        for record in repository.get_questions(practice_id=request.practiceId)
    }
    manual_ids = set(result.get("manual_ids") or [])
    return ok(
        {
            "practiceId": request.practiceId,
            "totalScore": result["total_score"],
            "fullScore": result["full_score"],
            "correctCount": result["correct_count"],
            "questionCount": result["question_count"],
            "results": [
                _graded_result(item, records[item["question_id"]], manual_ids)
                for item in result["results"]
            ],
        }
    )


@router.get("/history")
def history(
    student_id: str = Query(alias="studentId", min_length=1),
    session_type: str | None = Query(default=None, alias="sessionType"),
    repository: PracticeRepository = Depends(get_repository),
) -> dict[str, Any]:
    """练习 / 考试记录（契约 §2.10）：未归档已提交 + 已暂存的练习草稿，时间倒序。

    注意：该路由必须注册在 `/{practice_id}` 之前，否则会被当成 practiceId。
    """
    normalized: SessionType | None = None
    if session_type is not None:
        try:
            normalized = SessionType(session_type)
        except ValueError as exc:
            raise ValidationError("sessionType 只能是 practice 或 chapter_exam") from exc

    sessions = repository.list_history_sessions(
        student_id=student_id, session_type=normalized
    )
    return ok(
        {
            "sessions": [
                {
                    "practiceId": item.practice_id,
                    "sessionType": item.session_type.value,
                    "courseTitle": item.course_title,
                    "startedAt": _cn_iso(item.started_at),
                    "submittedAt": _cn_iso(item.submitted_at),
                    "status": item.status,
                    "totalScore": item.total_score,
                    "fullScore": item.full_score,
                    "correctCount": item.correct_count,
                    "questionCount": item.question_count,
                    "draftSavedAt": _cn_iso(item.draft_saved_at),
                    "generationStatus": item.generation_state
                    or GenerationStatus.READY.value,
                    "generationError": item.generation_error,
                }
                for item in sessions
            ]
        }
    )


@router.put("/{practice_id}/draft")
def save_draft(
    practice_id: str,
    request: SaveDraftRequest,
    service: PracticeSessionService = Depends(get_session_service),
) -> dict[str, Any]:
    """暂存自主练习草稿（仅练习可用；不判分、不扣次数、不调用 LLM）。"""
    saved_at = service.save_draft(
        practice_id, [item.model_dump() for item in request.answers]
    )
    return ok({"practiceId": practice_id, "savedAt": _cn_iso(saved_at)})


@router.post("/{practice_id}/retry")
def retry(
    practice_id: str,
    service: PracticeSessionService = Depends(get_session_service),
) -> dict[str, Any]:
    """复用已提交旧卷再次练习 / 考试：复制题目，不调用 LLM。"""
    result = service.retry(practice_id)
    return ok(
        {
            "practiceId": result.practice_id,
            "sessionType": result.session_type.value,
            "courseTitle": result.course_title,
            "questions": result.questions,
            "warnings": result.warnings,
        }
    )


@router.get("/{practice_id}")
def review(
    practice_id: str,
    repository: PracticeRepository = Depends(get_repository),
) -> dict[str, Any]:
    """练习回顾：未提交不返回参考答案与解析（防作弊），草稿回填 myAnswer。"""
    session = repository.get_session(practice_id=practice_id)
    if session is None:
        raise NotFoundError("练习不存在", code=ErrorCode.PRACTICE_NOT_FOUND)
    submitted = session.status == PracticeStatus.SUBMITTED.value
    generation_status = session.generation_state or GenerationStatus.READY.value
    questions = (
        []
        if generation_status
        in (GenerationStatus.GENERATING.value, GenerationStatus.FAILED.value)
        else repository.get_questions(practice_id=practice_id)
    )
    answers = {
        record.question_id: record for record in repository.get_answers(practice_id=practice_id)
    }
    draft_answers: dict[str, Any] = {}
    if not submitted:
        for item in session.draft_answers or []:
            if isinstance(item, dict) and item.get("questionId") is not None:
                draft_answers[str(item["questionId"])] = item.get("answer")
    return ok(
        {
            "practiceId": session.practice_id,
            "sessionType": session.session_type.value,
            "courseTitle": session.course_title,
            "status": session.status,
            "generationStatus": generation_status,
            "generationError": session.generation_error,
            "warnings": session.generation_warnings or [],
            "startedAt": _cn_iso(session.started_at),
            "submittedAt": _cn_iso(session.submitted_at),
            "draftSavedAt": _cn_iso(session.draft_saved_at),
            "totalScore": session.total_score,
            "fullScore": session.full_score,
            "correctCount": sum(1 for record in answers.values() if record.is_correct),
            "questionCount": len(questions),
            "questions": [
                _review_question(
                    question,
                    answers.get(question.question_id),
                    submitted,
                    draft_answers,
                )
                for question in questions
            ],
        }
    )


def _cn_iso(value: Any) -> str | None:
    """库里是 naive UTC，输出转成带 +08:00 的 ISO8601（契约 §0）。"""
    return to_cn(value).isoformat(timespec="seconds") if value else None


def _review_question(
    question: Any,
    answer: Any | None,
    submitted: bool,
    draft_answers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """回顾题目：未提交回填草稿 myAnswer，不给参考答案与解析。"""
    if submitted:
        my_answer = answer.answer_content if answer else None
    else:
        my_answer = (draft_answers or {}).get(question.question_id)
    payload = {
        "questionId": question.question_id,
        "type": question.question_type,
        "videoId": question.video_id,
        **question.content,
        "myAnswer": my_answer,
    }
    if submitted and answer is not None:
        payload["isCorrect"] = answer.is_correct
        payload["score"] = answer.score
        payload["feedback"] = answer.feedback
    if submitted:
        payload["referenceAnswer"] = question.reference_answer
        payload["explanation"] = question.explanation or ""
    return payload


def _graded_result(
    item: dict[str, Any], record: Any, manual_ids: set[str]
) -> dict[str, Any]:
    """判分结果：转人工题 isCorrect / score 为 null（契约 §2.8、§7.4）。"""
    question_id = item["question_id"]
    is_manual = question_id in manual_ids
    return {
        "questionId": question_id,
        "isCorrect": None if is_manual else item["is_correct"],
        "score": None if is_manual else item["score"],
        "feedback": item["feedback"],
        "referenceAnswer": record.reference_answer,
        "explanation": record.explanation or "",
    }


__all__ = ["router"]
