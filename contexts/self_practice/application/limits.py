"""每日次数限额（FR-040 / 决策 D-25）。"""

from __future__ import annotations

import os

from shared.common.enums import SessionType

#: 每日限额默认值（FR-040）：练习 2 次 / 考试 1 次。
#: 可用环境变量覆盖，便于开发联调期放宽；生产环境保持默认。
DEFAULT_PRACTICE_DAILY_LIMIT = 2
DEFAULT_EXAM_DAILY_LIMIT = 1


def daily_limit(session_type: SessionType | str) -> int:
    """读 `PRACTICE_DAILY_LIMIT` / `EXAM_DAILY_LIMIT`；非法或非正数回退默认值。"""
    if SessionType(session_type) == SessionType.PRACTICE:
        raw, default = os.getenv("PRACTICE_DAILY_LIMIT", ""), DEFAULT_PRACTICE_DAILY_LIMIT
    else:
        raw, default = os.getenv("EXAM_DAILY_LIMIT", ""), DEFAULT_EXAM_DAILY_LIMIT
    try:
        value = int(raw.strip()) if raw.strip() else default
    except ValueError:
        return default
    return value if value > 0 else default


__all__ = [
    "DEFAULT_EXAM_DAILY_LIMIT",
    "DEFAULT_PRACTICE_DAILY_LIMIT",
    "daily_limit",
]
