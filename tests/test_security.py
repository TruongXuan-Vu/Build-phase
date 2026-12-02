from datetime import UTC, datetime, timedelta

import jwt
import pytest

from src.config import Settings
from src.core.errors import Unauthenticated
from src.core.security import (
    TokenClaims,
    create_access_token,
    decode_access_token,
    dummy_password_hash,
    hash_password,
    new_login,
    verify_password,
)


@pytest.fixture
def settings():
    return Settings(_env_file=None, jwt_secret="s" * 40, jwt_expire_minutes=30)


def _token(settings, role="teacher", now=None, login=None):
    return create_access_token(
        user_id="u1", tenant_id="t1", role=role, login=login or new_login(now), settings=settings, now=now
    )


def _payload(**changes):
    now = datetime.now(UTC)
    return {
        "user_id": "u1", "tenant_id": "t1", "role": "teacher", "sid": "s1", "sst": int(now.timestamp()),
        "iat": now, "exp": now + timedelta(hours=1), **changes,
    }  # fmt: skip


def test_token_roundtrip_has_contract_claims(settings):
    login = new_login()
    token = _token(settings, login=login)
    assert decode_access_token(token, settings) == TokenClaims("u1", "t1", "teacher", login)
    raw = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    assert {"user_id", "tenant_id", "role", "iat", "exp"} <= raw.keys()
    assert raw["exp"] - raw["iat"] == 30 * 60


def test_role_is_free_form_string(settings):
    assert decode_access_token(_token(settings, role="vai_tro_moi"), settings).role == "vai_tro_moi"


def test_expired_token_is_unauthenticated(settings):
    token = _token(settings, now=datetime.now(UTC) - timedelta(hours=2))
    with pytest.raises(Unauthenticated, match="hết hạn"):
        decode_access_token(token, settings)


def test_wrong_secret_is_unauthenticated(settings):
    other = Settings(_env_file=None, jwt_secret="o" * 40)
    with pytest.raises(Unauthenticated):
        decode_access_token(_token(other), settings)


def test_tampered_token_is_unauthenticated(settings):
    head, body, sig = _token(settings).split(".")
    with pytest.raises(Unauthenticated):
        decode_access_token(f"{head}.{body}x.{sig}", settings)


def test_garbage_token_is_unauthenticated(settings):
    with pytest.raises(Unauthenticated):
        decode_access_token("not-a-jwt", settings)


def test_alg_none_token_is_rejected(settings):
    forged = jwt.encode(_payload(role="admin"), key=None, algorithm="none")
    with pytest.raises(Unauthenticated):
        decode_access_token(forged, settings)


@pytest.mark.parametrize("missing", ["user_id", "tenant_id", "role", "sid", "sst", "exp", "iat"])
def test_token_missing_claim_is_rejected(settings, missing):
    payload = _payload()
    assert decode_access_token(jwt.encode(payload, settings.jwt_secret, algorithm="HS256"), settings).user_id == "u1"
    del payload[missing]
    token = jwt.encode(payload, settings.jwt_secret, algorithm="HS256")
    with pytest.raises(Unauthenticated):
        decode_access_token(token, settings)


def test_token_with_empty_claim_value_is_rejected(settings):
    token = jwt.encode(_payload(tenant_id=""), settings.jwt_secret, algorithm="HS256")
    with pytest.raises(Unauthenticated):
        decode_access_token(token, settings)


def test_password_hash_verifies_and_is_salted():
    h1, h2 = hash_password("mat-khau-1"), hash_password("mat-khau-1")
    assert h1 != h2
    assert "mat-khau-1" not in h1
    assert verify_password(h1, "mat-khau-1")
    assert not verify_password(h1, "sai")


def test_verify_password_with_invalid_hash_returns_false():
    assert verify_password("khong-phai-hash", "x") is False
    assert verify_password(dummy_password_hash(), "x") is False
