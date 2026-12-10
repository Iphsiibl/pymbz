"""日志与可观测性（需求书 §6.5.1 :235、FR-035 :605-611）。

v1.0 只做结构化日志；token 统计与追踪在接入真实 LLM 后再补。
"""

from __future__ import annotations

import logging
import os
import sys

_CONFIGURED = False


def configure_logging(level: str | None = None) -> None:
    """幂等配置根 logger。应用启动时调一次（api/main.py 已调用）。"""
    global _CONFIGURED
    if _CONFIGURED:
        return
    logging.basicConfig(
        level=level or os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        stream=sys.stdout,
    )
    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
