"""Tự đổi mật khẩu: chỉ người biết mật khẩu hiện tại đổi được, và mọi phiên khác của người đó kết thúc."""

from datetime import UTC, datetime

import jwt
import pytest
from sqlalchemy.orm import Session

from src.config import get_settings
from src.core import security
from src.core.security import decode_access_token
from src.db.models import User
from tests.test_auth.conftest import PASSWORD, tokens

NEW = "mat-khau-moi-cua-toi"


@pytest.fixture
def change(call):
    async def _change(access, new=NEW, current=PASSWORD, address="127.0.0.1"):
        body = {"current_password": current, "new_password": new}
        return await call("POST", "/auth/change-password", access=access, json=body, address=address)

    return _change


async def works(call, cookie, access) -> tuple[int, int]:
    me = await call("GET", "/me", access=access)
    return me.status_code, (await call("POST", "/auth/refresh", cookie=cookie)).status_code


async def test_the_new_password_replaces_the_old_one(login, try_login, change):
    _, access = await login()
    assert (await change(access)).status_code == 200
    assert (await try_login(password=PASSWORD)).status_code == 401
    assert (await try_login(password=NEW)).status_code == 200


async def test_the_browser_that_changes_stays_signed_in_and_every_other_session_ends(call, login, change):
    laptop, phone, colleague = await login(), await login(), await login("gvu@t1.vn")
    renewed = tokens(await change(laptop[1]))
    assert await works(call, *renewed) == (200, 200)
    assert await works(call, *phone) == (401, 401)
    assert await works(call, *laptop) == (401, 401)
    assert await works(call, *colleague) == (200, 200)


async def test_sessions_started_in_the_same_second_are_told_apart(call, login, change, monkeypatch):
    second = datetime.now(UTC).replace(microsecond=0)

    class OneSecond(datetime):
        @classmethod
        def now(cls, tz=None):
            return second

    monkeypatch.setattr(security, "datetime", OneSecond)
    laptop, phone = await login(), await login()
    renewed = tokens(await change(laptop[1]))
    signed_in_again = await login(password=NEW)
    starts = {decode_access_token(access).login.started for _, access in (laptop, phone, renewed, signed_in_again)}
    assert starts == {second}
    assert await works(call, *phone) == (401, 401)
    assert await works(call, *renewed) == (200, 200)
    assert await works(call, *signed_in_again) == (200, 200)


async def test_an_ended_session_cannot_open_a_new_one_by_switching_role(call, login, change):
    laptop, phone = await login(), await login()
    await change(laptop[1])
    assert (await call("POST", "/auth/switch-role", access=phone[1], json={"role": "teacher"})).status_code == 401


async def test_the_role_in_use_is_kept(try_login, change, engine):
    with Session(engine) as s:
        s.get(User, "u-teacher").extra_roles = ["dept_head"]
        s.commit()
    _, access = tokens(await try_login(role="dept_head"))
    assert (await change(access)).json()["user"]["role"] == "dept_head"


async def test_sessions_from_before_this_feature_work_until_the_password_changes(call, login, change):
    s = get_settings()

    def issued_by_the_previous_release(token):
        claims = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
        known = ("typ", "user_id", "tenant_id", "role", "sid", "sst", "iat", "exp")
        return jwt.encode({k: claims[k] for k in known if k in claims}, s.jwt_secret, algorithm=s.jwt_algorithm)

    old = [issued_by_the_previous_release(t) for t in await login()]
    assert await works(call, *old) == (200, 200)
    assert (await change(old[1])).status_code == 200
    assert await works(call, *old) == (401, 401)


@pytest.mark.parametrize("new, says", [("chin-ky-t", "ít nhất 10 ký tự"), (PASSWORD, "khác mật khẩu hiện tại")])
async def test_a_short_or_unchanged_password_is_refused_and_nothing_changes(call, login, try_login, change, new, says):
    session = await login()
    r = await change(session[1], new=new)
    assert r.status_code == 400 and says in r.json()["error"]["message"]
    assert r.json()["error"]["fields"] == ["new_password"]
    assert await works(call, *session) == (200, 200)
    assert (await try_login()).status_code == 200


async def test_ten_characters_of_any_kind_are_enough(login, change):
    _, access = await login()
    assert (await change(access, new="mườikýtựnè")).status_code == 200


async def test_a_wrong_current_password_is_a_form_error_not_an_ended_session(call, login, try_login, change):
    session = await login()
    r = await change(session[1], current="khong-phai-mat-khau")
    assert r.status_code == 400 and r.json()["error"]["fields"] == ["current_password"]
    assert await works(call, *session) == (200, 200)
    assert (await try_login(password=NEW)).status_code == 401


async def test_guessing_the_current_password_is_limited_together_with_signing_in(login, try_login, change):
    _, access = await login()
    for i in range(3):
        assert (await change(access, current=f"doan-{i}")).status_code == 400
    for i in range(2):
        assert (await try_login(password=f"doan-{i}")).status_code == 401
    refused = await change(access)
    assert refused.status_code == 429 and refused.json()["error"]["code"] == "too_many_attempts"
    assert (await try_login()).status_code == 429


async def test_a_signed_in_user_is_required(call):
    body = {"current_password": PASSWORD, "new_password": NEW}
    assert (await call("POST", "/auth/change-password", json=body)).status_code == 401


async def test_the_audit_names_who_changed_it_and_never_holds_a_secret(call, login, change, engine):
    _, access = await login()
    await change(access, current="sai-mat-khau-nay")
    changed = await change(access)
    _, admin = await login("qt@t1.vn")
    audit = await call("GET", "/audit", access=admin)
    (entry,) = audit.json()["items"]
    assert (entry["action"], entry["action_label"]) == ("account.change_password", "Đổi mật khẩu")
    assert entry["actor_name"] == "GV" and entry["tool_result"] == {"user_id": "u-teacher", "name": "GV"}
    with Session(engine) as s:
        secrets = (PASSWORD, NEW, "sai-mat-khau-nay", s.get(User, "u-teacher").password_hash, "$argon2")
    export = await call("GET", "/audit/export", access=admin)
    for text in (audit.text, export.text, changed.text):
        assert not [x for x in secrets if x in text]
