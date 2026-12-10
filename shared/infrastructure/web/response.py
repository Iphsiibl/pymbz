"""统一响应封装。

决策 D-04：所有响应统一 {code, message, data}；需求书 §15.1 的示例是 data 内部结构。
interface 层的路由函数一律 `return ok(...)`，不要直接返回裸 dict。
"""

from __future__ import annotations

from typing import Any

from shared.common.exception.codes import ErrorCode


def ok(data: Any = None, message: str = "ok") -> dict[str, Any]:
    """成功响应。"""
    return {"code": int(ErrorCode.OK), "message": message, "data": data}


def fail(code: ErrorCode, message: str, data: Any = None) -> dict[str, Any]:
    """失败响应（一般由 api/handlers.py 调用，路由里不要手动构造）。"""
    return {"code": int(code), "message": message, "data": data}
