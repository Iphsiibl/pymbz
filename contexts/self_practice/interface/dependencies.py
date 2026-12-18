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
from contexts.exam_paper_generation.infrastructure.sanitizer import LLMContentSanitizer
from contexts.self_practice.application.graph import PracticeGraph
from contexts.self_practice.application.sessions import PracticeSessionService
from contexts.self_practice.domain.repositories import PracticeRepository
from contexts.self_practice.infrastructure.practice_repository import SqlPracticeRepository
from shared.infrastructure.db.session import get_session
from shared.infrastructure.llm.factory import get_llm
from shared.infrastructure.llm.port import LLMPort

DEFAULT_CHECKPOINT_PATH = "data/mbz_checkpoint.db"

#: 按路径缓存的 SqliteSaver 连接（多请求 / 多 worker 共享同一文件）
_checkpointers: dict[str, Any] = {}


#: 单视频出题超时与批次截止的兜底说明：
#: 未配置时交给生成器自行推导（单视频 = 2 × `LLM_TIMEOUT`，批次 = 110s），
#: 配置后显式覆盖，便于联调期放宽。
def _positive_float_env(name: str) -> float | None:
    """读环境变量并解析为正数；未配置或非法返回 None（由调用方回退默认）。"""
    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if value > 0 else None


def _generate_timeout() -> float | None:
    """单视频出题超时（秒），读 `LLM_GENERATE_TIMEOUT`；未配置返回 None。"""
    return _positive_float_env("LLM_GENERATE_TIMEOUT")


def _batch_timeout() -> float | None:
    """整批出题截止时间（秒），读 `LLM_BATCH_TIMEOUT`；未配置返回 None。"""
    return _positive_float_env("LLM_BATCH_TIMEOUT")


def _sanitize_enabled() -> bool:
    """出题前是否先纠错规整课件，读 `LLM_SANITIZE_CONTENT`（默认开启）。

    关闭时用 `LLM_SANITIZE_CONTENT=0`，可省掉每个视频一次额外 LLM 调用。
    """
    raw = os.getenv("LLM_SANITIZE_CONTENT", "").strip().lower()
    return raw not in {"0", "false", "no", "off"}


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


def get_session_service(
    repository: PracticeRepository = Depends(get_repository),
) -> PracticeSessionService:
    """请求级会话服务：草稿与复用旧卷用例。"""
    return PracticeSessionService(repository)


def get_graph(
    repository: PracticeRepository = Depends(get_repository),
    llm: LLMPort = Depends(get_llm),
) -> PracticeGraph:
    """组装状态机：出题端口 + 批改端口 + 仓储 + checkpointer（+ 可选整改写）。"""
    generator = LLMQuestionGenerator(
        llm=llm,
        timeout=_generate_timeout(),
        batch_timeout=_batch_timeout(),
    )
    grader = LLMAnswerGrader(llm=llm)
    sanitizer = LLMContentSanitizer(llm=llm) if _sanitize_enabled() else None
    return PracticeGraph(
        repository=repository,
        generator=generator,
        grader=grader,
        checkpointer=_get_checkpointer(),
        sanitizer=sanitizer,
    )


__all__ = [
    "DEFAULT_CHECKPOINT_PATH",
    "get_graph",
    "get_repository",
    "get_session_service",
]
