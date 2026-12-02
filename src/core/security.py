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
    session_started: datetime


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
    s = settings or get_settings()
    try:
        data = jwt.decode(
            token, s.jwt_secret, algorithms=[s.jwt_algorithm], options={"require": list(_REQUIRED_CLAIMS)}
        )
    except jwt.ExpiredSignatureError as exc:
        raise Unauthenticated("Token đã hết hạn") from exc
    except jwt.InvalidTokenError as exc:
        raise Unauthenticated("Token không hợp lệ") from exc
    if data.get("typ") is not None:
        raise Unauthenticated("Token không hợp lệ")
    values = [data.get(k) for k in ("user_id", "tenant_id", "role")]
    if not all(isinstance(v, str) and v for v in values):
        raise Unauthenticated("Token không hợp lệ")
    return TokenClaims(*values)


def refresh_lifetime(session_started: datetime, settings: Settings | None = None, now: datetime | None = None) -> timedelta:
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
    s = settings or get_settings()
    try:
        data = jwt.decode(
            token, s.jwt_secret, algorithms=[s.jwt_algorithm], options={"require": [*_REQUIRED_CLAIMS, "typ", "sst"]}
        )
    except jwt.InvalidTokenError as exc:
        raise Unauthenticated("Phiên đăng nhập đã hết hạn") from exc
    values = [data.get(k) for k in ("user_id", "tenant_id", "role")]
    sst = data.get("sst")
    if data.get("typ") != _REFRESH or not all(isinstance(v, str) and v for v in values) or not isinstance(sst, int):
        raise Unauthenticated("Phiên đăng nhập đã hết hạn")
    started = datetime.fromtimestamp(sst, UTC)
    if refresh_lifetime(started, s, now) <= timedelta(0):
        raise Unauthenticated("Phiên đăng nhập đã hết hạn")
    return RefreshClaims(*values, session_started=started)
