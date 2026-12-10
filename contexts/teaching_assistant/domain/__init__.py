"""domain 层：纯业务规则与端口定义。

**不得** import application / infrastructure / interface / shared.infrastructure。
只能 import shared.common（零依赖工具）与本包内模块。
"""
