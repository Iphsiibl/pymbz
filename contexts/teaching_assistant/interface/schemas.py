"""请求/响应 schema（interface 层，camelCase 对齐 API 契约）。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from contexts.teaching_assistant.domain.models import (
    AskResult, ConversationMessageItem, ConversationSummary, SourceRef,
)
from shared.common.util.date_util import iso, to_cn


class AskRequest(BaseModel):
    conversationId: str = Field(..., min_length=1)
    studentId: str = Field(default="", description="学员 ID，存 user_id")
    question: str = Field(..., min_length=1)


class SourceSchema(BaseModel):
    chapterId: str
    chapterTitle: str
    videoId: str
    anchor: str
    excerpt: str
    score: float = 0.0
    docTitle: str = ""  # 文献/课件名称，前端参考课件列表展示用


class ConversationSummarySchema(BaseModel):
    conversationId: str
    title: str
    messageCount: int
    lastTime: str = ""

    @staticmethod
    def from_summary(s: ConversationSummary) -> "ConversationSummarySchema":
        return ConversationSummarySchema(
            conversationId=s.conversation_id,
            title=s.title,
            messageCount=s.message_count,
            lastTime=iso(to_cn(s.last_time)) or "",
        )


class ConversationMessageSchema(BaseModel):
    role: str
    message: str
    sources: list[dict] | None = None
    createTime: str = ""

    @staticmethod
    def from_item(m: ConversationMessageItem) -> "ConversationMessageSchema":
        return ConversationMessageSchema(
            role=m.role,
            message=m.message,
            sources=m.sources,
            createTime=iso(to_cn(m.create_time)) or "",
        )


class ConversationListSchema(BaseModel):
    conversations: list[ConversationSummarySchema]


class ConversationDetailSchema(BaseModel):
    conversationId: str
    messages: list[ConversationMessageSchema]


class AskResponse(BaseModel):
    conversationId: str
    answer: str
    sources: list[SourceSchema] = Field(default_factory=list)
    hasEvidence: bool = True

    @staticmethod
    def from_result(conversation_id: str, result: AskResult) -> "AskResponse":
        return AskResponse(
            conversationId=conversation_id,
            answer=result.answer,
            sources=[SourceSchema(
                chapterId=s.chapter_id,
                chapterTitle=s.chapter_title,
                videoId=s.video_id,
                anchor=s.anchor,
                excerpt=s.excerpt,
                score=s.score,
                docTitle=s.doc_title,
            ) for s in result.sources],
            hasEvidence=result.has_evidence,
        )
