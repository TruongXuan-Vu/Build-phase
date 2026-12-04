import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from src.db.base import Base
from src.db.models import Campus, TimetableSlot, User
from src.services.auth import authenticate

_SPEC = importlib.util.spec_from_file_location(
    "seed_dev_users", Path(__file__).resolve().parents[2] / "scripts" / "seed_dev_users.py"
)
seed = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(seed)


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def test_seed_creates_all_sample_roles_in_one_tenant(session):
    created = seed.seed_dev_users(session)
    assert len(created) == len(seed.DEV_USERS) == 10
    users = session.scalars(select(User)).all()
    assert {u.role for u in users} == {"teacher", "dept_head", "bgh", "principal", "admin"}  # không còn registrar
    assert {u.tenant_id for u in users} == {seed.DEV_TENANT_ID}


def test_seed_is_idempotent(session):
    seed.seed_dev_users(session)
    assert seed.seed_dev_users(session) == []
    assert session.query(User).count() == 10
    assert session.query(Campus).count() == 1


def test_seeded_account_can_log_in_and_password_is_hashed(session):
    seed.seed_dev_users(session)
    user = authenticate(session, "teacher@demo.vn", seed.DEV_PASSWORD, "127.0.0.1")
    assert user.teacher_id == "t-001"
    assert user.department == "Toán"
    assert user.password_hash != seed.DEV_PASSWORD


def test_seed_refuses_to_run_in_production(monkeypatch, capsys):
    class Prod:
        app_env = "production"

    monkeypatch.setattr(seed, "get_settings", lambda: Prod())
    monkeypatch.setattr(seed, "get_engine", lambda: pytest.fail("không được chạm DB khi production"))
    assert seed.main() == 1
    assert "production" in capsys.readouterr().err


def test_seed_has_two_departments_for_scoping_tests(session):
    seed.seed_dev_users(session)
    by_dept = {}
    for u in session.scalars(select(User)):
        by_dept.setdefault((u.department, u.role), []).append(u.id)
    assert len(by_dept[("Toán", "teacher")]) >= 2  # vài giáo viên cùng tổ Toán
    assert by_dept[("Văn", "teacher")] and by_dept[("Toán", "dept_head")] and by_dept[("Văn", "dept_head")]
    assert not any(dept for (dept, role) in by_dept if role in ("principal", "bgh", "admin") and dept)


def test_seed_has_one_campus_and_two_vice_principals_without_delegation(session):
    seed.seed_dev_users(session)
    users = {u.id: u for u in session.scalars(select(User))}
    assert session.query(Campus).count() == 1  # một cơ sở
    assert users["u-principal"].campus_id is None  # hiệu trưởng cấp trường
    assert {users[i].role for i in ("u-bgh", "u-bgh-b")} == {"bgh"}  # hai phó hiệu trưởng cùng quyền duyệt
    assert {u.campus_id for u in users.values() if u.campus_id} == {seed.CAMPUS_A}


def test_seed_creates_a_sample_timetable_idempotently_with_a_deliberate_clash(session):
    seed.seed_dev_users(session)
    n = session.query(TimetableSlot).count()
    assert n == len(seed.DEV_TIMETABLE) > 0
    assert seed.seed_dev_timetable(session) == 0  # chạy lại không thêm
    assert session.query(TimetableSlot).count() == n
    slots = session.scalars(select(TimetableSlot)).all()
    assert {s.tenant_id for s in slots} == {seed.DEV_TENANT_ID}
    assert all(1 <= s.weekday <= 6 and s.period >= 1 for s in slots)
    busy = {(s.teacher_id, s.weekday, s.period) for s in slots}
    assert ("u-teacher", 1, 1) in busy and ("u-teacher2", 1, 1) in busy  # u-teacher2 trùng tiết 1 thứ Hai của u-teacher
    assert ("u-teacher-van", 1, 1) not in busy  # u-teacher-van rảnh để thử bố trí thành công
