"""观看进度 → 出题 / 考试资格的口径（2026-12-14 组长决定）。

业务规则：**视频没看到 80% 就不给对应章节出题和考试**。

判定看的是播放位置（`student_video_progress.last_position_seconds`），
看完（`completed_at` 非空）按 100% 计；视频时长未知时只认「看完」。

口径放在 domain 层：学情分析、章节考试、自主练习三处共用同一把尺子，
前端只消费接口给出的 `watchedPercent` / `examReady`，不再各算一套。
"""

from __future__ import annotations

from contexts.platform.domain.models import VideoProgress

# 出题 / 考试的观看门槛（百分比）
EXAM_WATCH_THRESHOLD = 80


def watched_percent(progress: VideoProgress | None, duration_seconds: int) -> int:
    """观看进度百分比（0~100）。

    - 没有观看记录 → 0；
    - 已看完（`completed_at` 非空）→ 100；
    - 时长未知（<= 0）→ 0（只知道看过，但算不出比例）；
    - 其余按播放位置 / 时长 四舍五入，并夹到 0~100。
    """
    if progress is None:
        return 0
    if progress.completed:
        return 100
    if progress.position_seconds is None or duration_seconds <= 0:
        return 0
    ratio = progress.position_seconds / duration_seconds
    return max(0, min(100, round(ratio * 100)))


def is_exam_ready(progress: VideoProgress | None, duration_seconds: int) -> bool:
    """是否达到出题 / 考试门槛（观看 ≥ 80%）。

    百分比**四舍五入后**再比较：界面显示「80%」就必须能考，
    否则用户看到 80% 却被拦下会自相矛盾。
    """
    return watched_percent(progress, duration_seconds) >= EXAM_WATCH_THRESHOLD


__all__ = ["EXAM_WATCH_THRESHOLD", "is_exam_ready", "watched_percent"]
