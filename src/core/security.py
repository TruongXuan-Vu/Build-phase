"""Tạo/xác thực JWT và băm mật khẩu.

JWT chứa `user_id`, `tenant_id`, `role`, `iat`, `exp` (docs/api-contract.md).
`role` là chuỗi tự do — không ràng buộc với danh sách cố định ở đây.

Hai loại token, cùng khóa ký, phân biệt bằng claim `typ`:
- access (không có `typ`): gửi trong header Authorization, sống `JWT_EXPIRE_MINUTES`.
- refresh (`typ: "refresh"`): chỉ nằm trong cookie httpOnly, chỉ dùng ở POST /auth/refresh để lấy access token mới.
  Có thêm `sst` (lúc đăng nhập) để giới hạn tổng thời gian một phiên. Token loại này KHÔNG dùng làm Bearer được và
  ngược lại. Không lưu ở server: đăng xuất là xóa cookie; chưa có danh sách thu hồi.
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


_REFRESH = "refresh"


@dataclass(frozen=True)
class TokenClaims:
    user_id: str
    tenant_id: str
    role: str


@dataclass(frozen=True)
class RefreshClaims:
    user_id: str
    tenant_id: str
    role: str
    session_started: datetime  # lúc đăng nhập bằng mật khẩu; giữ nguyên qua các lần làm mới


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
    if data.get("typ") is not None:  # token làm mới (cookie) không được dùng làm Bearer
        raise Unauthenticated("Token không hợp lệ")
    values = [data.get(k) for k in ("user_id", "tenant_id", "role")]
    if not all(isinstance(v, str) and v for v in values):
        raise Unauthenticated("Token không hợp lệ")
    return TokenClaims(*values)


def refresh_lifetime(session_started: datetime, settings: Settings | None = None, now: datetime | None = None) -> timedelta:
    """Thời gian còn lại của một token làm mới cấp lúc `now`: REFRESH_EXPIRE_HOURS, nhưng không vượt quá mốc
    REFRESH_MAX_DAYS kể từ lúc đăng nhập. Không dương = phiên đã quá hạn tổng, phải đăng nhập lại."""
    s = settings or get_settings()
    issued = now or datetime.now(UTC)
    hard_stop = session_started + timedelta(days=s.refresh_max_days)
    return min(timedelta(hours=s.refresh_expire_hours), hard_stop - issued)


def create_refresh_token(
    *,
    user_id: str,
    tenant_id: str,
    role: str,
    session_started: datetime | None = None,
    settings: Settings | None = None,
    now: datetime | None = None,
) -> str:
    """Token làm mới cho cookie httpOnly. `session_started` trống = phiên mới bắt đầu bây giờ."""
    s = settings or get_settings()
    issued = now or datetime.now(UTC)
    started = session_started or issued
    payload = {
        "typ": _REFRESH,
        "user_id": user_id,
        "tenant_id": tenant_id,
        "role": role,
        "sst": int(started.timestamp()),
        "iat": issued,
        "exp": issued + refresh_lifetime(started, s, issued),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_refresh_token(token: str, settings: Settings | None = None, now: datetime | None = None) -> RefreshClaims:
    """Giải mã token làm mới; mọi lỗi (hết hạn, sai chữ ký, sai loại, quá hạn tổng của phiên) ném `Unauthenticated`."""
    s = settings or get_settings()
    try:
        data = jwt.decode(
            token, s.jwt_secret, algorithms=[s.jwt_algorithm], options={"require": [*_REQUIRED_CLAIMS, "typ", "sst"]}
        )
    except jwt.InvalidTokenError as exc:  # gồm cả hết hạn
        raise Unauthenticated("Phiên đăng nhập đã hết hạn") from exc
    values = [data.get(k) for k in ("user_id", "tenant_id", "role")]
    sst = data.get("sst")
    if data.get("typ") != _REFRESH or not all(isinstance(v, str) and v for v in values) or not isinstance(sst, int):
        raise Unauthenticated("Phiên đăng nhập đã hết hạn")
    started = datetime.fromtimestamp(sst, UTC)
    if refresh_lifetime(started, s, now) <= timedelta(0):
        raise Unauthenticated("Phiên đăng nhập đã hết hạn")
    return RefreshClaims(*values, session_started=started)
