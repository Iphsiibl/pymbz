"""shared.infrastructure.auth 的单测（决策 D-19，组长维护）。

覆盖：bcrypt 口令哈希、JWT 签发与解析、Bearer 头解析。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest

from shared.common.exception.exceptions import AuthTokenInvalidError
from shared.infrastructure.auth.config import secret_key
from shared.infrastructure.auth.dependencies import extract_bearer_token
from shared.infrastructure.auth.passwords import (
    DUMMY_PASSWORD_HASH,
    hash_password,
    verify_password,
)
from shared.infrastructure.auth.tokens import ALGORITHM, AuthClaims, JwtTokenService

# ------------------------------------------------------------------ 口令哈希


def test_hash_password_never_stores_plain_text() -> None:
    hashed = hash_password("stu123")

    assert hashed != "stu123"
    assert hashed.startswith("$2")
    assert "stu123" not in hashed


def test_hash_password_is_salted() -> None:
    """同一个口令两次哈希结果不同（随机 salt）。"""
    assert hash_password("stu123") != hash_password("stu123")


def test_verify_password_accepts_the_right_password() -> None:
    hashed = hash_password("stu123")

    assert verify_password("stu123", hashed) is True
    assert verify_password("stu124", hashed) is False


def test_verify_password_handles_broken_hash() -> None:
    assert verify_password("stu123", "") is False
    assert verify_password("stu123", "not-a-bcrypt-hash") is False


def test_verify_password_truncates_long_password() -> None:
    """bcrypt 只吃前 72 字节，超长口令不报错。"""
    hashed = hash_password("a" * 100)

    assert verify_password("a" * 100, hashed) is True


def test_dummy_hash_is_usable_for_timing_equalization() -> None:
    assert verify_password("whatever", DUMMY_PASSWORD_HASH) is False


# ------------------------------------------------------------------ 令牌


def test_issue_and_decode_roundtrip() -> None:
    service = JwtTokenService(secret="unit-test-secret-key-0123456789abcdef")

    token = service.issue(student_id="stu_1001", role="student", ttl_seconds=60)
    claims = service.decode(token)

    assert claims.student_id == "stu_1001"
    assert claims.role == "student"
    assert claims.expires_at is not None


def test_decode_rejects_tampered_token() -> None:
    service = JwtTokenService(secret="unit-test-secret-key-0123456789abcdef")
    token = service.issue(student_id="stu_1001", role="student", ttl_seconds=60)

    with pytest.raises(AuthTokenInvalidError):
        service.decode(token[:-2] + "xx")


def test_decode_rejects_expired_token() -> None:
    service = JwtTokenService(secret="unit-test-secret-key-0123456789abcdef")
    expired = jwt.encode(
        {
            "sub": "stu_1001",
            "studentId": "stu_1001",
            "role": "student",
            "exp": datetime.now(timezone.utc) - timedelta(seconds=1),
        },
        "unit-test-secret-key-0123456789abcdef",
        algorithm=ALGORITHM,
    )

    with pytest.raises(AuthTokenInvalidError):
        service.decode(expired)


def test_decode_rejects_token_without_student_id() -> None:
    service = JwtTokenService(secret="unit-test-secret-key-0123456789abcdef")
    payload = jwt.encode(
        {"role": "student"}, "unit-test-secret-key-0123456789abcdef", algorithm=ALGORITHM
    )

    with pytest.raises(AuthTokenInvalidError):
        service.decode(payload)


def test_issue_rejects_empty_student_id() -> None:
    service = JwtTokenService(secret="unit-test-secret-key-0123456789abcdef")

    with pytest.raises(ValueError):
        service.issue(student_id="", role="student", ttl_seconds=60)


def test_auth_claims_to_api_has_no_secret() -> None:
    claims = AuthClaims(student_id="stu_1001", role="student")

    assert claims.to_api() == {"studentId": "stu_1001", "role": "student"}


# ------------------------------------------------------------------ 签名密钥配置


def test_secret_key_without_env_is_ephemeral_and_stable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """未设置 AUTH_SECRET_KEY：回退进程内随机密钥——同一进程稳定、绝不等于任何写死的值。"""
    monkeypatch.delenv("AUTH_SECRET_KEY", raising=False)

    first = secret_key()
    second = secret_key()

    assert first
    assert first == second  # 同一进程内签发与验签必须用同一把
    # 已删除的旧开发默认密钥不能再出现在任何回退路径里
    assert first != "mbz-dev-secret-please-override-in-production"


def test_token_signed_with_any_fixed_secret_is_rejected_without_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """安全回归：未设置 AUTH_SECRET_KEY 时，任何写死字符串签发的令牌都必须被拒。"""
    monkeypatch.delenv("AUTH_SECRET_KEY", raising=False)
    leaked = jwt.encode(
        {
            "sub": "stu_1001",
            "studentId": "stu_1001",
            "role": "student",
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        },
        "mbz-dev-secret-please-override-in-production",  # 旧默认密钥（已从代码删除）
        algorithm=ALGORITHM,
    )

    with pytest.raises(AuthTokenInvalidError):
        JwtTokenService().decode(leaked)


def test_secret_key_uses_env_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    """设置了 AUTH_SECRET_KEY：直接使用它，签发的令牌用它可验签（重启后仍有效的前提）。"""
    monkeypatch.setenv("AUTH_SECRET_KEY", "env-provided-secret-key-0123456789abcdef")

    assert secret_key() == "env-provided-secret-key-0123456789abcdef"
    service = JwtTokenService()
    claims = service.decode(service.issue(student_id="stu_1001", ttl_seconds=60))
    assert claims.student_id == "stu_1001"


def test_compose_does_not_block_startup_without_auth_secret_key() -> None:
    """部署入口（2026-12-12 修订）：compose 不再因缺 AUTH_SECRET_KEY 拒绝启动，改为放行。"""
    compose = (Path(__file__).resolve().parents[1] / "docker-compose.yml").read_text(
        encoding="utf-8"
    )
    assert "AUTH_SECRET_KEY: ${AUTH_SECRET_KEY:?" not in compose
    assert "AUTH_SECRET_KEY: ${AUTH_SECRET_KEY:-}" in compose


def test_compose_persists_generated_secret_key_in_named_volume() -> None:
    """自动生成的密钥落在命名卷挂载的 /app/.auth（镜像内不存在的目录），重建后沿用。"""
    compose = (Path(__file__).resolve().parents[1] / "docker-compose.yml").read_text(
        encoding="utf-8"
    )
    assert "auth-secret:/app/.auth" in compose
    assert "  auth-secret:" in compose  # 顶层命名卷声明（跨容器重建持久）


def test_entrypoint_generates_and_persists_secret_key() -> None:
    """容器入口（2026-12-12 修订）：未设置时自动生成密钥并持久化，显式设置仍优先。"""
    script_path = Path(__file__).resolve().parents[1] / "scripts" / "docker-entrypoint.sh"
    script = script_path.read_text(encoding="utf-8")
    # 显式设置的变量仍然优先：先判断再生成
    assert 'if [ -z "${AUTH_SECRET_KEY}" ]' in script
    # 随机生成，绝不写死默认值（token_hex(32) = 256 位密钥）
    assert "secrets.token_hex(32)" in script
    # 持久化路径与复用：有文件读文件，没文件写盘
    assert "AUTH_SECRET_KEY_FILE:-/app/.auth/secret_key" in script
    assert 'AUTH_SECRET_KEY="$(cat "${KEY_FILE}")"' in script
    assert 'printf' in script and '> "${KEY_FILE}"' in script
    # 密钥值不回显进日志
    assert 'echo "${AUTH_SECRET_KEY}"' not in script
    assert "echo $AUTH_SECRET_KEY" not in script


# ------------------------------------------------------------------ Bearer 头


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("Bearer abc", "abc"),
        ("bearer abc", "abc"),
        ("  Bearer   abc  ", "abc"),
        ("abc", "abc"),
        ("", ""),
        (None, ""),
    ],
)
def test_extract_bearer_token(header: str | None, expected: str) -> None:
    assert extract_bearer_token(header) == expected
