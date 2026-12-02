"""Câu hỏi "gửi đơn" còn chờ sống qua khởi động lại và dùng chung giữa hai tiến trình uvicorn THẬT trên Postgres thật.

Chỉ chạy khi có P069_TEST_PG_URL (tài khoản tạo được database). Test tạo một database riêng `<tên>_chat_<mã>`, chạy
`alembic upgrade head` trên đó, rồi xóa đi."""

import os
import signal
import socket
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.orm import Session

from src.core.security import hash_password
from src.db.models import User

PG_URL = os.environ.get("P069_TEST_PG_URL")
pytestmark = pytest.mark.skipif(not PG_URL, reason="cần P069_TEST_PG_URL trỏ tới Postgres thử")

PASSWORD = "mat-khau-test"
SECRET_REASON = "lý do riêng không được lộ"
CHECKPOINT_TABLES = ("checkpoints", "checkpoint_blobs", "checkpoint_writes")


@pytest.fixture
def database():
    url = make_url(PG_URL)
    name = f"{url.database}_chat_{uuid.uuid4().hex[:8]}"
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    target = url.set(database=name)
    env = {**os.environ, "DATABASE_URL": target.render_as_string(hide_password=False)}
    try:
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True, capture_output=True)
        engine = create_engine(target)
        with Session(engine) as s:
            for uid, role in (("gv1", "teacher"), ("gv2", "teacher"), ("ht", "principal")):
                s.add(User(id=uid, tenant_id="t1", email=f"{uid}@x.vn", name=uid, role=role, password_hash=hash_password(PASSWORD)))
            s.commit()
        yield engine
        engine.dispose()
    finally:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture
def start(database, tmp_path):
    servers = []
    submit_log = tmp_path / "submits.txt"
    submit_log.touch()

    def _start(submit_seconds=0.5):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        env = {
            **os.environ,
            "DATABASE_URL": database.url.render_as_string(hide_password=False),
            "APP_ENV": "test",
            "JWT_SECRET": "khoa-thu-nghiem-cho-hai-tien-trinh-uvicorn",
            "SUBMIT_LOG": str(submit_log),
            "SUBMIT_SECONDS": str(submit_seconds),
        }
        log = (tmp_path / f"server-{port}.log").open("w")
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "tests.test_assistant.scripted_server:app", "--port", str(port)],
            env=env, stdout=log, stderr=subprocess.STDOUT,
        )  # fmt: skip
        servers.append(proc)
        client = httpx.Client(base_url=f"http://127.0.0.1:{port}/api/v1", timeout=60)
        for _ in range(300):
            try:
                client.get("/status")
                break
            except httpx.TransportError:
                assert proc.poll() is None, (tmp_path / f"server-{port}.log").read_text()
                time.sleep(0.1)
        client.proc = proc
        return client

    _start.submits = lambda: submit_log.read_text().splitlines()
    yield _start
    for proc in servers:
        proc.kill()
        proc.wait()


