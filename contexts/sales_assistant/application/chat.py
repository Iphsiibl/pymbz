"""对话编排用例（SA-04）。

一次请求的完整链路（FR-001~FR-006）：
运行期历史 → 重放还原跨轮状态 → 判定本轮意图 → 查课程 → 生成话术
→ 写运行期记忆 → 落两条 conversation_message（source=sales）→ 返回契约结构。

分层约束：本层只依赖 domain 的端口（依赖倒置），不 import infrastructure；
不写 try/except 包住业务异常——只有「会话记录失败」这一处刻意降级。
"""

from __future__ import annotations

import logging
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any

from contexts.sales_assistant.domain.course_match import filter_courses
from contexts.sales_assistant.domain.faq_query import build_search_query
from contexts.sales_assistant.domain.intent import detect_intent, detect_intent_from_history
from contexts.sales_assistant.domain.ports import (
    ConversationRepositoryPort,
    CourseCatalogPort,
    DialogueMemoryPort,
    DialogueTurn,
    FaqHit,
    FaqIndexPort,
    ReplyComposerPort,
    ReplyRequest,
    StreamEvent,
)
from contexts.sales_assistant.domain.value_objects import (
    CategoryTree,
    Course,
    GuidanceAction,
    Intent,
    IntentKind,
)

logger = logging.getLogger(__name__)

