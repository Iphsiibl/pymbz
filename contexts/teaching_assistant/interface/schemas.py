"""请求/响应 schema（interface 层，camelCase 对齐 API 契约）。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from contexts.teaching_assistant.domain.models import (
    AskResult, ConversationMessageItem, ConversationSummary, SourceRef,
)
from shared.common.util.date_util import iso, to_cn


class AskRequest(BaseModel):
    conversationId: str = Field(..., min_length=1)
    studentId: str = Field(default="", description="学员 ID，存 user_id；游客体验为空")
    question: str = Field(..., min_length=1)

    @field_validator("studentId", mode="before")
    @classmethod
    def _none_or_blank_as_guest(cls, value: object) -> object:
        """游客体验（助教是公开接口，契约 §2.4 / 决策 D-19）：

        前端未登录时 session.studentId 为 null，请求体里可能出现
        studentId=null 或缺省——统一按空串（游客）处理，不报 422。
        登录学员仍传 studentId，落库 user_id 不变。
        """
        if value is None:
            return ""
        return value


class SourceSchema(BaseModel):
    chapterId: str
    chapterTitle: str
    videoId: str
    anchor: str
    excerpt: str
    score: float = 0.0
    docTitle: str = ""  # 文献/课件名称，前端参考课件列表展示用


class SourceLocationSchema(BaseModel):
    """课件溯源定位结果：原文段落与原始 PDF 页码。"""

    docId: str = ""
    pdfAvailable: bool = False
    markdownAvailable: bool = False
    page: int | None = None
    paragraph: str = ""
    paragraphIndex: int | None = None
    paragraphTotal: int = 0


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
