"""助教 REST 路由：POST /teaching/ask。

路由一律 return ok(...)，不写 try/except（异常由 api/handlers.py 统一转换）。
"""
from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse
from sqlalchemy.orm import Session

from shared.infrastructure.db.models import Chapter, Video
from shared.infrastructure.db.session import get_session
from shared.infrastructure.web.response import ok

from contexts.teaching_assistant.application.ask_service import AskService
from contexts.teaching_assistant.infrastructure.document_store import (
    extract_paragraph,
    locate_pdf_page,
    read_markdown,
    resolve_pdf,
    resolve_markdown,
    safe_doc_id,
)
from contexts.teaching_assistant.infrastructure.repositories import SqlConversationRepository
from contexts.teaching_assistant.interface.dependencies import (
    get_ask_service,
    get_conversation_repository,
)
from contexts.teaching_assistant.interface.schemas import (
    AskRequest,
    AskResponse,
    ConversationDetailSchema,
    ConversationListSchema,
    ConversationMessageSchema,
    ConversationSummarySchema,
    SourceLocationSchema,
)

router = APIRouter(tags=["teaching"])


@router.post("/ask")
def ask(request: AskRequest,
        service: AskService = Depends(get_ask_service)) -> dict:
    result = service.ask(
        conversation_id=request.conversationId,
        student_id=request.studentId,
        question=request.question,
    )
    return ok(AskResponse.from_result(request.conversationId, result).model_dump())


@router.get("/conversations")
def list_conversations(
    studentId: str = "",
    repo: SqlConversationRepository = Depends(get_conversation_repository),
) -> dict:
    """历史会话列表：按 conversation_id 归组，倒序返回。

    游客（未登录，studentId 为空）没有可找回的历史：直接返回空列表，
    不查询 user_id 为空的记录，避免把其他游客的会话串给当前访客。
    """
    if not studentId.strip():
        return ok(ConversationListSchema(conversations=[]).model_dump())
    items = repo.list_conversations(user_id=studentId)
    payload = ConversationListSchema(
        conversations=[ConversationSummarySchema.from_summary(s) for s in items]
    )
    return ok(payload.model_dump())


@router.get("/conversations/{conversation_id}/messages")
def get_conversation_messages(
    conversation_id: str,
    repo: SqlConversationRepository = Depends(get_conversation_repository),
) -> dict:
    """会话详情：按时间正序返回该会话的全部消息（含 assistant 的 sources）。"""
    items = repo.list_messages(conversation_id=conversation_id)
    payload = ConversationDetailSchema(
        conversationId=conversation_id,
        messages=[ConversationMessageSchema.from_item(m) for m in items],
    )
    return ok(payload.model_dump())


def _read_source_text(doc_id: str, session: Session) -> str | None:
    """先读 data/clean 文件，再回退到 DB 中 chapter/video 的 content_md。"""
    text = read_markdown(doc_id)
    if text is not None:
        return text
    video = session.get(Video, doc_id)
    if video is not None and video.content_md:
        return video.content_md
    chapter = session.get(Chapter, doc_id)
    if chapter is not None and chapter.content_md:
        return chapter.content_md
    return None


@router.get("/sources/{doc_id}/locate")
def locate_source(
    doc_id: str,
    anchor: str = "",
    excerpt: str = "",
    session: Session = Depends(get_session),
) -> dict:
    """返回来源对应的原文段落、段内位置与原始 PDF 页码。"""
    try:
        safe_id = safe_doc_id(doc_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    content = _read_source_text(safe_id, session)
    pdf_available = resolve_pdf(safe_id) is not None
    page = (
        locate_pdf_page(safe_id, anchor, excerpt)
        if pdf_available
        else None
    )
    paragraph, paragraph_index, paragraph_total = extract_paragraph(
        content, anchor, excerpt
    )
    payload = SourceLocationSchema(
        docId=safe_id,
        pdfAvailable=pdf_available,
        markdownAvailable=resolve_markdown(safe_id) is not None,
        page=page,
        paragraph=paragraph or "",
        paragraphIndex=paragraph_index,
        paragraphTotal=paragraph_total,
    )
    return ok(payload.model_dump())


@router.get("/sources/{doc_id}/pdf")
def get_source_pdf(doc_id: str, anchor: str = "", excerpt: str = ""):
    """打开 sources 对应的原始课件 PDF；带 anchor 时跳到证据所在页。"""
    try:
        path = resolve_pdf(doc_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if path is None:
        raise HTTPException(status_code=404, detail="未找到对应的原始课件 PDF")

    if anchor or excerpt:
        try:
            page = (
                locate_pdf_page(doc_id, anchor, excerpt)
                if excerpt
                else locate_pdf_page(doc_id, anchor)
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if page:
            # 浏览器 PDF 阅读器用 #page=N 定位；重定向 URL 不带 anchor 查询参数，
            # 避免再次触发定位逻辑形成循环。
            return RedirectResponse(
                url=f"/api/v1/teaching/sources/{quote(doc_id, safe='')}/pdf#page={page}",
                status_code=302,
            )

    return FileResponse(
        path,
        media_type="application/pdf",
        filename=path.name,
        content_disposition_type="inline",
    )


@router.get("/sources/{doc_id}/markdown")
def get_source_markdown(doc_id: str):
    """查看 sources 对应的课件 Markdown 文本（PDF 转出，便于全文检索位置）。"""
    try:
        text = read_markdown(doc_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if text is None:
        raise HTTPException(status_code=404, detail="未找到对应的课件 Markdown")
    return PlainTextResponse(text, media_type="text/markdown; charset=utf-8")
