"""助教 REST 路由：POST /teaching/ask。

路由一律 return ok(...)，不写 try/except（异常由 api/handlers.py 统一转换）。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from contexts.teaching_assistant.application.ask_service import AskService
from contexts.teaching_assistant.interface.dependencies import get_ask_service
from contexts.teaching_assistant.interface.schemas import AskRequest, AskResponse
from shared.infrastructure.web.response import ok

router = APIRouter(prefix="/teaching", tags=["teaching"])


@router.post("/ask")
def ask(request: AskRequest,
        service: AskService = Depends(get_ask_service)) -> dict:
    result = service.ask(
        conversation_id=request.conversationId,
        student_id=request.studentId,
        question=request.question,
    )
    return ok(AskResponse.from_result(request.conversationId, result).model_dump())
