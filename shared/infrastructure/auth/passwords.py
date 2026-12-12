"""口令哈希（bcrypt）。

决策 D-19：学员账号由本系统自管，密码**只存 bcrypt 哈希**，库里不存明文。

bcrypt 只处理前 72 字节，超长口令按 bcrypt 的传统做法截断（不报错）。
"""

from __future__ import annotations

import bcrypt

# bcrypt 的最大输入长度（字节）
_MAX_PASSWORD_BYTES = 72

# 一个**不对应任何账号**的固定哈希：账号不存在时也跑一次校验，
# 让"账号不存在"与"口令错误"的耗时接近，避免用响应时间探测账号是否存在。
DUMMY_PASSWORD_HASH = "$2b$12$S5sdCELjZEClBN4Psa9OreDs16YEhc22x/Fcu/Ypg5slMke0ialSO"

__all__ = ["DUMMY_PASSWORD_HASH", "hash_password", "verify_password"]


def _encode(password: str) -> bytes:
    """口令 -> UTF-8 字节（超过 72 字节截断，兼容 bcrypt 限制）。"""
    return password.encode("utf-8")[:_MAX_PASSWORD_BYTES]


def hash_password(password: str) -> str:
    """生成 bcrypt 哈希（自带随机 salt）。"""
    return bcrypt.hashpw(_encode(password), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """校验口令与哈希是否匹配。

    哈希为空 / 格式非法时返回 `False`，**不抛异常**——登录失败路径统一按
    "账号或密码不正确"处理，不泄露账号是否存在。
    """
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(_encode(password), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False
