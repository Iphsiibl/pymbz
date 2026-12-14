"""依赖装配（N-03）：把端口实现注入状态机。

这是**唯一**允许 import 生产者 infrastructure 的位置：application 只定义端口，
由本模块把 `LLMQuestionGenerator` / `LLMAnswerGrader` / `SqlPracticeRepository`
注入 `PracticeGraph`。`.importlinter` 已对这两个 import 放行（只放行本模块）。

checkpointer 用 SqliteSaver（方案 B）：连接按进程缓存，指向同一 SQLite 文件，
支持多 worker 共享；WAL 由 `setup()` 建表，明文路径在 data/ 下（已 gitignore）。
"""

from __future__ import annotations

import os
import sqlite3
from typing import Any

from fastapi import Depends
from sqlalchemy.orm import Session

from contexts.exam_grading.infrastructure.grader import LLMAnswerGrader
from contexts.exam_paper_generation.infrastructure.generator import LLMQuestionGenerator
from contexts.self_practice.application.graph import PracticeGraph
from contexts.self_practice.domain.repositories import PracticeRepository
from contexts.self_practice.infrastructure.practice_repository import SqlPracticeRepository
from shared.infrastructure.db.session import get_session
from shared.infrastructure.llm.factory import get_llm
from shared.infrastructure.llm.port import LLMPort

DEFAULT_CHECKPOINT_PATH = "data/mbz_checkpoint.db"

#: 单视频出题总超时（秒）。必须大于 `LLM_TIMEOUT`（适配器单次 HTTP 超时），
#: 因为 `complete_json` 内部还会重试一次；默认 120s 覆盖「单视频出多题」的场景。
DEFAULT_GENERATE_TIMEOUT = 120.0

_checkpointers: dict[str, Any] = {}


def _generate_timeout() -> float:
    """读 `LLM_GENERATE_TIMEOUT`；非法或非正数回退默认值。"""
    raw = os.getenv("LLM_GENERATE_TIMEOUT", "").strip()
    if not raw:
        return DEFAULT_GENERATE_TIMEOUT
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_GENERATE_TIMEOUT
    return value if value > 0 else DEFAULT_GENERATE_TIMEOUT


def _get_checkpointer(path: str | None = None) -> Any:
    """按路径缓存 SqliteSaver 连接（多请求 / 多 worker 共享同一文件）。"""
    from langgraph.checkpoint.sqlite import SqliteSaver

    resolved = path or os.getenv("MBZ_CHECKPOINT_DB", DEFAULT_CHECKPOINT_PATH)
    if resolved not in _checkpointers:
        if resolved.startswith("sqlite:///"):
            resolved = resolved[len("sqlite:///") :]
        # 全新克隆没有 data/（已 gitignore），不建目录会让 sqlite3.connect 失败
        directory = os.path.dirname(resolved)
        if directory:
            os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(resolved, check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        saver = SqliteSaver(conn)
        saver.setup()
        _checkpointers[resolved] = saver
    return _checkpointers[resolved]


def get_repository(session: Session = Depends(get_session)) -> PracticeRepository:
    """请求级仓储：绑定该请求的 SQLAlchemy session。"""
    return SqlPracticeRepository(session=session)


def get_graph(
    repository: PracticeRepository = Depends(get_repository),
    llm: LLMPort = Depends(get_llm),
) -> PracticeGraph:
    """组装状态机：出题端口 + 批改端口 + 仓储 + checkpointer。"""
    generator = LLMQuestionGenerator(llm=llm, timeout=_generate_timeout())
    grader = LLMAnswerGrader(llm=llm)
    return PracticeGraph(
        repository=repository,
        generator=generator,
        grader=grader,
        checkpointer=_get_checkpointer(),
    )


__all__ = ["DEFAULT_CHECKPOINT_PATH", "get_graph", "get_repository"]