# 次条候选与首条的分差阈值：超过这个差距就只保留一条，避免混入无关主题
_FAQ_SCORE_GAP = 0.10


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
        faq_index: FaqIndexPort | None = None,
    ) -> None:
        self._catalog = catalog
        self._conversations = conversations
        self._memory = memory
        self._composer = composer
        self._faq = faq_index

    def execute(self, command: ChatCommand) -> ChatOutcome:
        history = list(self._memory.history(command.conversation_id))
        tree = self._catalog.get_tree(conversation_id=command.conversation_id)

        # FAQ 优先：先按上文改写检索句，取 top 候选；命中后以原文为**唯一事实源**
        # 交给话术层改写（客服口吻）。改写不可用时退回原文，保证一定能答上。
        hits = self._collect_faq_hits(command, history)
        if hits:
            return self._answer_faq(command, hits, tree=tree, history=history)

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
        elif reply.repaired:
            logger.info("话术含违规句，已按句修剪，conversationId=%s", command.conversation_id)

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

    def execute_stream(self, command: ChatCommand) -> Iterator[StreamEvent]:
        """`execute` 的流式版：意图/FAQ/查课/落库完全一致，仅话术生成逐块输出。

        事件序列：
        - 若干 `delta`（逐字增量）
        - 至多一个 `replace`（终审不通过时，用合规文本覆盖已推出的 delta）
        - 一个 `done`（带契约 §2.2 的完整 data + 终审后的 reply）

        落库与记忆写入放在流结束后，用**终审文本**（而非中途 delta 拼接），
        保证库里存的、前端显示的、规则校验过的是同一份合规文本。
        """
        history = list(self._memory.history(command.conversation_id))
        tree = self._catalog.get_tree(conversation_id=command.conversation_id)

        hits = self._collect_faq_hits(command, history)
        if hits:
            intent, courses, request = self._faq_stream_request(command, hits, tree, history)
        else:
            previous = detect_intent_from_history(
                [turn.content for turn in history if turn.role == "user"],
                tree=tree,
            )
            intent = detect_intent(command.message, previous=previous, tree=tree)
            courses = self._resolve_courses(intent)
            request = ReplyRequest(intent=intent, courses=courses, tree=tree, history=history)

        final_text = ""
        for piece in self._composer.compose_stream(request):
            if piece.delta:
                yield StreamEvent(kind="delta", payload={"text": piece.delta})
            if piece.final is not None:
                final_text = piece.final
                if piece.replaced:
                    yield StreamEvent(kind="replace", payload={"text": piece.final})

        if not final_text:
            # 极端兜底：流式一次 delta 都没产出（如空响应），用非流式结果补上
            fallback = self._composer.compose(request)
            final_text = fallback.text
            yield StreamEvent(kind="delta", payload={"text": final_text})

        self._memory.append(command.conversation_id, "user", command.message)
        self._memory.append(command.conversation_id, "assistant", final_text)
        recorded = self._record(command, final_text)
        outcome = ChatOutcome(
            conversation_id=command.conversation_id,
            reply=final_text,
            intent=intent,
            courses=courses,
            need_lead=need_lead_for(intent),
            recorded=recorded,
        )
        yield StreamEvent(kind="done", payload=outcome.to_api())

    def _faq_stream_request(
        self,
        command: ChatCommand,
        hits: Sequence[FaqHit],
        tree: CategoryTree,
        history: Sequence[DialogueTurn],
    ) -> tuple[Intent, Sequence[Course], ReplyRequest]:
        """FAQ 命中的流式请求：intent/courses 与 `_answer_faq` 保持一致。"""
        best = hits[0]
        intent = Intent(
            level1=None,
            level2=None,
            kind=IntentKind.ENROLLMENT if best.category == "enrollment" else IntentKind.STUDY,
            action=GuidanceAction.ANSWER_FAQ,
        )
        request = ReplyRequest(
            intent=intent,
            courses=(),
            tree=tree,
            history=history,
            faq_hits=tuple(hits),
        )
        return intent, (), request

    def _collect_faq_hits(
        self,
        command: ChatCommand,
        history: Sequence[DialogueTurn],
    ) -> list[FaqHit]:
        """改写检索句 → 取 top 候选；只保留与首条足够接近的补充原文。

        补一条是为了复合问题（"学费怎么交、服务多久"）能同时拿到依据；
        但差距过大的候选会把无关主题混进事实源，宁可不要。
        """
        if self._faq is None:
            return []
        recent_user = [turn.content for turn in history if turn.role == "user"][-1:]
        query = build_search_query(command.message, recent_user)
        if query != command.message:
            logger.info(
                "FAQ 检索句已按上文改写：%s -> %s",
                command.message,
                query,
            )
        hits = list(self._faq.search_topk(query, raw=command.message, k=3))
        if not hits:
            return []
        best = hits[0]
        extra = [hit for hit in hits[1:2] if best.score - hit.score <= _FAQ_SCORE_GAP]
        return [best, *extra]

    def _answer_faq(
        self,
        command: ChatCommand,
        hits: Sequence[FaqHit],
        *,
        tree: CategoryTree,
        history: Sequence[DialogueTurn],
    ) -> ChatOutcome:
        """FAQ 命中：原文只做事实源，回复由话术层改写成客服口吻。

        改写失败（模型不可用 / 未过校验）时退回首条原文——原文是人工审过的，
        宁可语气生硬，也不能让用户拿不到答案。
        """
        best = hits[0]
        intent = Intent(
            level1=None,
            level2=None,
            kind=IntentKind.ENROLLMENT if best.category == "enrollment" else IntentKind.STUDY,
            action=GuidanceAction.ANSWER_FAQ,
        )
        result = self._composer.compose(
            ReplyRequest(
                intent=intent,
                courses=(),
                tree=tree,
                history=history,
                faq_hits=tuple(hits),
            )
        )
        text = best.answer if result.degraded else result.text
        self._memory.append(command.conversation_id, "user", command.message)
        self._memory.append(command.conversation_id, "assistant", text)
        recorded = self._record(command, text)
        logger.info(
            "FAQ 命中 %s(+%d) score=%.3f degraded=%s conversationId=%s",
            best.faq_id,
            len(hits) - 1,
            best.score,
            result.degraded,
            command.conversation_id,
        )
        return ChatOutcome(
            conversation_id=command.conversation_id,
            reply=text,
            intent=intent,
            courses=[],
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
