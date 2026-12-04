"""Nhiều lần đoán gửi CÙNG LÚC trên Postgres thật vẫn chỉ được đúng số lần cho phép.

Chỉ chạy khi có P069_TEST_PG_URL. Test tạo bảng bằng metadata rồi xóa đi, nên chỉ trỏ vào DB thử."""

import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from src.core.security import hash_password
from src.db.base import Base, get_session
from src.db.models import User
from src.main import app

PG_URL = os.environ.get("P069_TEST_PG_URL")
pytestmark = pytest.mark.skipif(not PG_URL, reason="cần P069_TEST_PG_URL trỏ tới Postgres thử")

PASSWORD = "mat-khau-test"


@pytest.fixture
def at():
    engine = create_engine(PG_URL, pool_size=30)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        s.add(User(id="u1", tenant_id="t1", email="gv@t1.vn", name="GV", role="teacher", password_hash=hash_password(PASSWORD)))
        s.commit()
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def _session():
        with factory() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    yield lambda address: TestClient(app, client=(address, 50000))
    app.dependency_overrides.pop(get_session)
    Base.metadata.drop_all(engine)
    engine.dispose()


def all_at_once(requests) -> Counter:
    with ThreadPoolExecutor(len(requests)) as pool:
        return Counter(r.status_code for r in pool.map(lambda send: send(), requests))


def guesses(client, n, email="gv@t1.vn", password="sai-mat-khau"):
    body = {"email": email, "password": password}
    return [lambda: client.post("/api/v1/auth/login", json=body)] * n


def test_parallel_guesses_from_one_address_get_five_tries(at):
    assert all_at_once(guesses(at("10.0.0.1"), 16)) == {401: 5, 429: 11}


def test_parallel_guesses_from_many_addresses_get_twenty_tries(at):
    requests = [g for i in range(8) for g in guesses(at(f"10.0.0.{i}"), 4)]
    assert all_at_once(requests) == {401: 20, 429: 12}


def test_signing_in_on_many_machines_at_once_is_not_taken_for_guessing(at):
    assert all_at_once(guesses(at("10.0.0.1"), 12, password=PASSWORD)) == {200: 12}


def test_only_one_of_two_simultaneous_password_changes_wins(at):
    client = at("10.0.0.1")
    token = client.post("/api/v1/auth/login", json={"email": "gv@t1.vn", "password": PASSWORD}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    def change(new):
        body = {"current_password": PASSWORD, "new_password": new}
        return lambda: client.post("/api/v1/auth/change-password", json=body, headers=headers)

    outcome = all_at_once([change(f"mat-khau-moi-{i}") for i in range(4)])
    assert outcome[200] == 1 and outcome[200] + outcome[400] + outcome[401] == 4
