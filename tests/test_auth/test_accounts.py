"""Quản trị xem tài khoản của trường và cấp lại mật khẩu."""

import pytest
from sqlalchemy.orm import Session

from src.db.models import User
from tests.test_auth.conftest import PASSWORD, tokens

LOOK_ALIKES = set("0O1lIio")


@pytest.fixture
def reset(call, login):
    async def _reset(user_id, by="qt@t1.vn"):
        _, access = await login(by)
        return await call("POST", f"/users/{user_id}/reset-password", access=access)

    return _reset


async def test_a_reset_gives_a_readable_password_that_replaces_the_old_one(reset, try_login, engine):
    r = await reset("u-teacher")
    assert r.status_code == 200, r.text
    password = r.json()["password"]
    assert len(password) == 12 and password.isalnum() and not LOOK_ALIKES & set(password)
    assert (await try_login(password=PASSWORD)).status_code == 401
    assert (await try_login(password=password)).status_code == 200
    with Session(engine) as s:
        assert password not in s.get(User, "u-teacher").password_hash


async def test_each_reset_gives_a_different_password_and_only_the_last_one_works(reset, try_login):
    first, second = [(await reset("u-teacher")).json()["password"] for _ in range(2)]
    assert first != second
    assert (await try_login(password=first)).status_code == 401
    assert (await try_login(password=second)).status_code == 200


async def test_a_reset_ends_every_session_of_that_person_only(call, login, reset):
    theirs = [await login(), await login()]
    colleague = await login("gvu@t1.vn")
    await reset("u-teacher")
    for cookie, access in theirs:
        assert (await call("GET", "/me", access=access)).status_code == 401
        assert (await call("POST", "/auth/refresh", cookie=cookie)).status_code == 401
    assert (await call("GET", "/me", access=colleague[1])).status_code == 200


async def test_a_reset_lets_a_locked_out_person_in_again(reset, try_login):
    for place in range(4):
        for i in range(5):
            await try_login(password=f"doan-{i}", address=f"10.0.0.{place}")
    assert (await try_login()).status_code == 429
    password = (await reset("u-teacher")).json()["password"]
    assert (await try_login(password=password)).status_code == 200
    assert (await try_login(password=password, address="10.0.0.1")).status_code == 200


async def test_only_an_administrator_of_the_same_school_can_reset(call, reset, try_login, engine):
    for who in ("gv@t1.vn", "gvu@t1.vn"):
        assert (await reset("u-registrar", by=who)).status_code == 403
    other_school = await reset("u-other")
    nobody = await reset("khong-co")
    assert other_school.status_code == nobody.status_code == 404 and other_school.json() == nobody.json()
    assert (await call("POST", "/users/u-teacher/reset-password")).status_code == 401
    for email in ("gvu@t1.vn", "gv@t2.vn"):
        assert (await try_login(email)).status_code == 200


async def test_an_administrator_changes_their_own_password_the_normal_way(reset, try_login):
    r = await reset("u-admin")
    assert r.status_code == 403 and "Đổi mật khẩu" in r.json()["error"]["message"]
    assert (await try_login("qt@t1.vn")).status_code == 200


async def test_an_administrator_acting_in_another_role_must_switch_back_first(call, try_login, engine):
    with Session(engine) as s:
        s.get(User, "u-admin").extra_roles = ["teacher"]
        s.commit()
    _, access = tokens(await try_login("qt@t1.vn", role="teacher"))
    assert (await call("GET", "/accounts", access=access)).status_code == 403
    assert (await call("POST", "/users/u-teacher/reset-password", access=access)).status_code == 403


async def test_the_list_shows_the_accounts_of_the_school_and_no_secret(call, login):
    _, admin = await login("qt@t1.vn")
    r = await call("GET", "/accounts", access=admin)
    assert r.status_code == 200
    rows = {a["id"]: a for a in r.json()}
    assert set(rows) == {"u-teacher", "u-registrar", "u-admin"}
    assert rows["u-teacher"] == {
        "id": "u-teacher",
        "name": "GV",
        "role_labels": ["Giáo viên"],
        "department": "Toán",
        "email": "gv@t1.vn",
        "last_login_at": None,
    }


@pytest.mark.parametrize("who", ["gv@t1.vn", "gvu@t1.vn", "gv@t2.vn"])
async def test_only_an_administrator_sees_the_list(call, login, who):
    _, access = await login(who)
    assert (await call("GET", "/accounts", access=access)).status_code == 403


async def test_only_signing_in_counts_as_the_last_sign_in(call, login, try_login):
    _, admin = await login("qt@t1.vn")

    async def last_login():
        rows = (await call("GET", "/accounts", access=admin)).json()
        return next(a["last_login_at"] for a in rows if a["id"] == "u-teacher")

    await try_login(password="sai-mat-khau")
    assert (await try_login(role="admin")).status_code == 403
    assert await last_login() is None
    cookie, _ = await login()
    signed_in = await last_login()
    assert signed_in is not None
    await call("POST", "/auth/refresh", cookie=cookie)
    await try_login(password="sai-mat-khau")
    assert await last_login() == signed_in


async def test_the_audit_names_the_administrator_and_the_person_and_never_the_password(call, login, reset, engine):
    password = (await reset("u-teacher")).json()["password"]
    _, admin = await login("qt@t1.vn")
    audit = await call("GET", "/audit", access=admin)
    (entry,) = audit.json()["items"]
    assert (entry["action"], entry["action_label"]) == ("account.reset_password", "Cấp lại mật khẩu")
    assert entry["actor_name"] == "Quản trị" and entry["tool_result"] == {"user_id": "u-teacher", "name": "GV"}
    export = await call("GET", "/audit/export", access=admin)
    assert password not in audit.text + export.text and "$argon2" not in audit.text + export.text
