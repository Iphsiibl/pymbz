"""日期工具：统一时区口径。

口径（组长拍板，见 docs/契约/数据模型.md）：
- 数据库里所有 datetime 字段存 **naive UTC**；
- 任何"按中国自然日"的判断（每日出题限额 FR-040 :656）必须先 to_cn() 再取 date()。

**例外（决策 D-19）**：`student` 表（学员账号）的时间字段按需求方要求存
**中国本地时间（naive，UTC+8）**，读写用 `cn_now_naive()` / `iso_cn_naive()`，
不要与其它表的 naive UTC 口径混用。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

CN_TZ = timezone(timedelta(hours=8), name="UTC+8")


def utc_now_naive() -> datetime:
    """当前 UTC 时间（naive），用于写库。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_cn(value: datetime) -> datetime:
    """naive UTC -> 带时区的北京时间。已是带时区则直接换算。"""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(CN_TZ)


def cn_now_naive() -> datetime:
    """当前**中国本地时间**（naive，UTC+8）。

    只给 `student` 表用（决策 D-19：学员账号时间字段按中国时区落库）。
    其它表仍用 `utc_now_naive()`。
    """
    return datetime.now(CN_TZ).replace(tzinfo=None)


def iso_cn_naive(value: datetime | None) -> str | None:
    """naive 中国本地时间 -> 带 `+08:00` 的 ISO8601。

    与 `iso()` 的区别：不做 UTC -> 北京时间的换算，只补时区偏移，
    因为库里存的就是中国本地时间（决策 D-19）。
    """
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=CN_TZ)
    return value.astimezone(CN_TZ).isoformat(timespec="seconds")


def today_cn(now: datetime | None = None) -> date:
    """中国时区自然日（每日限额的边界，FR-040 :656）。"""
    return to_cn(now or utc_now_naive()).date()


def iso(value: datetime | None) -> str | None:
    """接口输出用的 ISO8601 字符串；None 原样返回。"""
    return value.isoformat(timespec="seconds") if value else None
