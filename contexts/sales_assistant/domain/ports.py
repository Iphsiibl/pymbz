"""营销领域端口（依赖倒置的接口侧）。

application 层只依赖本文件的 Protocol，具体实现放 infrastructure；
这样用例可以用 Fake 端口做单测，不碰数据库与 LLM（决策 D-06、需求书 §6.5.2）。
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol, runtime_checkable

from contexts.sales_assistant.domain.lead import LeadDraft
from contexts.sales_assistant.domain.value_objects import CategoryTree, Course, Intent


@dataclass(frozen=True, slots=True)
class FaqHit:
    """FAQ 命中结果：`answer` 是知识库原文，不做任何改写。"""

    faq_id: str
    question: str
    answer: str
    category: str
    score: float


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
class LeadFilter:
    """管理端线索筛选（FR-028）：条件一律下推到 SQL。"""

    direction: str | None = None
    source: str | None = None
    vip: bool | None = None
    status: str | None = None
    keyword: str | None = None
    limit: int = 20
    offset: int = 0


@dataclass(frozen=True, slots=True)
class LeadView:
    """线索的展示形态。

    `phone` / `wechat` 是**管理端专用明文**（演示期按业务要求去掉打码，属对 §12.3 的显式豁免）；
    招生侧对外话术与日志仍只用 `phone_masked` / `wechat_masked`。
    """

    lead_id: str
    phone: str | None
    wechat: str | None
    phone_masked: str | None
    wechat_masked: str | None
    intent_direction: str | None
    remark: str | None
    source: str
    follow_status: str
    is_vip_reported: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ConversationSummary:
    """会话列表行：按 conversation_id 聚合。"""

    conversation_id: str
    message_count: int
    started_at: datetime
    last_at: datetime
    first_question: str | None


@dataclass(frozen=True, slots=True)
class MessageView:
    """会话详情里的一条消息（role 为 user / assistant）。"""

    role: str
    message: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ReplyRequest:
    """话术生成入参：状态机结果 + 课程 + 分类树 + 历史 + 命中的知识库原文。

    `faq_hits` 非空时表示本轮是 FAQ 问答：模型只能改写给定原文，不得新增事实。
    """

    intent: Intent
    courses: Sequence[Course]
    tree: CategoryTree
    history: Sequence[DialogueTurn] = ()
    faq_hits: Sequence[FaqHit] = ()


@dataclass(frozen=True, slots=True)
class ReplyResult:
    """话术结果。

    - `degraded=True`：LLM 重试后仍失败或整段不合规，已换成确定性兜底话术；
    - `repaired=True`：模型输出里有违规句，已按句删掉违规部分，其余措辞保留。

    两者互斥：能修剪就不整段降级——模板话术一眼假，修剪版还是模型写的。
    """

    text: str
    degraded: bool = False
    repaired: bool = False


@dataclass(frozen=True, slots=True)
class StreamPiece:
    """流式话术的一块输出。

    - `delta` 非空：一段增量文本，直接推给前端逐字显示；
    - `delta` 为空且 `final` 不为 None：生成结束的终审结果。
      `final` 是过完规则闸门的最终文本（可能是合规原文，也可能是兜底），
      `replaced` 为 True 表示与前面推出的 delta 不同、前端需要替换已显示内容。
    """

    delta: str = ""
    final: str | None = None
    replaced: bool = False


@dataclass(frozen=True, slots=True)
class StreamEvent:
    """应用层流式事件：SSE 路由直接序列化这三类事件。"""

    kind: str  # "delta" | "done" | "replace"
    payload: dict[str, Any]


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
    """线索仓储（FR-005 :371-376、FR-028 :553-558）。"""

    def create(self, draft: LeadDraft) -> LeadRecord:
        """写出生一条线索，返回 leadId 与创建时间（naive UTC）。"""
        ...

    def list(self, query: LeadFilter) -> tuple[int, Sequence[LeadView]]:
        """按条件分页查询，返回 (总数, 当前页)。条件由实现下推到 SQL。"""
        ...

    def get(self, lead_id: str) -> LeadView | None:
        ...

    def update(
        self,
        lead_id: str,
        *,
        follow_status: str | None = None,
        remark: str | None = None,
    ) -> LeadView | None:
        """更新跟进状态与备注；不存在返回 None。"""
        ...


@runtime_checkable
class ConversationQueryPort(Protocol):
    """会话查询（管理端「用户对话」页）。"""

    def list(
        self,
        *,
        source: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[int, Sequence[ConversationSummary]]:
        ...

    def messages(self, conversation_id: str) -> Sequence[MessageView]:
        ...


@runtime_checkable
class ReplyComposerPort(Protocol):
    """话术生成（大模型组织推荐话术，FR-002 :354）。

    实现必须自己消化 LLM 异常：重试一次 → 降级为确定性兜底话术（§11.1 :749-757），
    不要把异常抛给用例。兜底话术同样受「不得出现课时与价格」约束（决策 D-11）。
    """

    def compose(self, request: ReplyRequest) -> ReplyResult:
        ...

    def compose_stream(self, request: ReplyRequest) -> Iterator[StreamPiece]:
        """流式话术：逐块 yield `delta`，最后 yield 一块带 `final` 的终审结果。

        默认实现退化为一次性 `compose`，保证只实现 `compose` 的替身仍满足协议；
        真实实现（LLMReplyComposer）覆盖它做逐字流式。终审仍要过规则闸门。
        """
        result = self.compose(request)
        yield StreamPiece(delta=result.text)
        yield StreamPiece(final=result.text)


@runtime_checkable
class FaqIndexPort(Protocol):
    """FAQ 知识库检索（向量 + 关键词混合，FR-003 的常见问题）。

    命中返回知识库原文，不生成、不改写；实现必须自行降级（无 Embedding 时走关键词）。
    `search_topk` 供多轮/复合问题取候选，`search` 保留单条语义。
    """

    def search(self, query: str) -> FaqHit | None:
        ...

    def search_topk(
        self,
        query: str,
        *,
        raw: str | None = None,
        k: int = 3,
    ) -> Sequence[FaqHit]:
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


@dataclass(frozen=True, slots=True)
class RecentUserMessage:
    """历史里的用户原话（未命中问题审计用，只读）。"""

    conversation_id: str
    user_id: str | None
    message: str
    created_at: datetime


@runtime_checkable
class ConversationAuditPort(Protocol):
    """按时间倒序回放历史用户消息（未命中问题审计）。

    为什么不复用 `ConversationQueryPort`：那个是"按会话聚合 / 取单会话详情"，
    这里是"跨会话按时间捞原始问句"——查询形态与用途都不同，
    混在一起会让管理端列表被审计需求拖慢。
    """

    def recent_user_messages(
        self,
        *,
        limit: int,
        since: datetime | None = None,
    ) -> Sequence[RecentUserMessage]:
        """最新的在前；`since` 为空表示不限时间。"""
        ...
