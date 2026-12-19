"""请求 / 响应 Pydantic 模型（interface 层）。

字段命名：接口一律 camelCase（决策 D-04），由本节模型做 snake_case → camelCase
转换；DB 列保持 snake_case。

安全：任何返回给前端的题目对象都**不含** referenceAnswer / explanation
（生成接口、未提交回顾），防作弊。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class VideoInput(BaseModel):
    videoId: str = Field(min_length=1)
    title: str | None = None
    summary: str | None = None


class GenerateRequest(BaseModel):
    studentId: str = Field(min_length=1)
    courseId: str | None = None
    courseTitle: str | None = None
    videos: list[VideoInput] = Field(default_factory=list)
    authToken: str | None = None


class ChapterExamRequest(BaseModel):
    studentId: str = Field(min_length=1)
    chapterId: str | None = None
    courseId: str | None = None
    courseTitle: str | None = None
    videos: list[VideoInput] = Field(default_factory=list)
    authToken: str | None = None


class AnswerInput(BaseModel):
    questionId: str
    answer: Any


class GradeRequest(BaseModel):
    practiceId: str
    answers: list[AnswerInput] = Field(default_factory=list)
    authToken: str | None = None


class SaveDraftRequest(BaseModel):
    answers: list[AnswerInput] = Field(default_factory=list)


__all__ = [
    "AnswerInput",
    "ChapterExamRequest",
    "GenerateRequest",
    "GradeRequest",
    "SaveDraftRequest",
    "VideoInput",
]
