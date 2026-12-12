"""日期工具：统一时区口径。

口径（2026-12-12 起：存北京时间，替代原 naive UTC）：
- 数据库里所有 datetime 字段存 **naive 北京时间**；
- 对外输出用 `to_cn()` 补 `+08:00`（不再做 +8 位移）；
- 任何"按中国自然日"的判断（每日出题限额 FR-040 :656）直接用 `today_cn()`。

学员账号（`student` 表，决策 D-19：时间字段按中国时区 UTC+8 落库）与全局口径
一致，读写用 `cn_now_naive()` / `iso_cn_naive()`（等价 `now_cn_naive()`）。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

CN_TZ = timezone(timedelta(hours=8), name="UTC+8")


def now_cn_naive() -> datetime:
    """当前北京时间（naive），用于写库。"""
    return datetime.now(CN_TZ).replace(tzinfo=None)


def utc_now_naive() -> datetime:
    """历史名称，保留兼容：语义已改为「北京时间（naive）」，等价于 `now_cn_naive()`。

    新代码请用 `now_cn_naive()`；不要再按 UTC 理解本函数。
    """
    return now_cn_naive()


def to_cn(value: datetime) -> datetime:
    """库里的 naive 时间已是北京时间 -> 直接补时区；带时区则换算到 +08:00。"""
    if value.tzinfo is None:
        return value.replace(tzinfo=CN_TZ)
    return value.astimezone(CN_TZ)


def cn_now_naive() -> datetime:
    """当前**中国本地时间**（naive，UTC+8）。

    为 `student` 表读写保留（决策 D-19），语义与 `now_cn_naive()` 相同
    （全库已统一存北京时间）。
    """
    return now_cn_naive()


def iso_cn_naive(value: datetime | None) -> str | None:
    """naive 北京时间 -> 带 `+08:00` 的 ISO8601（决策 D-19，student 表用）。"""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=CN_TZ)
    return value.astimezone(CN_TZ).isoformat(timespec="seconds")


def today_cn(now: datetime | None = None) -> date:
    """中国时区自然日（每日限额的边界，FR-040 :656）。"""
    return to_cn(now or now_cn_naive()).date()


def iso(value: datetime | None) -> str | None:
    """接口输出用的 ISO8601 字符串；None 原样返回。"""
    return value.isoformat(timespec="seconds") if value else None
