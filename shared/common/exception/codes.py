"""统一错误码。

响应体统一 {code, message, data}（决策 D-04）。code == 0 表示成功。
分段：1xxxx 通用 / 2xxxx 练习 / 3xxxx LLM / 4xxxx 学情 / 5xxxx 营销 / 6xxxx 助教。
新增错误码先在群里说，组长统一维护本文件，避免各领域各编各的。
"""

from __future__ import annotations

from enum import IntEnum


class ErrorCode(IntEnum):
    OK = 0

    # ---- 通用 ----
    INTERNAL_ERROR = 10000
    VALIDATION_ERROR = 10001
    NOT_FOUND = 10002
    CONFLICT = 10003

    # ---- 自主练习 / 章节考试 ----
    PRACTICE_DAILY_LIMIT_EXCEEDED = 20001
    PRACTICE_NOT_FOUND = 20002
    PRACTICE_ALREADY_SUBMITTED = 20003
    PRACTICE_VIDEO_CONTENT_MISSING = 20004
    PRACTICE_NO_EXAMABLE_CONTENT = 20005
    PRACTICE_QUESTION_NOT_FOUND = 20006
    PRACTICE_GENERATION_EMPTY = 20008

    # ---- LLM ----
    LLM_UNAVAILABLE = 30001
    LLM_INVALID_JSON = 30002
    LLM_TIMEOUT = 30003
    LLM_RATE_LIMITED = 30004

    # ---- 学情分析 ----
    STUDENT_NOT_FOUND = 40001

    # ---- 智能营销 ----
    SALES_COURSE_NOT_FOUND = 50001
    SALES_LEAD_INVALID = 50002

    # ---- 智能助教 ----
    TEACHING_NO_EVIDENCE = 60001

    # ---- 平台门户（学员端登录与鉴权，决策 D-19）----
    AUTH_INVALID_CREDENTIALS = 70001
    AUTH_TOKEN_REQUIRED = 70002
    AUTH_TOKEN_INVALID = 70003
    AUTH_STUDENT_MISMATCH = 70004
    AUTH_ACCOUNT_DISABLED = 70005

    # ---- 平台门户（自助购课，决策 D-20）----
    COURSE_NOT_FOUND = 70006
    PURCHASE_NOT_FOUND = 70007

    # ---- 平台门户（学员自助注册，决策 D-21）----
    AUTH_MOBILE_REGISTERED = 70008
    # ---- 平台门户（假视频观看进度，2026-12-14 组长批准）----
    VIDEO_NOT_FOUND = 70009
