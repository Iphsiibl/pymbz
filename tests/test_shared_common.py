"""shared.common：枚举、工具函数、异常。"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from shared.common.enums import (
    LeadFollowStatus,
    MessageRole,
    MessageSource,
    PracticeStatus,
    QuestionStatus,
    QuestionType,
    SessionType,
)
from shared.common.exception import AppError, ConflictError, ErrorCode, ValidationError
from shared.common.util import date_util, json_util, string_util


def test_question_type_values_match_contract() -> None:
    """决策 D-05：全链路只有这一套题型枚举。"""
    assert {m.value for m in QuestionType} == {"indefinite", "essay", "code", "scenario"}


def test_other_enums_are_stable() -> None:
    assert {m.value for m in SessionType} == {"practice", "chapter_exam"}
    assert {m.value for m in PracticeStatus} == {"in_progress", "submitted"}
    assert {m.value for m in QuestionStatus} == {"active", "deprecated"}
    assert {m.value for m in MessageRole} == {"user", "assistant"}
    assert {m.value for m in MessageSource} == {"sales", "teaching"}
    assert LeadFollowStatus.NEW.value == "new"


def test_normalize_text_collapses_blank_lines() -> None:
    assert string_util.normalize_text("a   b\n\n\n\nc　d") == "a b\n\nc d"


def test_count_chars_ignores_code_blocks_and_marks() -> None:
    text = "# 标题\n\n讲解文字\n\n```python\n" + "x = 1\n" * 40 + "```\n"
    assert string_util.count_chars(text) == len("标题讲解文字")


def test_has_long_code_block_threshold() -> None:
    short = "```python\n" + "x = 1\n" * 14 + "```"
    long = "```python\n" + "x = 1\n" * 15 + "```"
    assert string_util.has_long_code_block(short) is False
    assert string_util.has_long_code_block(long) is True


def test_mask_phone() -> None:
    assert string_util.mask_phone("13812345678") == "138****5678"
    assert string_util.mask_phone("138-1234-5678") == "138****5678"
    assert string_util.mask_phone("123") == "***"


def test_json_util_strips_code_fence() -> None:
    assert json_util.loads('```json\n{"a": 1}\n```') == {"a": 1}


def test_json_util_parses_prose_after_fence() -> None:
    """审查报告 S1：实测 GLM 会在闭合围栏后追加「（注：…）」，loads 必须拦住。"""
    raw = '```json\n{"a": 1}\n```\n（注：这是按您的要求修改后的 JSON 内容。事实上，中国的首都是北京。）'
    assert json_util.loads(raw) == {"a": 1}


def test_json_util_parses_prose_around_fence() -> None:
    """围栏前后都夹说明文字时，回退提取第一个围栏块内原文。"""
    raw = '好的，结果如下：\n```json\n{"answer": "上海"}\n```\n以上。'
    assert json_util.loads(raw) == {"answer": "上海"}


def test_json_util_raises_on_invalid() -> None:
    with pytest.raises(json_util.JsonParseError):
        json_util.loads("这不是 JSON")


def test_json_util_dumps_keeps_chinese() -> None:
    assert json_util.dumps({"题": "选项"}) == '{"题":"选项"}'


def test_today_cn_uses_utc_plus_8_boundary() -> None:
    """FR-040 :656 每日限额按中国时区自然日，UTC 16:00 之后已是次日。"""
    utc_evening = datetime(2026, 12, 9, 16, 30, tzinfo=timezone.utc)
    assert date_util.today_cn(utc_evening).isoformat() == "2026-12-10"
    utc_morning = datetime(2026, 12, 9, 15, 59, tzinfo=timezone.utc)
    assert date_util.today_cn(utc_morning).isoformat() == "2026-12-09"


def test_utc_now_naive_is_naive() -> None:
    assert date_util.utc_now_naive().tzinfo is None


def test_iso_returns_none_for_none() -> None:
    assert date_util.iso(None) is None
    assert date_util.iso(datetime(2026, 12, 9, 10, 0, 0)) == "2026-12-09T10:00:00"


def test_app_error_defaults_and_override() -> None:
    err = AppError()
    assert err.code is ErrorCode.INTERNAL_ERROR
    assert err.http_status == 500

    custom = ValidationError("字段缺失", code=ErrorCode.PRACTICE_VIDEO_CONTENT_MISSING)
    assert custom.code is ErrorCode.PRACTICE_VIDEO_CONTENT_MISSING
    assert custom.message == "字段缺失"


def test_conflict_error_status() -> None:
    assert ConflictError().http_status == 409


def test_to_cn_treats_naive_as_beijing_time() -> None:
    """2026-12-12 起 naive 即北京时间：to_cn 只补时区，不再 +8 位移。"""
    assert date_util.to_cn(datetime(2026, 12, 12, 10, 30)).isoformat() == "2026-12-12T10:30:00+08:00"
    aware = datetime(2026, 12, 12, 10, 30, tzinfo=timezone.utc)
    assert date_util.to_cn(aware).isoformat() == "2026-12-12T18:30:00+08:00"


def test_now_cn_naive_matches_beijing_wall_clock() -> None:
    now = date_util.now_cn_naive()
    expected = date_util.to_cn(datetime.now(timezone.utc)).replace(tzinfo=None)

    assert now.tzinfo is None
    assert abs((expected - now).total_seconds()) < 5
