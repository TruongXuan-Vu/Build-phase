"""Giới hạn dò mật khẩu: 5 lần sai cho một tên đăng nhập từ một địa chỉ, 20 lần từ mọi địa chỉ, trong 15 phút."""

from datetime import timedelta

import pytest
from argon2 import PasswordHasher
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.core import clock
from src.db import models
from tests.test_auth.conftest import PASSWORD

KNOWN, UNKNOWN = "gv@t1.vn", "khong-co@t1.vn"


@pytest.fixture
def later(monkeypatch):
    real = clock.now
    passed = [timedelta()]
    monkeypatch.setattr(clock, "now", lambda: real() + passed[0])

    def _later(**kw):
        passed[0] += timedelta(**kw)

    return _later


@pytest.fixture
def guess(try_login):
    async def _guess(times, email=KNOWN, address="127.0.0.1"):
        return [(await try_login(email, f"doan-{i}", address)).status_code for i in range(times)]

    return _guess


async def test_after_five_wrong_passwords_even_the_right_one_is_refused(guess, try_login):
    assert await guess(6) == [401] * 5 + [429]
    r = await try_login()
    assert r.status_code == 429 and "access_token" not in r.text
    assert r.json() == {
        "error": {"code": "too_many_attempts", "message": "Bạn nhập sai quá nhiều lần. Bạn thử lại sau 15 phút."}
    }


async def test_four_wrong_passwords_do_not_limit(guess, try_login):
    assert await guess(4) == [401] * 4
    assert (await try_login()).status_code == 200


async def test_the_limit_ends_by_itself_and_trying_meanwhile_does_not_extend_it(guess, try_login, later):
    await guess(5)
    later(minutes=10)
    assert await guess(3) == [429] * 3
    assert "thử lại sau 5 phút" in (await try_login()).json()["error"]["message"]
    later(minutes=5, seconds=1)
    assert (await try_login()).status_code == 200


async def test_a_successful_sign_in_clears_the_failures_of_that_name_at_that_address(guess, try_login):
    for place in ("10.0.0.1", "10.0.0.2", "10.0.0.3", "127.0.0.1"):
        await guess(4, address=place)
    assert (await try_login()).status_code == 200
    assert await guess(4) == [401] * 4
    assert await guess(4, address="10.0.0.4") == [401] * 4
    assert (await try_login()).status_code == 429


async def test_twenty_wrong_passwords_from_anywhere_limit_the_name_everywhere(guess, try_login):
    for place in range(5):
        assert await guess(4, address=f"10.0.0.{place}") == [401] * 4
    assert (await try_login(address="10.9.9.9")).status_code == 429


async def test_a_school_behind_one_address_is_never_limited_as_a_whole(guess, try_login):
    for i in range(30):
        await guess(4, email=f"nguoi-{i}@t1.vn")
    await guess(5, email="gvu@t1.vn")
    assert (await try_login(KNOWN)).status_code == 200


async def test_five_failures_at_one_address_do_not_limit_the_person_elsewhere(guess, try_login):
    await guess(5, address="10.0.0.1")
    assert (await try_login(address="10.0.0.2")).status_code == 200


async def test_the_name_counts_the_same_however_it_is_typed(try_login):
    for typed in ("gv@t1.vn", "GV@t1.vn", " gv@T1.vn ", "Gv@t1.vn", "gv@t1.VN"):
        assert (await try_login(typed, "sai")).status_code == 401
    assert (await try_login("gv@t1.vn")).status_code == 429


async def test_an_unknown_name_answers_exactly_like_a_known_one(try_login, monkeypatch):
    checks = []
    real = PasswordHasher.verify
    monkeypatch.setattr(PasswordHasher, "verify", lambda self, h, p: checks.append(1) or real(self, h, p))

    async def answers(email):
        seen = []
        for place in ("10.0.0.1", "10.0.0.2", "10.0.0.3", "10.0.0.4", "10.0.0.5"):
            for _ in range(6):
                before = len(checks)
                r = await try_login(email, "sai-mat-khau", place)
                seen.append((r.status_code, r.json(), len(checks) - before))
        return seen

    known = await answers(KNOWN)
    assert known == await answers(UNKNOWN)
    assert [status for status, _, _ in known].count(401) == 20


async def test_old_failures_are_deleted_when_new_ones_arrive(guess, engine, later):
    for i in range(10):
        await guess(3, email=f"nguoi-{i}@t1.vn")
    later(minutes=16)
    await guess(1)
    with Session(engine) as s:
        assert s.scalar(select(func.count()).select_from(models.LoginFailure)) == 1


async def test_a_wrong_password_is_never_stored(guess, engine, try_login):
    await try_login(password="mat-khau-go-nham")
    with Session(engine) as s:
        (row,) = s.execute(select(models.LoginFailure.__table__)).mappings()
    assert "mat-khau-go-nham" not in str(dict(row)) and PASSWORD not in str(dict(row))
