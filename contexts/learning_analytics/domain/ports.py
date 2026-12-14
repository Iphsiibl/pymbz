"""学情分析领域端口定义（Ports & Adapters 依赖倒置）。

本模块只定义 Protocol，不包含数据库、缓存、记忆或 LLM 具体实现。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from contexts.learning_analytics.domain.models import (
    AnalyticsChatContext,
    ChapterDiagnosisEvidence,
    ChatTurn,
    StudentLearningData,
    WeakPointCandidate,
)


@runtime_checkable
class AnalyticsRepositoryPort(Protocol):
    """学情分析只读数据查询端口（由 infrastructure 层基于共享表模型实现）。"""

    def get_student_learning_data(self, student_id: str) -> StudentLearningData:
        """读取指定学生的视频进度、视频目录、作答记录与章节标题（只读，不写库）。"""
        ...


@runtime_checkable
class AdviceGeneratorPort(Protocol):
    """薄弱点归因建议生成端口（由 infrastructure 层基于 LLMPort 实现）。"""

    def generate_weak_point_advice(
        self,
        candidate: WeakPointCandidate,
        *,
        evidence: ChapterDiagnosisEvidence | None = None,
    ) -> str:
        """为单个薄弱章节生成一句话归因与改进建议（FR-024）。"""
        ...


@runtime_checkable
class AnalyticsChatPort(Protocol):
    """学情对话与综合诊断端口（驱动 POST /api/v1/analytics/agent 聊天输出）。"""

    def reply(self, context: AnalyticsChatContext) -> str:
        """基于学员实时学情数据与追问消息生成诊断回复；无法生成时返回空串触发兜底。"""
        ...


@runtime_checkable
class ConversationMemoryPort(Protocol):
    """学情对话多轮上下文记忆端口（由 infrastructure 层包装 shared.infrastructure.memory 实现）。"""

    def get_history(self, conversation_id: str, *, limit: int = 10) -> list[ChatTurn]:
        """获取指定会话最近若干条消息。"""
        ...

    def append_turn(
        self,
        conversation_id: str,
        *,
        user_message: str,
        assistant_reply: str,
    ) -> None:
        """追加一轮用户提问与助手回复。"""
        ...


__all__ = [
    "AdviceGeneratorPort",
    "AnalyticsChatPort",
    "AnalyticsRepositoryPort",
    "ConversationMemoryPort",
]