def login(client, uid):
    r = client.post("/auth/login", json={"email": f"{uid}@x.vn", "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def new_draft(client, headers, day="2026-12-14"):
    body = {"leave_type": "annual", "date_from": day, "date_to": day, "reason": SECRET_REASON}
    r = client.post("/cases", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def ask(client, headers):
    r = client.post("/chat", json={"message": "Gửi đơn giúp tôi"}, headers=headers)
    assert r.status_code == 200 and r.json()["confirmation"], r.text
    return r.json()["session_id"]


def approve(client, headers, session_id, answer="approve"):
    return client.post("/chat/resume", json={"session_id": session_id, "resume": answer}, headers=headers)


def state(client, headers, case_id):
    return client.get(f"/cases/{case_id}", headers=headers).json()["state"]


def rows(engine, table):
    with engine.connect() as conn:
        return [dict(r) for r in conn.execute(text(f"SELECT * FROM {table}")).mappings()]


def test_a_pending_confirmation_survives_a_restart_and_is_sent_once(database, start):
    old = start()
    me = login(old, "gv1")
    case_id = new_draft(old, me)
    session_id = ask(old, me)
    old.proc.send_signal(signal.SIGKILL)
    old.proc.wait()

    new = start()
    conversation = new.get("/assistant/conversation", headers=me).json()
    assert conversation["session_id"] == session_id
    assert conversation["pending"]["question"].startswith("Gửi đơn")
    first = approve(new, me, session_id)
    assert first.status_code == 200 and "Đơn đã được gửi" in first.json()["response"]
    assert approve(new, me, session_id).status_code == 409
    assert state(new, me, case_id) == "awaiting_approval"
    assert len(start.submits()) == 1
    hello = new.post("/chat", json={"message": "xin chào", "session_id": session_id}, headers=me)
    assert hello.status_code == 200 and hello.json()["session_id"] == session_id


def test_two_simultaneous_approves_on_two_processes_run_the_action_once(database, start):
    a, b = start(), start()
    me = login(a, "gv1")
    for n in range(1, 4):
        case_id = new_draft(a, me, f"2026-12-{13 + n}")
        session_id = ask(a, me)
        with ThreadPoolExecutor(2) as pool:
            answers = list(pool.map(lambda c: approve(c, me, session_id), (a, b)))
        assert sorted(r.status_code for r in answers) == [200, 409], [r.text for r in answers]
        assert len(start.submits()) == n
        assert state(b, me, case_id) == "awaiting_approval"
    messages = b.get("/assistant/conversation", headers=me).json()["messages"]
    assert [m["text"] for m in messages].count("Đồng ý") == 3


@pytest.mark.parametrize(("answer", "final_state"), [("approve", "awaiting_approval"), ("reject", "draft")])
def test_a_server_killed_before_sending_asks_again_and_obeys_the_new_answer(database, start, answer, final_state):
    a = start(submit_seconds=30)
    me = login(a, "gv1")
    case_id = new_draft(a, me)
    session_id = ask(a, me)
    with ThreadPoolExecutor(1) as pool:
        pressed = pool.submit(approve, a, me, session_id)
        while not start.submits():
            time.sleep(0.05)
        a.proc.kill()
        with pytest.raises(httpx.TransportError):
            pressed.result()

    b = start(submit_seconds=0)
    assert b.get("/assistant/conversation", headers=me).json()["pending"]
    assert approve(b, me, session_id, answer).status_code == 200
    assert state(b, me, case_id) == final_state


def test_another_user_cannot_see_or_answer_the_confirmation(database, start):
    a, b = start(), start()
    me, other = login(a, "gv1"), login(a, "gv2")
    case_id = new_draft(a, me)
    session_id = ask(a, me)
    assert approve(b, other, session_id).status_code == 404
    assert b.post("/chat", json={"message": "xin chào", "session_id": session_id}, headers=other).status_code == 404
    theirs = b.get("/assistant/conversation", headers=other).json()
    assert theirs["session_id"] != session_id and theirs["pending"] is None
    assert state(a, me, case_id) == "draft"
    assert approve(b, me, session_id).status_code == 200


def test_checkpoints_hold_only_plain_data_and_only_while_a_confirmation_is_pending(database, start):
    a = start(submit_seconds=0)
    me = login(a, "gv1")
    new_draft(a, me)
    session_id = ask(a, me)

    serde = JsonPlusSerializer(allowed_msgpack_modules=None)
    kinds = set()

    def walk(value):
        kinds.add(type(value).__name__)
        for item in value.values() if isinstance(value, dict) else value if isinstance(value, list | tuple) else ():
            walk(item)
        if type(value).__name__ == "Interrupt":
            walk(value.value)

    stored = {table: rows(database, table) for table in CHECKPOINT_TABLES}
    assert all(stored.values())
    for table in ("checkpoint_blobs", "checkpoint_writes"):
        for row in stored[table]:
            if row["blob"] is not None:
                walk(serde.loads_typed((row["type"], bytes(row["blob"]))))
    assert kinds <= {"dict", "list", "tuple", "str", "int", "float", "bool", "NoneType", "Interrupt"}
    assert {r["thread_id"] for table in stored.values() for r in table} == {session_id}
    everything = repr(stored)
    for leaked in ("tool_ctx", "ToolContext", "session_factory", "password", "Bearer", SECRET_REASON):
        assert leaked not in everything

    assert approve(a, me, session_id).status_code == 200
    assert [len(rows(database, table)) for table in CHECKPOINT_TABLES] == [0, 0, 0]
    assert "event: done" in a.post("/chat/stream", json={"message": "xin chào"}, headers=me).text
    assert [len(rows(database, table)) for table in CHECKPOINT_TABLES] == [0, 0, 0]


def test_losing_the_lock_connection_midway_still_returns_the_answer(database, start):
    a = start(submit_seconds=2)
    me = login(a, "gv1")
    case_id = new_draft(a, me)
    session_id = ask(a, me)
    with ThreadPoolExecutor(1) as pool, database.connect() as conn:
        pressed = pool.submit(approve, a, me, session_id)
        while not start.submits():
            time.sleep(0.05)
        killed = conn.execute(text("SELECT pg_terminate_backend(pid) FROM pg_locks WHERE locktype = 'advisory'")).all()
        assert len(killed) == 1
        answer = pressed.result()
    assert answer.status_code == 200 and "Đơn đã được gửi" in answer.json()["response"]
    assert state(a, me, case_id) == "awaiting_approval"
    assert a.post("/chat", json={"message": "xin chào"}, headers=me).status_code == 200
