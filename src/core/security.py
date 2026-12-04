from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from src.config import Settings, get_settings
from src.core.errors import Unauthenticated

_REQUIRED_CLAIMS = ("exp", "iat", "user_id", "tenant_id", "role", "sid", "sst")
_hasher = PasswordHasher()
# Bỏ các chữ dễ đọc nhầm khi chép tay (0/O, 1/l/I)
_PASSWORD_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


_REFRESH = "refresh"


@dataclass(frozen=True)
class LoginSession:
    id: str
    started: datetime
    password_version: int = 0


@dataclass(frozen=True)
class TokenClaims:
    user_id: str
    tenant_id: str
    role: str
    login: LoginSession


def new_login(now: datetime | None = None, *, password_version: int = 0) -> LoginSession:
    return LoginSession(uuid4().hex, (now or datetime.now(UTC)).replace(microsecond=0), password_version)


def login_hard_stop(login: LoginSession, settings: Settings | None = None) -> datetime:
    return login.started + timedelta(days=(settings or get_settings()).refresh_max_days)


def new_password() -> str:
    return "".join(secrets.choice(_PASSWORD_ALPHABET) for _ in range(12))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


@lru_cache
def dummy_password_hash() -> str:
    return hash_password("not-a-real-password")


def create_access_token(
    *,
    user_id: str,
    tenant_id: str,
    role: str,
    login: LoginSession,
    settings: Settings | None = None,
    now: datetime | None = None,
) -> str:
    s = settings or get_settings()
    issued = now or datetime.now(UTC)
    payload = {
        "user_id": user_id,
        "tenant_id": tenant_id,
        "role": role,
        "sid": login.id,
        "sst": int(login.started.timestamp()),
        "pv": login.password_version,
        "iat": issued,
        "exp": min(issued + timedelta(minutes=s.jwt_expire_minutes), login_hard_stop(login, s)),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def _decode(
    token: str, typ: str | None, settings: Settings | None, now: datetime | None = None, *, verify_exp: bool = True
) -> TokenClaims:
    s = settings or get_settings()
    data = jwt.decode(
        token,
        s.jwt_secret,
        algorithms=[s.jwt_algorithm],
        options={"require": list(_REQUIRED_CLAIMS), "verify_exp": verify_exp},
    )
    names = [data[k] for k in ("user_id", "tenant_id", "role", "sid")]
    numbers = [data["sst"], data.get("pv", 0)]
    if (
        data.get("typ") != typ
        or not all(isinstance(v, str) and v for v in names)
        or not all(isinstance(v, int) for v in numbers)
    ):
        raise jwt.InvalidTokenError
    login = LoginSession(data["sid"], datetime.fromtimestamp(numbers[0], UTC), numbers[1])
    if login_hard_stop(login, s) <= (now or datetime.now(UTC)):
        raise jwt.ExpiredSignatureError
    return TokenClaims(data["user_id"], data["tenant_id"], data["role"], login)


def decode_access_token(token: str, settings: Settings | None = None) -> TokenClaims:
    try:
        return _decode(token, None, settings)
    except jwt.ExpiredSignatureError as exc:
        raise Unauthenticated("Token đã hết hạn") from exc
    except jwt.InvalidTokenError as exc:
        raise Unauthenticated("Token không hợp lệ") from exc


def refresh_lifetime(login: LoginSession, settings: Settings | None = None, now: datetime | None = None) -> timedelta:
    s = settings or get_settings()
    issued = now or datetime.now(UTC)
    return min(timedelta(hours=s.refresh_expire_hours), login_hard_stop(login, s) - issued)


def create_refresh_token(
    *,
    user_id: str,
    tenant_id: str,
    role: str,
    login: LoginSession,
    settings: Settings | None = None,
    now: datetime | None = None,
) -> str:
    s = settings or get_settings()
    issued = now or datetime.now(UTC)
    payload = {
        "typ": _REFRESH,
        "user_id": user_id,
        "tenant_id": tenant_id,
        "role": role,
        "sid": login.id,
        "sst": int(login.started.timestamp()),
        "pv": login.password_version,
        "iat": issued,
        "exp": issued + refresh_lifetime(login, s, issued),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_refresh_token(
    token: str, settings: Settings | None = None, now: datetime | None = None, *, allow_expired: bool = False
) -> TokenClaims:
    """`allow_expired` chỉ bỏ qua hạn của riêng token, không bỏ qua hạn tổng của phiên."""
    try:
        return _decode(token, _REFRESH, settings, now, verify_exp=not allow_expired)
    except jwt.InvalidTokenError as exc:
        raise Unauthenticated("Phiên đăng nhập đã hết hạn") from exc
