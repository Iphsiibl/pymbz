"""JSON 工具：安全解析 LLM 输出。

需求书 :784 规定「LLM 输出不符合 JSON → 重试一次，仍失败则该题丢弃并记录日志」。
解析逻辑集中在这里，各领域不要自己写 json.loads + try/except。
"""

from __future__ import annotations

import json
import re
from typing import Any

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)
# 围栏块整体提取（含前后夹带的说明文字场景），惰性匹配第一个块
_FENCED_BLOCK = re.compile(r"```(?:json)?\s*\n?(.*?)\n?\s*```", re.DOTALL | re.IGNORECASE)


class JsonParseError(ValueError):
    """LLM 输出无法解析为 JSON。"""


def strip_code_fence(text: str) -> str:
    """去掉 LLM 常带的 ```json 包裹。"""
    return _FENCE.sub("", text).strip()


def loads(text: str) -> Any:
    """解析 JSON，失败抛 JsonParseError（调用方负责重试与丢弃）。

    真实模型的两类常见夹带都能处理：
    1. ```json 围栏本身（strip_code_fence 处理）；
    2. 围栏后追加说明文字——实测 GLM 会附「（注：…）」之类尾巴，
       导致 json.loads 报 Extra data；此时回退提取第一个围栏块内原文再解析。
    """
    stripped = strip_code_fence(text)
    try:
        return json.loads(stripped)
    except (json.JSONDecodeError, TypeError) as first_error:
        if isinstance(text, str):
            match = _FENCED_BLOCK.search(text)
            if match:
                try:
                    return json.loads(match.group(1).strip())
                except (json.JSONDecodeError, TypeError):
                    pass
        raise JsonParseError(f"无法解析为 JSON: {first_error}") from first_error


def dumps(value: Any) -> str:
    """统一序列化：中文不转义、紧凑分隔符。"""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
