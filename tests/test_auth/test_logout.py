"""Đăng xuất kết thúc phiên đăng nhập ở server: mọi token của phiên đó, kể cả bản bị chép, không dùng được nữa."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.api.auth import REFRESH_COOKIE
from src.config import get_settings
from src.db import models
from src.db.models import User
from tests.test_auth.conftest import PASSWORD

API = "/api/v1"
APP = {"X-Requested-With": "p069-web"}


@pytest.fixture
def call(http, real_app):
    """Gọi bằng đúng cookie và token đưa vào, không có kho cookie: mỗi lời gọi là một máy khác nhau."""

    async def _call(method, path, *, cookie=None, access=None, json=None):
        headers = dict(APP)
        if cookie:
            headers["Cookie"] = f"{REFRESH_COOKIE}={cookie}"
        if access:
            headers["Authorization"] = f"Bearer {access}"
        async with http(real_app) as c:
            return await c.request(method, f"{API}{path}", headers=headers, json=json)

    return _call


def _tokens(response) -> tuple[str, str]:
    assert response.status_code == 200, response.text
    return response.cookies[REFRESH_COOKIE], response.json()["access_token"]


@pytest.fixture
def login(call):
    async def _login(email="gv@t1.vn"):
        return _tokens(await call("POST", "/auth/login", json={"email": email, "password": PASSWORD}))

    return _login


def _reissue(token: str, **changes) -> str:
    s = get_settings()
    payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm], options={"verify_exp": False})
    payload = {k: v for k, v in (payload | changes).items() if v is not None}
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


async def test_logout_refuses_every_refresh_token_of_the_session(call, login):
    first, _ = await login()
    second, _ = _tokens(await call("POST", "/auth/refresh", cookie=first))
    assert (await call("POST", "/auth/logout", cookie=second)).status_code == 204
    for copied in (first, second):
        r = await call("POST", "/auth/refresh", cookie=copied)
        assert r.status_code == 401 and REFRESH_COOKIE not in r.cookies


async def test_logout_with_an_older_cookie_also_ends_the_tokens_issued_after_it(call, login):
    first, _ = await login()
    second, _ = _tokens(await call("POST", "/auth/refresh", cookie=first))
    await call("POST", "/auth/logout", cookie=first)
    assert (await call("POST", "/auth/refresh", cookie=second)).status_code == 401


async def test_logout_with_an_expired_cookie_still_ends_a_session_someone_else_kept_alive(call, login):
    mine, _ = await login()
    theirs, _ = _tokens(await call("POST", "/auth/refresh", cookie=mine))
    expired = _reissue(mine, exp=int((datetime.now(UTC) - timedelta(minutes=1)).timestamp()))
    assert (await call("POST", "/auth/refresh", cookie=expired)).status_code == 401
    await call("POST", "/auth/logout", cookie=expired)
    assert (await call("POST", "/auth/refresh", cookie=theirs)).status_code == 401


async def test_logout_refuses_the_access_token_so_it_cannot_open_a_new_session(call, login):
    cookie, access = await login()
    assert (await call("GET", "/me", access=access)).status_code == 200
    await call("POST", "/auth/logout", cookie=cookie)
    assert (await call("GET", "/me", access=access)).status_code == 401
    switched = await call("POST", "/auth/switch-role", access=access, json={"role": "teacher"})
    assert switched.status_code == 401 and REFRESH_COOKIE not in switched.cookies


async def test_switching_role_stays_in_the_session_even_without_the_cookie(call, login, engine):
    with Session(engine) as s:
        s.get(User, "u-teacher").extra_roles = ["dept_head"]
        s.commit()
    before, access = await login()
    after, new_access = _tokens(await call("POST", "/auth/switch-role", access=access, json={"role": "dept_head"}))
    refreshed = await call("POST", "/auth/refresh", cookie=after)
    assert refreshed.status_code == 200 and refreshed.json()["user"]["role"] == "dept_head"
    await call("POST", "/auth/logout", cookie=before)
    assert (await call("POST", "/auth/refresh", cookie=after)).status_code == 401
    assert (await call("GET", "/me", access=new_access)).status_code == 401


async def test_logout_leaves_other_sessions_of_the_same_user_alone(call, login):
    laptop, _ = await login()
    phone, phone_access = await login()
    await call("POST", "/auth/logout", cookie=laptop)
    assert (await call("GET", "/me", access=phone_access)).status_code == 200
    assert (await call("POST", "/auth/refresh", cookie=phone)).status_code == 200


async def test_two_tabs_refreshing_with_the_same_cookie_both_stay_signed_in(call, login):
    shared, _ = await login()
    tab_a, _ = _tokens(await call("POST", "/auth/refresh", cookie=shared))
    tab_b, _ = _tokens(await call("POST", "/auth/refresh", cookie=shared))
    for cookie in (tab_a, tab_b):
        assert (await call("POST", "/auth/refresh", cookie=cookie)).status_code == 200


async def test_logging_out_twice_or_with_a_broken_cookie_is_204(call, login):
    cookie, _ = await login()
    for sent in (cookie, cookie, "khong-phai-token", None):
        assert (await call("POST", "/auth/logout", cookie=sent)).status_code == 204
    assert (await call("POST", "/auth/refresh", cookie=cookie)).status_code == 401


async def test_tokens_issued_before_sessions_had_an_id_must_sign_in_again(call, login):
    cookie, access = await login()
    assert (await call("POST", "/auth/refresh", cookie=_reissue(cookie, sid=None))).status_code == 401
    assert (await call("GET", "/me", access=_reissue(access, sid=None))).status_code == 401


async def test_revocations_are_dropped_once_the_session_could_not_be_used_anyway(call, login, engine):
    stale = datetime.now(UTC) - timedelta(minutes=1)
    with Session(engine) as s:
        s.add_all([models.RevokedLogin(id=f"cu-{i}", expires_at=stale) for i in range(3)])
        s.commit()
    kept, _ = await login()
    await call("POST", "/auth/logout", cookie=kept)
    last, _ = await login()
    await call("POST", "/auth/logout", cookie=last)
    with Session(engine) as s:
        assert s.scalar(select(func.count()).select_from(models.RevokedLogin)) == 2
    assert (await call("POST", "/auth/refresh", cookie=kept)).status_code == 401


async def test_no_token_outlives_the_session_hard_stop(call, login):
    """Dòng thu hồi bị dọn ở hạn tổng của phiên, nên mọi token của phiên, cả access token, phải hết hạn trước đó."""
    s = get_settings()
    started = int((datetime.now(UTC) - timedelta(days=s.refresh_max_days) + timedelta(minutes=5)).timestamp())
    cookie, access = await login()
    for issued in _tokens(await call("POST", "/auth/refresh", cookie=_reissue(cookie, sst=started))):
        claims = jwt.decode(issued, s.jwt_secret, algorithms=[s.jwt_algorithm])
        assert claims["exp"] <= started + s.refresh_max_days * 86400
    past = started - 3600
    assert (await call("GET", "/me", access=_reissue(access, sst=past))).status_code == 401
    assert (await call("POST", "/auth/refresh", cookie=_reissue(cookie, sst=past))).status_code == 401
