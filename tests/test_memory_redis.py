"""会话记忆端口的两套实现：Redis 版与熔断降级。

不依赖真实 Redis：FakeRedis 只实现本适配器用到的 5 条命令，
这样单测跑的命令序列本身就是对「用了哪些命令」的断言。
"""

from __future__ import annotations

import json

import pytest

from shared.infrastructure.memory import (
    FallbackMemory,
    InMemoryMemory,
    MemoryPort,
    RedisMemory,
    build_memory,
)


class FakePipeline:
    """延迟执行：记录命令，execute 时一次性落到 FakeRedis。"""

    def __init__(self, server: FakeRedis) -> None:
        self._server = server
        self._ops: list[tuple] = []

    def rpush(self, key: str, value: str) -> FakePipeline:
        self._ops.append(("rpush", key, value))
        return self

    def ltrim(self, key: str, start: int, stop: int) -> FakePipeline:
        self._ops.append(("ltrim", key, start, stop))
        return self

    def expire(self, key: str, seconds: int) -> FakePipeline:
        self._ops.append(("expire", key, seconds))
        return self

    def execute(self) -> list:
        for op in self._ops:
            name, key, *rest = op
            if name == "rpush":
                self._server.data.setdefault(key, []).append(rest[0])
            elif name == "ltrim":
                self._server.trim(key, rest[0], rest[1])
            elif name == "expire":
                self._server.ttl[key] = rest[0]
        self._ops.clear()
        return []


class FakeRedis:
    """够用的 Redis 替身：只支持 list + ttl + delete + ping。"""

    def __init__(self) -> None:
        self.data: dict[str, list[str]] = {}
        self.ttl: dict[str, int] = {}
        self.commands: list[str] = []

    def pipeline(self, transaction: bool = True) -> FakePipeline:
        assert transaction is False, "会话记忆用非事务 pipeline，减少一次往返"
        return FakePipeline(self)

    def rpush(self, key: str, value: str) -> int:
        self.commands.append("rpush")
        self.data.setdefault(key, []).append(value)
        return len(self.data[key])

    def trim(self, key: str, start: int, stop: int) -> None:
        items = self.data.get(key, [])
        self.data[key] = items[start:] if stop == -1 else items[start : stop + 1]

    def lrange(self, key: str, start: int, stop: int) -> list[str]:
        items = self.data.get(key, [])
        return list(items[start:] if stop == -1 else items[start : stop + 1])

    def delete(self, key: str) -> int:
        self.commands.append("delete")
        self.ttl.pop(key, None)
        return 1 if self.data.pop(key, None) is not None else 0

    def ping(self) -> bool:
        return True


# ------------------------------------------------------------------ RedisMemory


def test_redis_memory_roundtrip_keeps_order() -> None:
    memory = RedisMemory(FakeRedis())
    memory.append("c1", "user", "想学前端")
    memory.append("c1", "assistant", "前端有这些课")
    memory.append("c1", "user", "多少钱")

    history = memory.history("c1")
    assert [(m.role, m.content) for m in history] == [
        ("user", "想学前端"),
        ("assistant", "前端有这些课"),
        ("user", "多少钱"),
    ]


def test_redis_memory_isolated_by_session() -> None:
    memory = RedisMemory(FakeRedis())
    memory.append("c1", "user", "A")
    memory.append("c2", "user", "B")
    assert [m.content for m in memory.history("c1")] == ["A"]
    assert [m.content for m in memory.history("c2")] == ["B"]
    assert memory.history("c3") == []


def test_redis_memory_trims_to_max_messages() -> None:
    """只留最近 N 条：老消息被 LTRIM 掉，防止单会话无限增长。"""
    memory = RedisMemory(FakeRedis(), max_messages=4)
    for i in range(10):
        memory.append("c1", "user", f"m{i}")
    assert [m.content for m in memory.history("c1")] == ["m6", "m7", "m8", "m9"]


def test_redis_memory_sets_ttl_on_every_append() -> None:
    """每次写都续期，活跃会话不会被中途过期。"""
    server = FakeRedis()
    memory = RedisMemory(server, ttl_seconds=600)
    memory.append("c1", "user", "hi")
    assert server.ttl["mbz:mem:c1"] == 600


def test_redis_memory_escapes_json_special_chars() -> None:
    """中文、换行、引号都要原样往返，不能靠分隔符拼字符串。"""
    content = '我说的是"大模型应用开发岗"\n不是底层算法'
    memory = RedisMemory(FakeRedis())
    memory.append("c1", "user", content)
    assert memory.history("c1")[0].content == content


def test_redis_memory_skips_corrupted_entries() -> None:
    server = FakeRedis()
    server.data["mbz:mem:c1"] = [
        json.dumps({"r": "user", "c": "正常"}),
        "不是 JSON",
        json.dumps({"r": "user"}),  # 缺 content
        json.dumps(["user", "数组也不认"]),
        json.dumps({"r": "assistant", "c": "也正常"}),
    ]
    history = RedisMemory(server).history("c1")
    assert [m.content for m in history] == ["正常", "也正常"]


def test_redis_memory_reads_bytes_values() -> None:
    """decode_responses 没开（或自定义连接池）时拿到的是 bytes，也要能读。"""
    server = FakeRedis()
    payload = json.dumps({"r": "user", "c": "字节"}, ensure_ascii=False).encode()
    server.data["mbz:mem:c1"] = [payload]
    assert RedisMemory(server).history("c1")[0].content == "字节"


