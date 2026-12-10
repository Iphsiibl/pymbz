"""智能出题（出题 Agent）。

负责人：组员 1
分工文档：docs/分组说明/01-组员1-练习闭环.md
需求依据：需求书 §6.1 :190；实现 self_practice.domain.ports.QuestionGenerationPort

**生产者上下文：只有 domain + infrastructure 两层，不暴露 REST API**（规划 :85）。
只允许依赖 shared 与 contexts.self_practice.domain.ports。
"""

from __future__ import annotations
