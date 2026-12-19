"""全项目唯一的枚举定义处。

决策 D-05：题型枚举全链路统一为 indefinite / essay / code / scenario，
需求书 :928 的 multi_choice / short_answer / scenario / code_fill 旧枚举作废。
"""

from __future__ import annotations

from enum import StrEnum


class QuestionType(StrEnum):
    """题型（需求书 FR-013 :424、接口示例 :1007）。"""

    INDEFINITE = "indefinite"  # 不定项选择
    ESSAY = "essay"  # 论述题
    CODE = "code"  # 代码填空
    SCENARIO = "scenario"  # 场景分析题


class SessionType(StrEnum):
    """练习会话类型（需求书 :960、FR-039 :651）。"""

    PRACTICE = "practice"
    CHAPTER_EXAM = "chapter_exam"


class PracticeStatus(StrEnum):
    """练习会话状态（需求书 :964）。"""

    IN_PROGRESS = "in_progress"
    SUBMITTED = "submitted"


class GenerationStatus(StrEnum):
    """出题任务状态（决策 D-26）；旧会话该列为 NULL，读取时按 ready 处理。"""

    GENERATING = "generating"
    READY = "ready"
    FAILED = "failed"


class QuestionStatus(StrEnum):
    """题目状态（需求书 :932）。"""

    ACTIVE = "active"
    DEPRECATED = "deprecated"


class MessageRole(StrEnum):
    """会话消息角色（需求书 :974）。"""

    USER = "user"
    ASSISTANT = "assistant"


class MessageSource(StrEnum):
    """会话来源（需求书 :976）。"""

    SALES = "sales"
    TEACHING = "teaching"


class LeadFollowStatus(StrEnum):
    """线索跟进状态（需求书 FR-028 :553-558）。"""

    NEW = "new"
    FOLLOWING = "following"
    CONVERTED = "converted"
    CLOSED = "closed"


class PurchaseStatus(StrEnum):
    """购课记录状态（决策 D-20：联调阶段自助购课）。

    退课是**软删除**：记录保留，状态翻成 `cancelled`；
    再次购课把同一条记录翻回 `active`，保证同一学生同一课程**不会出现两条有效记录**。
    """

    ACTIVE = "active"
    CANCELLED = "cancelled"
