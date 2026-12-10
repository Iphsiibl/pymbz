"""application 层：用例编排。

只依赖 domain（含端口）与 shared.common；**不得** import infrastructure（依赖倒置）。
需要外部能力时依赖 domain 里定义的 Port，由 interface/dependencies.py 注入实现。
"""
