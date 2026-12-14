"""Redis 版会话记忆（`MemoryPort` 实现）。

为什么需要：`InMemoryMemory` 是进程内字典——重启即丢、多 worker 各存一份，
同一 conversationId 落到不同进程就会"忘了刚才说的"。

设计要点：
1. **端口不变**：仍是 `append / history / clear` 三个同步方法，上层零改动；
2. **有界**：每条会话只留最近 `max_messages` 条（默认 40 = 20 轮），并设 TTL，
   避免 Redis 被无限增长的会话撑爆；
3. **失败可降级**：`FallbackMemory` 在主存储异常时熔断到进程内 deque，
   记忆是旁路，不能因为它挂掉让对话 500；
4. **不硬依赖**：`redis` 客户端只在 `build_memory()` 里延迟 import，
   没装/没配 `REDIS_URL` 时行为与改造前完全一致。
"""

from __future__ import annotations

import json
import logging
import os
import time
from collections import deque
from collections.abc import Callable, Sequence
from typing import Any

from shared.infrastructure.memory.in_memory import InMemoryMemory
from shared.infrastructure.memory.port import MemoryMessage, MemoryPort

logger = logging.getLogger(__name__)

DEFAULT_KEY_PREFIX = "mbz:mem:"
DEFAULT_MAX_MESSAGES = 40
DEFAULT_TTL_SECONDS = 7200  # 2 小时：一次咨询会话的自然生命周期
DEFAULT_TIMEOUT_SECONDS = 1.0
# 熔断窗口：主存储报错后这段时间内直接走兜底，避免每个请求都等一次超时
DEFAULT_FAULT_WINDOW_SECONDS = 30.0


def _env_int(name: str, default: int) -> int:
    """读正整数环境变量；空值/非法值一律回默认，不让配置错误拖垮启动。"""
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        logger.warning("%s=%r 不是整数，已回退默认值 %s", name, raw, default)
        return default
    return value if value > 0 else default


def _env_float(name: str, default: float) -> float:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        logger.warning("%s=%r 不是数字，已回退默认值 %s", name, raw, default)
        return default
    return value if value > 0 else default


def _decode(raw: Any) -> MemoryMessage | None:
    """单条消息解码：脏数据跳过而不是整段报错。

    Redis 里的历史可能被其它版本/脚本写坏，一条坏数据不该让整个会话读不出来。
    """
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="replace")
    if not isinstance(raw, str):
        return None
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    role, content = data.get("r"), data.get("c")
    if not isinstance(role, str) or not isinstance(content, str):
        return None
    return MemoryMessage(role=role, content=content)


class RedisMemory:
    """`MemoryPort` 的 Redis 实现：会话 = 一个 list，元素是 JSON 消息。

    数据形态（便于运维直接 `LRANGE` 排查）：
    `mbz:mem:<sessionId>` → `["{\"r\":\"user\",\"c\":\"想学前端\"}", ...]`
    """

    __slots__ = ("_client", "_key_prefix", "_max_messages", "_ttl_seconds")

    def __init__(
        self,
        client: Any,
        *,
        key_prefix: str = DEFAULT_KEY_PREFIX,
        max_messages: int = DEFAULT_MAX_MESSAGES,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
    ) -> None:
        if client is None:
            raise ValueError("RedisMemory 需要注入 redis 客户端")
        self._client = client
        self._key_prefix = key_prefix
        self._max_messages = max(2, max_messages)
        self._ttl_seconds = max(1, ttl_seconds)

    def _key(self, session_id: str) -> str:
        return f"{self._key_prefix}{session_id}"

    def append(self, session_id: str, role: str, content: str) -> None:
        """追加消息 → 裁剪到最近 N 条 → 续期 TTL，三件事一次 pipeline 发完。"""
        key = self._key(session_id)
        payload = json.dumps({"r": role, "c": content}, ensure_ascii=False)
        pipe = self._client.pipeline(transaction=False)
        pipe.rpush(key, payload)
        pipe.ltrim(key, -self._max_messages, -1)
        pipe.expire(key, self._ttl_seconds)
        pipe.execute()

    def history(self, session_id: str) -> list[MemoryMessage]:
        """按写入顺序返回（RPUSH 追加、LRANGE 正序读取，天然同序）。"""
        raw_items: Sequence[Any] = self._client.lrange(self._key(session_id), 0, -1) or []
        messages = [message for item in raw_items if (message := _decode(item)) is not None]
        if len(messages) != len(raw_items):
            logger.warning(
                "会话 %s 有 %d 条消息无法解析，已跳过",
                session_id,
                len(raw_items) - len(messages),
            )
        return messages

    def clear(self, session_id: str) -> None:
        self._client.delete(self._key(session_id))

    def ping(self) -> bool:
        """启动自检用：返回是否真的连得上。"""
        try:
            return bool(self._client.ping())
        except Exception:  # noqa: BLE001 - 自检只回答"通不通"
            return False


