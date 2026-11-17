"""Tạo/xác thực JWT và băm mật khẩu.

JWT chứa `user_id`, `tenant_id`, `role`, `iat`, `exp` (docs/api-contract.md).
`role` là chuỗi tự do — không ràng buộc với danh sách cố định ở đây.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from src.config import Settings, get_settings
from src.core.errors import Unauthenticated

_REQUIRED_CLAIMS = ("exp", "iat", "user_id", "tenant_id", "role")
_hasher = PasswordHasher()


@dataclass(frozen=True)
class TokenClaims:
    user_id: str
    tenant_id: str
    role: str


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """True nếu khớp; mọi lỗi xác minh (sai mật khẩu, hash hỏng) đều trả False."""
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


@lru_cache
def dummy_password_hash() -> str:
    """Hash giả để vẫn tốn thời gian băm khi email không tồn tại (chống dò email qua độ trễ)."""
    return hash_password("not-a-real-password")


def create_access_token(
    *,
    user_id: str,
    tenant_id: str,
    role: str,
    settings: Settings | None = None,
    now: datetime | None = None,
) -> str:
    s = settings or get_settings()
    issued = now or datetime.now(UTC)
    payload = {
        "user_id": user_id,
        "tenant_id": tenant_id,
        "role": role,
        "iat": issued,
        "exp": issued + timedelta(minutes=s.jwt_expire_minutes),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_access_token(token: str, settings: Settings | None = None) -> TokenClaims:
    """Giải mã và kiểm tra chữ ký/hạn. Mọi lỗi ném `Unauthenticated` (401)."""
    s = settings or get_settings()
    try:
        # algorithms cố định từ cấu hình, không tin header `alg` của token
        data = jwt.decode(
            token, s.jwt_secret, algorithms=[s.jwt_algorithm], options={"require": list(_REQUIRED_CLAIMS)}
        )
    except jwt.ExpiredSignatureError as exc:
        raise Unauthenticated("Token đã hết hạn") from exc
    except jwt.InvalidTokenError as exc:
        raise Unauthenticated("Token không hợp lệ") from exc
    values = [data.get(k) for k in ("user_id", "tenant_id", "role")]
    if not all(isinstance(v, str) and v for v in values):
        raise Unauthenticated("Token không hợp lệ")
    return TokenClaims(*values)
