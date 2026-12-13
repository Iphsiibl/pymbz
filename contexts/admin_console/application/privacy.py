"""对留言、消息和溯源等自由文本做展示脱敏。"""

from __future__ import annotations

import re
from typing import Any

from shared.common.util.string_util import mask_phone

# 允许多空格、不规则分组和全角连字符，避免截取长数字串中的课程 ID。
_SEP = r"[\s\-－–—·]*"
_MOBILE = re.compile(rf"(?<!\d)(?:\+?86{_SEP})?(1{_SEP}[3-9](?:{_SEP}\d){{9}})(?!\d)")


# 仅业务方生成的完整 UUIDv4 可用作管理操作的原始主键，不豁免任意会话编号。
_RECORD_ID = re.compile(r"(?:lead|q)_[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}")


def redact(value: Any) -> Any:
    if isinstance(value, str):
        return _MOBILE.sub(lambda m: mask_phone(m.group(1)), value)
    if isinstance(value, int) and (number := _MOBILE.fullmatch(str(value))):
        return mask_phone(number.group(1))
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, dict):
        return {
            k: v if k == "id" and isinstance(v, str) and _RECORD_ID.fullmatch(v) else redact(v)
            for k, v in value.items()
        }
    return value
