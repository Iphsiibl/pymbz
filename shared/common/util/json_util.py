"""JSON 工具：安全解析 LLM 输出。

需求书 :784 规定「LLM 输出不符合 JSON → 重试一次，仍失败则该题丢弃并记录日志」。
解析逻辑集中在这里，各领域不要自己写 json.loads + try/except。
"""

from __future__ import annotations

import json
import re
from typing import Any

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


class JsonParseError(ValueError):
    """LLM 输出无法解析为 JSON。"""


def strip_code_fence(text: str) -> str:
    """去掉 LLM 常带的 ```json 包裹。"""
    return _FENCE.sub("", text).strip()


def loads(text: str) -> Any:
    """解析 JSON，失败抛 JsonParseError（调用方负责重试与丢弃）。"""
    try:
        return json.loads(strip_code_fence(text))
    except (json.JSONDecodeError, TypeError) as exc:
        raise JsonParseError(f"无法解析为 JSON: {exc}") from exc


def dumps(value: Any) -> str:
    """统一序列化：中文不转义、紧凑分隔符。"""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
