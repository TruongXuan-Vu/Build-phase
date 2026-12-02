"""Giữ đăng nhập qua tải lại trang: cookie httpOnly chứa token làm mới, POST /auth/refresh và POST /auth/logout."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from src.api.auth import REFRESH_COOKIE, REFRESH_COOKIE_PATH
from src.config import get_settings
from src.core.errors import Unauthenticated
from src.core.security import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decode_refresh_token,
    new_login,
    refresh_lifetime,
)
from src.db.models import User
from tests.test_auth.conftest import PASSWORD

LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
SWITCH = "/api/v1/auth/switch-role"
APP = {"X-Requested-With": "p069-web"}


async def _login(c, email="gv@t1.vn"):
    r = await c.post(LOGIN, json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return r


def _cookie_attrs(response) -> dict[str, str]:
    """Thuộc tính của Set-Cookie đầu tiên, tên viết thường: {"path": "/api/v1/auth", "httponly": "", ...}."""
    parts = [p.strip() for p in response.headers["set-cookie"].split(";")]
    name, _, value = parts[0].partition("=")
    attrs = {"name": name, "value": value}
    for p in parts[1:]:
        k, _, v = p.partition("=")
        attrs[k.lower()] = v
    return attrs


async def test_login_sets_an_httponly_session_cookie_scoped_to_auth(http, real_app):
    async with http(real_app) as c:
        r = await _login(c)
    cookie = _cookie_attrs(r)
    assert cookie["name"] == REFRESH_COOKIE and cookie["path"] == REFRESH_COOKIE_PATH
    assert "httponly" in cookie and cookie["samesite"] == "lax"
    assert "secure" not in cookie  # dev/test chạy http; production tự bật (test bên dưới)
    assert "max-age" not in cookie and "expires" not in cookie  # cookie phiên: đóng trình duyệt là hết
    assert cookie["value"] not in r.text  # token làm mới không bao giờ nằm trong body
    claims = decode_refresh_token(cookie["value"])
    assert (claims.user_id, claims.tenant_id, claims.role) == ("u-teacher", "t1", "teacher")


async def test_refresh_gives_a_new_access_token_for_the_same_user_and_role(http, real_app):
    async with http(real_app) as c:
        await _login(c)
        r = await c.post(REFRESH, headers=APP)
    assert r.status_code == 200
    body = r.json()
    claims = decode_access_token(body["access_token"])
    assert (claims.user_id, claims.tenant_id, claims.role) == ("u-teacher", "t1", "teacher")
    assert body["user"]["id"] == "u-teacher" and body["user"]["role"] == "teacher"
    assert _cookie_attrs(r)["name"] == REFRESH_COOKIE  # cookie được thay bằng token mới (gia hạn)


async def test_refresh_without_a_cookie_is_401_and_without_the_app_header_is_403(http, real_app):
    async with http(real_app) as c:
        nothing = await c.post(REFRESH, headers=APP)
        await _login(c)
        forged = await c.post(REFRESH)  # có cookie nhưng thiếu header: kiểu gọi của một trang lạ
        other_site = await c.post(LOGOUT)
        still_ok = await c.post(REFRESH, headers=APP)
    assert nothing.status_code == 401 and nothing.json()["error"]["code"] == "unauthenticated"
    assert forged.status_code == 403 and "access_token" not in forged.text
    assert other_site.status_code == 403  # trang lạ cũng không đăng xuất hộ được
    assert still_ok.status_code == 200


async def test_the_two_token_kinds_are_not_interchangeable(http, real_app):
    """Token làm mới không dùng làm Bearer được; access token không dùng làm cookie làm mới được."""
    refresh = create_refresh_token(user_id="u-teacher", tenant_id="t1", role="teacher", login=new_login())
    access = create_access_token(user_id="u-teacher", tenant_id="t1", role="teacher", login=new_login())
    with pytest.raises(Unauthenticated):
        decode_access_token(refresh)
    with pytest.raises(Unauthenticated):
        decode_refresh_token(access)
    async with http(real_app) as c:
        as_bearer = await c.get("/api/v1/me", headers={"Authorization": f"Bearer {refresh}"})
        c.cookies.set(REFRESH_COOKIE, access, domain="test", path=REFRESH_COOKIE_PATH)
        as_cookie = await c.post(REFRESH, headers=APP)
    assert as_bearer.status_code == 401 and as_cookie.status_code == 401


async def test_logout_clears_the_cookie_so_a_reload_is_signed_out(http, real_app):
    async with http(real_app) as c:
        await _login(c)
        out = await c.post(LOGOUT, headers=APP)
        after = await c.post(REFRESH, headers=APP)
        again = await c.post(LOGOUT, headers=APP)  # không cần token, gọi lại vẫn 204
    assert out.status_code == 204 and _cookie_attrs(out)["value"] in ("", '""')
    assert after.status_code == 401 and again.status_code == 204


async def test_switching_role_moves_the_cookie_to_the_new_role_and_keeps_the_session_start(http, real_app, engine):
    with Session(engine) as s:
        s.get(User, "u-teacher").extra_roles = ["dept_head"]
        s.commit()
    async with http(real_app) as c:
        login = await _login(c)
        before = decode_refresh_token(_cookie_attrs(login)["value"])
        token = login.json()["access_token"]
        switched = await c.post(SWITCH, json={"role": "dept_head"}, headers={"Authorization": f"Bearer {token}"})
        r = await c.post(REFRESH, headers=APP)
    assert switched.status_code == 200
    moved = decode_refresh_token(_cookie_attrs(switched)["value"])
    assert moved.role == "dept_head" and moved.login == before.login
    assert r.status_code == 200 and r.json()["user"]["role"] == "dept_head"  # tải lại trang vẫn ở vai trò vừa chọn


async def test_refresh_stops_working_when_the_role_or_account_is_gone(http, real_app, engine):
    with Session(engine) as s:
        s.get(User, "u-teacher").extra_roles = ["dept_head"]
        s.commit()
    async with http(real_app) as c:
        login = await c.post(LOGIN, json={"email": "gv@t1.vn", "password": PASSWORD, "role": "dept_head"})
        assert login.status_code == 200
        with Session(engine) as s:
            s.get(User, "u-teacher").extra_roles = None  # bị gỡ vai trò tổ trưởng sau khi đăng nhập
            s.commit()
        lost_role = await c.post(REFRESH, headers=APP)
        c.cookies.set(
            REFRESH_COOKIE,
            create_refresh_token(user_id="u-khong-con", tenant_id="t1", role="teacher", login=new_login()),
            domain="test",
            path=REFRESH_COOKIE_PATH,
        )
        no_account = await c.post(REFRESH, headers=APP)
    assert lost_role.status_code == 401 and no_account.status_code == 401


def test_a_session_has_a_hard_stop_however_often_it_is_refreshed():
    s = get_settings()
    now = datetime.now(UTC).replace(microsecond=0)
    fresh = refresh_lifetime(new_login(now), s, now)
    assert fresh == timedelta(hours=s.refresh_expire_hours)
    # sắp chạm hạn tổng: token mới chỉ sống tới đúng mốc đó, không gia hạn thêm
    almost = new_login(now - timedelta(days=s.refresh_max_days) + timedelta(minutes=30))
    assert refresh_lifetime(almost, s, now) == timedelta(minutes=30)
    token = create_refresh_token(user_id="u", tenant_id="t", role="teacher", login=almost, now=now)
    assert decode_refresh_token(token, now=now).login == almost
    with pytest.raises(Unauthenticated):
        decode_refresh_token(token, now=now + timedelta(minutes=31))  # quá hạn tổng: đăng nhập lại


async def test_cookie_flags_follow_the_deployment_settings(http, real_app, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "auth_cookie_persistent", True)
    monkeypatch.setattr(s, "auth_cookie_samesite", "none")  # giao diện và API khác site
    async with http(real_app) as c:
        cookie = _cookie_attrs(await _login(c))
    assert cookie["samesite"] == "none" and "secure" in cookie  # SameSite=none bắt buộc Secure
    assert 0 < int(cookie["max-age"]) <= s.refresh_expire_hours * 3600  # sống qua lần mở lại trình duyệt
    monkeypatch.setattr(s, "auth_cookie_samesite", "lax")
    monkeypatch.setattr(s, "app_env", "production")
    async with http(real_app) as c:
        assert "secure" in _cookie_attrs(await _login(c))
