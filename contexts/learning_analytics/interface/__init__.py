"""interface 层：REST 入口。

包含 routes.py（路由）、schemas.py（Pydantic 请求/响应）、dependencies.py（依赖注入）。
路由函数一律 `return ok(...)`（决策 D-04），不写 try/except（统一由 api/handlers.py 处理）。
"""
