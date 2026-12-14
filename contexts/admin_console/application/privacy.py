"""管理端展示策略。

历史版本对留言、消息、溯源里的手机号做掩码（§12.3）。
按演示期要求，管理端需完整展示联系方式，故 `redact()` 改为透传：
保留函数与调用点不变，仅为去掉脱敏，便于日后一处恢复。
"""

from __future__ import annotations

from typing import Any


def redact(value: Any) -> Any:
    """透传：管理端完整展示原始值（含手机号等联系方式）。"""
    return value