class FallbackMemory:
    """主存储优先、异常熔断到进程内兜底（有界 deque）。

    熔断语义：主存储抛错后 `fault_window` 秒内不再尝试，直接读/写兜底。
    这样 Redis 整个挂掉时，只有第一个请求承担一次超时，其余请求不受影响。
    熔断期写入的消息留在兜底里，恢复后不会回灌——记忆是尽力而为，
    丢几轮上下文远好过让对话接口 500。
    """

    __slots__ = (
        "_primary",
        "_backup",
        "_max_messages",
        "_fault_window",
        "_clock",
        "_fault_until",
        "_warned",
    )

    def __init__(
        self,
        primary: MemoryPort,
        *,
        max_messages: int = DEFAULT_MAX_MESSAGES,
        fault_window: float = DEFAULT_FAULT_WINDOW_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._primary = primary
        self._backup: dict[str, deque[MemoryMessage]] = {}
        self._max_messages = max(2, max_messages)
        self._fault_window = max(0.0, fault_window)
        self._clock = clock
        self._fault_until = 0.0
        self._warned = False

    @property
    def degraded(self) -> bool:
        """当前是否处于熔断（供健康检查/测试断言）。"""
        return self._clock() < self._fault_until

    def _trip(self, action: str, exc: Exception) -> None:
        self._fault_until = self._clock() + self._fault_window
        if not self._warned:
            logger.warning(
                "会话记忆主存储 %s 失败，%ss 内降级为进程内记忆：%s",
                action,
                self._fault_window,
                exc,
            )
            self._warned = True

    def _recover(self) -> None:
        if self._warned and not self.degraded:
            logger.info("会话记忆主存储已恢复")
            self._warned = False

    def _backup_log(self, session_id: str) -> deque[MemoryMessage]:
        queue = self._backup.get(session_id)
        if queue is None:
            queue = deque(maxlen=self._max_messages)
            self._backup[session_id] = queue
        return queue

    def append(self, session_id: str, role: str, content: str) -> None:
        if not self.degraded:
            try:
                self._primary.append(session_id, role, content)
                self._recover()
                return
            except Exception as exc:  # noqa: BLE001 - 记忆是旁路，失败即降级
                self._trip("append", exc)
        self._backup_log(session_id).append(MemoryMessage(role=role, content=content))

    def history(self, session_id: str) -> list[MemoryMessage]:
        if not self.degraded:
            try:
                messages = self._primary.history(session_id)
                self._recover()
                return messages
            except Exception as exc:  # noqa: BLE001
                self._trip("history", exc)
        return list(self._backup_log(session_id))

    def clear(self, session_id: str) -> None:
        """两边都清：主存储失败也要清掉兜底，否则会读到本该删掉的上下文。"""
        self._backup.pop(session_id, None)
        if self.degraded:
            return
        try:
            self._primary.clear(session_id)
        except Exception as exc:  # noqa: BLE001
            self._trip("clear", exc)


def build_memory(
    url: str | None = None,
    *,
    client: Any | None = None,
    max_messages: int | None = None,
    ttl_seconds: int | None = None,
    fault_window: float | None = None,
) -> MemoryPort:
    """按配置组装记忆实现。

    - 未配置 `REDIS_URL`（或装了 redis 却连不上）→ 直接返回 `InMemoryMemory`，
      与改造前行为一致，本地开发/CI 不需要额外服务；
    - 配置了 → `FallbackMemory(RedisMemory(...))`，保留熔断兜底；
    - 显式传 `client` 时跳过建连（测试与自定义连接池用）。
    """
    target = (url if url is not None else os.getenv("REDIS_URL") or "").strip()
    if not target and client is None:
        return InMemoryMemory()

    created = client is None
    if created:
        try:
            from redis import Redis  # 延迟 import：没装客户端时不阻塞应用启动
        except ImportError:
            logger.warning("已配置 REDIS_URL 但未安装 redis 客户端，会话记忆退回进程内")
            return InMemoryMemory()

        timeout = _env_float("MEMORY_REDIS_TIMEOUT", DEFAULT_TIMEOUT_SECONDS)
        client = Redis.from_url(
            target,
            decode_responses=True,
            socket_timeout=timeout,
            socket_connect_timeout=timeout,
            health_check_interval=30,
        )

    max_messages = max_messages or _env_int("MEMORY_MAX_MESSAGES", DEFAULT_MAX_MESSAGES)
    ttl_seconds = ttl_seconds or _env_int("MEMORY_TTL_SECONDS", DEFAULT_TTL_SECONDS)
    storage = RedisMemory(
        client,
        max_messages=max_messages,
        ttl_seconds=ttl_seconds,
    )
    window = (
        fault_window
        if fault_window is not None
        else _env_float("MEMORY_FAULT_WINDOW", DEFAULT_FAULT_WINDOW_SECONDS)
    )
    fallback = FallbackMemory(
        storage,
        max_messages=max_messages,
        fault_window=window,
    )
    if created and not storage.ping():
        # 连不上不阻断启动：首次请求会再试一次并熔断降级，这里只留一条可排查的告警
        logger.warning("REDIS_URL 已配置但当前连不上，会话记忆将降级为进程内")
    return fallback


__all__ = [
    "DEFAULT_FAULT_WINDOW_SECONDS",
    "DEFAULT_KEY_PREFIX",
    "DEFAULT_MAX_MESSAGES",
    "DEFAULT_TTL_SECONDS",
    "FallbackMemory",
    "RedisMemory",
    "build_memory",
]
