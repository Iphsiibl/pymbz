"""营销接口的依赖注入组装。

进程内状态只有两处：分类树缓存与会话记忆（都是「运行期上下文」，不入库）。
其余每次请求新建（Session、仓储、话术适配器）。
"""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.orm import Session

from contexts.sales_assistant.application.admin import (
    GetConversationUseCase,
    GetLeadUseCase,
    ListConversationsUseCase,
    ListLeadsUseCase,
    UpdateLeadUseCase,
)
from contexts.sales_assistant.application.chat import SalesChatUseCase
from contexts.sales_assistant.application.lead import SubmitLeadUseCase
from contexts.sales_assistant.domain.ports import (
    ConversationQueryPort,
    ConversationRepositoryPort,
    CourseCatalogPort,
    DialogueMemoryPort,
    FaqIndexPort,
    LeadRepositoryPort,
    ReplyComposerPort,
)
from contexts.sales_assistant.infrastructure.catalog import CategoryTreeCache, SqlCourseCatalog
from contexts.sales_assistant.infrastructure.faq_index import LocalFaqIndex
from contexts.sales_assistant.infrastructure.memory import MemoryStoreAdapter
from contexts.sales_assistant.infrastructure.reply import LLMReplyComposer
from contexts.sales_assistant.infrastructure.repository import (
    SqlConversationQuery,
    SqlConversationRepository,
    SqlLeadRepository,
)
from shared.infrastructure.db import get_session
from shared.infrastructure.llm import LLMPort, get_llm

_tree_cache = CategoryTreeCache()
_memory: MemoryStoreAdapter = MemoryStoreAdapter()
_faq_index = LocalFaqIndex()


def get_faq_index() -> FaqIndexPort:
    """进程内 FAQ 索引单例：向量只在首次检索时算一次并缓存到 data/。"""
    return _faq_index


def get_catalog(session: Session = Depends(get_session)) -> CourseCatalogPort:
    return SqlCourseCatalog(session, cache=_tree_cache)


def get_conversations(session: Session = Depends(get_session)) -> ConversationRepositoryPort:
    return SqlConversationRepository(session)


def get_leads(session: Session = Depends(get_session)) -> LeadRepositoryPort:
    return SqlLeadRepository(session)


def get_memory() -> DialogueMemoryPort:
    return _memory


def get_composer(llm: LLMPort = Depends(get_llm)) -> ReplyComposerPort:
    return LLMReplyComposer(llm)


def get_chat_use_case(
    catalog: CourseCatalogPort = Depends(get_catalog),
    conversations: ConversationRepositoryPort = Depends(get_conversations),
    memory: DialogueMemoryPort = Depends(get_memory),
    composer: ReplyComposerPort = Depends(get_composer),
    faq_index: FaqIndexPort = Depends(get_faq_index),
) -> SalesChatUseCase:
    return SalesChatUseCase(
        catalog=catalog,
        conversations=conversations,
        memory=memory,
        composer=composer,
        faq_index=faq_index,
    )


def get_lead_use_case(leads: LeadRepositoryPort = Depends(get_leads)) -> SubmitLeadUseCase:
    return SubmitLeadUseCase(leads=leads)


__all__ = [
    "get_catalog",
    "get_chat_use_case",
    "get_composer",
    "get_conversations",
    "get_faq_index",
    "get_lead_use_case",
    "get_leads",
    "get_memory",
]


# ---------------------------------------------------------------- 管理端（FR-028）

def get_conversation_query(
    session: Session = Depends(get_session),
) -> ConversationQueryPort:
    return SqlConversationQuery(session)


def get_list_leads_use_case(
    leads: LeadRepositoryPort = Depends(get_leads),
) -> ListLeadsUseCase:
    return ListLeadsUseCase(leads)


def get_lead_detail_use_case(
    leads: LeadRepositoryPort = Depends(get_leads),
) -> GetLeadUseCase:
    return GetLeadUseCase(leads)


def get_update_lead_use_case(
    leads: LeadRepositoryPort = Depends(get_leads),
) -> UpdateLeadUseCase:
    return UpdateLeadUseCase(leads)


def get_list_conversations_use_case(
    query: ConversationQueryPort = Depends(get_conversation_query),
) -> ListConversationsUseCase:
    return ListConversationsUseCase(query)


def get_conversation_use_case(
    query: ConversationQueryPort = Depends(get_conversation_query),
) -> GetConversationUseCase:
    return GetConversationUseCase(query)
