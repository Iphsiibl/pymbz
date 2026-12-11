"""线程安全的轻量状态指纹缓存（用于真实 LLM 接入后降低延迟与 Token 消耗）。

缓存键由学生当前学情状态指纹构成（如正确/总题数、最近作答时间、未看视频列表），
只要学生有新练习或看完新视频，指纹立刻变化并自动触发重新诊断。
"""

from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from threading import Lock
from typing import Generic, TypeVar

T = TypeVar("T")


class FingerprintCache(Generic[T]):
    """基于 LRU + TTL 的线程安全内存缓存。"""

    def __init__(
        self,
        *,
        maxsize: int = 256,
        ttl_seconds: float = 600.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._maxsize = max(1, maxsize)
        self._ttl_seconds = ttl_seconds
        self._clock = clock
        self._lock = Lock()
        self._store: OrderedDict[Hashable, tuple[float, T]] = OrderedDict()

    def get(self, key: Hashable) -> T | None:
        now = self._clock()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if now >= expires_at:
                del self._store[key]
                return None
            self._store.move_to_end(key)
            return value

    def set(self, key: Hashable, value: T) -> None:
        expires_at = self._clock() + self._ttl_seconds
        with self._lock:
            self._store[key] = (expires_at, value)
            self._store.move_to_end(key)
            while len(self._store) > self._maxsize:
                self._store.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


__all__ = ["FingerprintCache"]
