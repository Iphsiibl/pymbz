"""业务上下文（需求书 §6.5.1 :237-243）。

每个领域一个包，内部四层：interface -> application -> domain <- infrastructure。
上下文之间禁止直接依赖，跨上下文通过端口交互（需求书 :214、:246-252）。
"""

from __future__ import annotations
