"""请求/响应 schema（interface 层，camelCase 对齐 API 契约）。"""
from __future__ import annotations

from pydantic import BaseModel, Field

from contexts.teaching_assistant.domain.models import AskResult, SourceRef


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
            ) for s in result.sources],
            hasEvidence=result.has_evidence,
        )
