"""domain 层：纯业务规则与端口定义。

**不得** import application / infrastructure / interface / shared.infrastructure。
只能 import shared.common（零依赖工具）与本包内模块。
"""

from __future__ import annotations

from contexts.sales_assistant.domain.course_match import build_category_tree, filter_courses
from contexts.sales_assistant.domain.errors import SalesCourseNotFoundError, SalesLeadInvalidError
from contexts.sales_assistant.domain.intent import detect_intent, detect_intent_from_history
from contexts.sales_assistant.domain.lead import LeadDraft, build_lead
from contexts.sales_assistant.domain.ports import (
    ConversationRepositoryPort,
    CourseCatalogPort,
    DialogueMemoryPort,
    DialogueTurn,
    LeadRecord,
    LeadRepositoryPort,
    ReplyComposerPort,
    ReplyRequest,
    ReplyResult,
)
from contexts.sales_assistant.domain.value_objects import (
    LEVEL1_CATEGORIES,
    CategoryTree,
    Course,
    GuidanceAction,
    Intent,
    IntentKind,
)

__all__ = [
    "LEVEL1_CATEGORIES",
    "CategoryTree",
    "ConversationRepositoryPort",
    "Course",
    "CourseCatalogPort",
    "DialogueMemoryPort",
    "DialogueTurn",
    "GuidanceAction",
    "Intent",
    "IntentKind",
    "LeadDraft",
    "LeadRecord",
    "LeadRepositoryPort",
    "ReplyComposerPort",
    "ReplyRequest",
    "ReplyResult",
    "SalesCourseNotFoundError",
    "SalesLeadInvalidError",
    "build_category_tree",
    "build_lead",
    "detect_intent",
    "detect_intent_from_history",
    "filter_courses",
]
