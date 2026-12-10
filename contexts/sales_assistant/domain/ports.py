"""营销领域端口（依赖倒置的接口侧）。

application 层只依赖本文件的 Protocol，具体实现放 infrastructure；
这样用例可以用 Fake 端口做单测，不碰数据库与 LLM（决策 D-06、需求书 §6.5.2）。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

from contexts.sales_assistant.domain.lead import LeadDraft
from contexts.sales_assistant.domain.value_objects import CategoryTree, Course, Intent


@dataclass(frozen=True, slots=True)
class DialogueTurn:
    """一轮对话消息（运行期上下文，不是落库记录）。"""

    role: str
    content: str


@dataclass(frozen=True, slots=True)
class LeadRecord:
    """落库后的线索。"""

    lead_id: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ReplyRequest:
    """话术生成入参：状态机结果 + 课程 + 分类树 + 历史。"""

    intent: Intent
    courses: Sequence[Course]
    tree: CategoryTree
    history: Sequence[DialogueTurn] = ()


@dataclass(frozen=True, slots=True)
class ReplyResult:
    """话术结果。degraded=True 表示 LLM 重试后仍失败，已降级为确定性兜底话术。"""

    text: str
    degraded: bool = False


@runtime_checkable
class CourseCatalogPort(Protocol):
    """课程目录（决策 D-14：v1.0 用本地 course 表，后续换外部系统只换适配器）。"""

    def get_tree(self, *, conversation_id: str) -> CategoryTree:
        """分类树：一级固定四个，二级来自 course.subject_level2 去重。

        同一会话内缓存，不重复查（FR-001 :350）。
        """
        ...

    def list_courses(self, level1: str | None = None) -> Sequence[Course]:
        """按一级分类查课程；None 表示全部课程（构建分类树时用）。

        FR-002 :354 要求实时查询；一级条件应下推到 SQL，不要整表捞出后过滤。
        """
        ...


@runtime_checkable
class ConversationRepositoryPort(Protocol):
    """会话记录仓储（FR-006 :383）：一次对话落 user + assistant 两条，source=sales。"""

    def append_pair(
        self,
        *,
        conversation_id: str,
        user_id: str | None,
        user_message: str,
        assistant_message: str,
    ) -> None:
        """落两条 conversation_message。失败抛异常，由用例降级为 recorded=False。"""
        ...


@runtime_checkable
class LeadRepositoryPort(Protocol):
    """线索仓储（FR-005 :371-376）。"""

    def create(self, draft: LeadDraft) -> LeadRecord:
        """写出生一条线索，返回 leadId 与创建时间（naive UTC）。"""
        ...


@runtime_checkable
class ReplyComposerPort(Protocol):
    """话术生成（大模型组织推荐话术，FR-002 :354）。

    实现必须自己消化 LLM 异常：重试一次 → 降级为确定性兜底话术（§11.1 :749-757），
    不要把异常抛给用例。兜底话术同样受「不得出现课时与价格」约束（决策 D-11）。
    """

    def compose(self, request: ReplyRequest) -> ReplyResult:
        ...


@runtime_checkable
class DialogueMemoryPort(Protocol):
    """多轮对话的运行期记忆（包装 shared 的 MemoryPort，FR-001 :350）。

    只存运行期上下文；落库由 ConversationRepositoryPort 负责——两者不要混用。
    """

    def append(self, session_id: str, role: str, content: str) -> None:
        ...

    def history(self, session_id: str) -> Sequence[DialogueTurn]:
        ...
