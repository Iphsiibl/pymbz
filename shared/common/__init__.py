"""shared.common：零外部依赖的通用工具。

准入标准见需求书 §6.5.3（:255-257）：无业务语义、真实多方使用、接口稳定。
本包不得 import shared.infrastructure、contexts、api 中的任何模块。
"""
