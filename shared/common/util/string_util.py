"""字符串工具。"""

from __future__ import annotations

import re
import unicodedata

_WHITESPACE = re.compile(r"[ \t　]+")
_BLANK_LINES = re.compile(r"\n{3,}")


def normalize_text(text: str) -> str:
    """统一空白与全角空格，压缩连续空行。"""
    text = unicodedata.normalize("NFKC", text)
    text = _WHITESPACE.sub(" ", text)
    return _BLANK_LINES.sub("\n\n", text).strip()


def count_chars(text: str) -> int:
    """统计"字数"，用于题量映射（需求书 FR-014 :428）。

    口径：去掉 Markdown 代码块与标记符号后的非空白字符数。
    出题上下文里代码块不计入"讲解字数"，避免代码多的章节题量虚高。
    """
    stripped = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    stripped = re.sub(r"[#*`>_~\-\[\]()!|]", "", stripped)
    return len(re.sub(r"\s+", "", stripped))


def has_long_code_block(text: str, min_lines: int = 15) -> bool:
    """是否存在行数 >= min_lines 的 ``` 代码块（需求书 FR-015 :432）。"""
    for block in re.findall(r"```[^\n]*\n(.*?)```", text, flags=re.DOTALL):
        if len([line for line in block.splitlines() if line.strip()]) >= min_lines:
            return True
    return False


# 中国大陆手机号：1 开头，第二位 3-9，共 11 位
CN_MOBILE_PATTERN = re.compile(r"^1[3-9]\d{9}$")


def is_valid_cn_mobile(mobile: str) -> bool:
    """是否为合法的中国大陆 11 位手机号（登录 / 注册共用同一口径）。"""
    return bool(CN_MOBILE_PATTERN.match((mobile or "").strip()))


def mask_phone(phone: str) -> str:
    """手机号脱敏（需求书 FR-028 :558、§12.3）。"""
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 7:
        return "*" * len(digits)
    return f"{digits[:3]}****{digits[-4:]}"