def test_redis_memory_clear_removes_key() -> None:
    server = FakeRedis()
    memory = RedisMemory(server)
    memory.append("c1", "user", "hi")
    memory.clear("c1")
    assert memory.history("c1") == []
    assert server.commands[-1] == "delete"


def test_redis_memory_satisfies_port() -> None:
    assert isinstance(RedisMemory(FakeRedis()), MemoryPort)


def test_redis_memory_requires_client() -> None:
    with pytest.raises(ValueError):
        RedisMemory(None)  # type: ignore[arg-type]


def test_redis_memory_ping_reports_failure() -> None:
    class Broken(FakeRedis):
        def ping(self) -> bool:
            raise ConnectionError("down")

    assert RedisMemory(Broken()).ping() is False


# ------------------------------------------------------------------ FallbackMemory


class BrokenMemory:
    """主存储替身：按需失败，记录调用次数。"""

    def __init__(self, *, fail: bool = True) -> None:
        self.fail = fail
        self.calls: list[str] = []

    def append(self, session_id: str, role: str, content: str) -> None:
        self.calls.append("append")
        if self.fail:
            raise ConnectionError("redis down")

    def history(self, session_id: str):  # noqa: ANN201 - 测试替身
        self.calls.append("history")
        if self.fail:
            raise ConnectionError("redis down")
        return []

    def clear(self, session_id: str) -> None:
        self.calls.append("clear")
        if self.fail:
            raise ConnectionError("redis down")


def test_fallback_writes_to_backup_when_primary_fails() -> None:
    primary = BrokenMemory()
    memory = FallbackMemory(primary, fault_window=30.0)
    memory.append("c1", "user", "想学前端")

    assert memory.degraded is True
    # 主存储挂了，但对话上下文没丢：兜底仍能读回
    assert [m.content for m in memory.history("c1")] == ["想学前端"]
    # 读也不再打主存储（熔断内）
    assert primary.calls == ["append"]


def test_fallback_stops_retrying_within_fault_window() -> None:
    now = [0.0]
    primary = BrokenMemory()
    memory = FallbackMemory(primary, fault_window=30.0, clock=lambda: now[0])

    for i in range(5):
        memory.append("c1", "user", f"m{i}")
    assert primary.calls == ["append"]  # 只第一次尝试，其余直接兜底

    now[0] = 31.0
    memory.append("c1", "user", "恢复后")
    assert primary.calls == ["append", "append"]


def test_fallback_recovers_after_primary_heals() -> None:
    now = [0.0]
    primary = BrokenMemory()
    memory = FallbackMemory(primary, fault_window=10.0, clock=lambda: now[0])
    memory.append("c1", "user", "挂了")
    assert memory.degraded is True

    primary.fail = False
    now[0] = 11.0
    memory.append("c1", "user", "好了")
    assert memory.degraded is False
    assert primary.calls == ["append", "append"]


def test_fallback_reads_primary_when_healthy() -> None:
    server = FakeRedis()
    memory = FallbackMemory(RedisMemory(server))
    memory.append("c1", "user", "hi")

    # 换一个实例读，确认数据真在主存储而不是进程内兜底
    assert [m.content for m in FallbackMemory(RedisMemory(server)).history("c1")] == ["hi"]


def test_fallback_clear_clears_backup_even_when_primary_fails() -> None:
    """降级期残留必须清掉，否则重启会话后会读到本该删掉的上下文。"""
    primary = BrokenMemory()
    memory = FallbackMemory(primary, fault_window=30.0)
    memory.append("c1", "user", "旧上下文")

    memory.clear("c1")
    assert memory.history("c1") == []


def test_fallback_backup_is_bounded() -> None:
    """兜底是 deque(maxlen)：长时间降级也不会把进程内存撑爆。"""
    memory = FallbackMemory(BrokenMemory(), max_messages=4, fault_window=60.0)
    for i in range(10):
        memory.append("c1", "user", f"m{i}")
    assert [m.content for m in memory.history("c1")] == ["m6", "m7", "m8", "m9"]


# ------------------------------------------------------------------ build_memory


def test_build_memory_defaults_to_in_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    """没配 REDIS_URL：与改造前完全一致，本地开发/CI 不需要 Redis。"""
    monkeypatch.delenv("REDIS_URL", raising=False)
    assert isinstance(build_memory(), InMemoryMemory)


def test_build_memory_uses_injected_client() -> None:
    memory = build_memory(client=FakeRedis(), max_messages=4, ttl_seconds=60)
    assert isinstance(memory, FallbackMemory)
    memory.append("c1", "user", "hi")
    assert [m.content for m in memory.history("c1")] == ["hi"]


def test_build_memory_ignores_blank_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REDIS_URL", "   ")
    assert isinstance(build_memory(), InMemoryMemory)


def test_build_memory_reads_limits_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """配置项非法时回默认，不能让一个错字把服务起不来。"""
    monkeypatch.setenv("REDIS_URL", "")
    monkeypatch.setenv("MEMORY_MAX_MESSAGES", "abc")
    monkeypatch.setenv("MEMORY_TTL_SECONDS", "-5")
    memory = build_memory(client=FakeRedis())
    for i in range(50):
        memory.append("c1", "user", f"m{i}")
    assert len(memory.history("c1")) == 40  # 回默认 40，而不是 0 或负数
