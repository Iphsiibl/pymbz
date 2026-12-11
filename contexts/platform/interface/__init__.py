"""interface 层：REST 路由与请求模型。

路由层不写 try/except，异常统一由 api/handlers.py 转成 `{code, message, data}`。
"""

from __future__ import annotations

from contexts.platform.interface.routes import auth_router, catalog_router

__all__ = ["auth_router", "catalog_router"]
