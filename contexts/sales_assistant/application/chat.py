"""对话编排用例（SA-04）。

一次请求的完整链路（FR-001~FR-006）：
运行期历史 → 重放还原跨轮状态 → 判定本轮意图 → 查课程 → 生成话术
→ 写运行期记忆 → 落两条 conversation_message（source=sales）→ 返回契约结构。

分层约束：本层只依赖 domain 的端口（依赖倒置），不 import infrastructure；
不写 try/except 包住业务异常——只有「会话记录失败」这一处刻意降级。
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from contexts.sales_assistant.domain.course_match import filter_courses
from contexts.sales_assistant.domain.intent import detect_intent, detect_intent_from_history
from contexts.sales_assistant.domain.ports import (
    ConversationRepositoryPort,
    CourseCatalogPort,
    DialogueMemoryPort,
    ReplyComposerPort,
    ReplyRequest,
)
from contexts.sales_assistant.domain.value_objects import (
    Course,
    GuidanceAction,
    Intent,
    IntentKind,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ChatCommand:
    """一次营销对话请求（conversationId 由前端生成，契约 §2.2）。"""

    conversation_id: str
    message: str
    user_id: str | None = None


@dataclass(frozen=True, slots=True)
class ChatOutcome:
    """一次营销对话结果，字段与契约 §2.2 的 data 一一对应。"""

    conversation_id: str
    reply: str
    intent: Intent
    courses: Sequence[Course]
    need_lead: bool
    recorded: bool

    def to_api(self) -> dict[str, Any]:
        """只输出契约里存在的 6 个字段，不自造字段。"""
        return {
            "conversationId": self.conversation_id,
            "reply": self.reply,
            "intent": self.intent.to_api(),
            "courses": [course.to_api() for course in self.courses],
            "needLead": self.need_lead,
            "recorded": self.recorded,
        }


def need_lead_for(intent: Intent) -> bool:
    """留资入口何时出现（决策 D-13、ACC-003 :1122）。

    - 已推荐课程 / 该方向暂无课程 → 出留资入口（ACC-014 要求无匹配时引导留资）；
    - 报名与就业咨询 → 出留资入口；
    - 仍在分类引导、学习咨询 → 先不出，避免过早打扰。
    """
    if intent.action in (GuidanceAction.RECOMMEND, GuidanceAction.NO_MATCH):
        return True
    return intent.kind is IntentKind.ENROLLMENT


class SalesChatUseCase:
    """营销对话编排。端口全部由外部注入，便于单测替换为 Fake。"""

    def __init__(
        self,
        *,
        catalog: CourseCatalogPort,
        conversations: ConversationRepositoryPort,
        memory: DialogueMemoryPort,
        composer: ReplyComposerPort,
    ) -> None:
        self._catalog = catalog
        self._conversations = conversations
        self._memory = memory
        self._composer = composer

    def execute(self, command: ChatCommand) -> ChatOutcome:
        history = list(self._memory.history(command.conversation_id))
        tree = self._catalog.get_tree(conversation_id=command.conversation_id)

        previous = detect_intent_from_history(
            [turn.content for turn in history if turn.role == "user"],
            tree=tree,
        )
        intent = detect_intent(command.message, previous=previous, tree=tree)

        courses = self._resolve_courses(intent)
        reply = self._composer.compose(
            ReplyRequest(intent=intent, courses=courses, tree=tree, history=history)
        )
        if reply.degraded:
            logger.info("话术已降级为兜底模板，conversationId=%s", command.conversation_id)

        # 运行期上下文（多轮记忆）与落库记录是两件事：先写记忆，再落库
        self._memory.append(command.conversation_id, "user", command.message)
        self._memory.append(command.conversation_id, "assistant", reply.text)

        recorded = self._record(command, reply.text)

        return ChatOutcome(
            conversation_id=command.conversation_id,
            reply=reply.text,
            intent=intent,
            courses=courses,
            need_lead=need_lead_for(intent),
            recorded=recorded,
        )

    def _resolve_courses(self, intent: Intent) -> list[Course]:
        """只有定位到二级分类才查课程；一级条件下推到 SQL，二级在内存精确匹配。"""
        if intent.action is not GuidanceAction.RECOMMEND or not intent.level1:
            return []
        return filter_courses(
            self._catalog.list_courses(intent.level1),
            intent.level1,
            intent.level2,
        )

    def _record(self, command: ChatCommand, reply_text: str) -> bool:
        """落两条会话记录（FR-006 :383）。

        记录失败不阻塞用户拿到回复：契约有 recorded 字段，如实返回 False 即可。
        """
        try:
            self._conversations.append_pair(
                conversation_id=command.conversation_id,
                user_id=command.user_id,
                user_message=command.message,
                assistant_message=reply_text,
            )
        except Exception:  # noqa: BLE001 - 会话记录是旁路，失败只降级不中断
            logger.warning(
                "会话记录写入失败，conversationId=%s",
                command.conversation_id,
                exc_info=True,
            )
            return False
        return True
