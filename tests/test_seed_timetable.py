"""Nạp JSON ẩn danh vào DB demo (scripts/seed_timetable.py): tài khoản mẫu, dòng thời khóa biểu, chạy lặp lại an toàn."""

import json
from datetime import date

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from scripts import seed_timetable as seed
from src.db.models import Case, TimetableSlot, User
from src.services import periods, timetable_import
from tests.test_cases.conftest import engine  # noqa: F401  (fixture dùng lại)

DATA = {
    "format_version": 1,
    "valid_from": "2026-01-12",
    "valid_to": None,
    "teachers": [
        {"id": "GV01", "department": "Toán", "main_subject": "Toán", "subjects": ["Toán"], "periods_per_week": 2},
        {"id": "GV02", "department": "Khoa học tự nhiên", "main_subject": "Khoa học tự nhiên", "subjects": ["Khoa học tự nhiên"], "periods_per_week": 1},
        {"id": "GV03", "department": "Khoa học tự nhiên", "main_subject": "Khoa học tự nhiên", "subjects": ["Khoa học tự nhiên"], "periods_per_week": 1},
    ],
    "slots": [
        {"teacher_id": "GV01", "class_id": "6A", "subject": "Toán", "weekday": 1, "period": 1},
        {"teacher_id": "GV01", "class_id": "6B", "subject": "Toán", "weekday": 1, "period": 2},
        {"teacher_id": "GV02", "class_id": "6A", "subject": "Khoa học tự nhiên", "weekday": 1, "period": 3},
        {"teacher_id": "GV03", "class_id": "6A", "subject": "Khoa học tự nhiên", "weekday": 1, "period": 3},  # dạy ghép
    ],
}


@pytest.fixture
def session(engine):  # noqa: F811
    with Session(engine) as s:
        yield s


def test_seeds_teachers_and_slots_with_validity(session):
    added = seed.seed_timetable(session, DATA, tenant_id="t1", campus=("campus-a", "Cơ sở A"))
    session.commit()
    assert added == {"users": 3, "slots": 4}
    gv = session.get(User, "u-gv01")
    assert (gv.role, gv.department, gv.campus_id, gv.teacher_id, gv.email) == ("teacher", "Toán", "campus-a", "GV01", "gv01@demo.vn")
    rows = session.scalars(select(TimetableSlot).where(TimetableSlot.teacher_id.like("u-gv%"))).all()
    assert {r.valid_from for r in rows} == {date(2026, 1, 12)} and {r.valid_to for r in rows} == {None}


def test_seeding_twice_adds_nothing(session):
    seed.seed_timetable(session, DATA, tenant_id="t1")
    session.commit()
    again = seed.seed_timetable(session, DATA, tenant_id="t1")
    assert again == {"users": 0, "slots": 0}
    assert session.scalar(select(func.count()).select_from(TimetableSlot).where(TimetableSlot.teacher_id.like("u-gv%"))) == 4


def test_two_semesters_can_be_seeded_side_by_side(session):
    seed.seed_timetable(session, DATA, tenant_id="t1")
    second = {**DATA, "valid_from": "2026-09-07"}
    assert seed.seed_timetable(session, second, tenant_id="t1") == {"users": 0, "slots": 4}


def test_co_teaching_gives_each_teacher_their_own_row_and_a_leave_only_makes_that_part(session):
    seed.seed_timetable(session, DATA, tenant_id="t1")
    session.add(
        Case(id="c1", tenant_id="t1", requester_id="u-gv02", campus_id="campus-a", leave_type="annual",
             date_from=date(2026, 2, 2), date_to=date(2026, 2, 2), reason="x", state="awaiting_substitute", version=3)
    )  # fmt: skip
    session.flush()
    made = periods.generate_for_case(session, session.get(Case, "c1"))
    assert [(p.class_id, p.period, p.subject) for p in made] == [("6A", 3, "Khoa học tự nhiên")]
    assert "đã có tiết dạy của mình" in periods.find_conflict(session, made[0], "u-gv03")  # đồng giảng cũng bận tiết đó


def test_refuses_an_unknown_format(session):
    with pytest.raises(SystemExit):
        seed.seed_timetable(session, {**DATA, "format_version": 99}, tenant_id="t1")


def test_refuses_to_run_in_production(monkeypatch, tmp_path, capsys):
    from src.config import get_settings

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET", "x" * 40)  # Settings production bắt buộc có khóa
    get_settings.cache_clear()
    try:
        path = tmp_path / "t.json"
        path.write_text("{}", encoding="utf-8")
        assert seed.main([str(path)]) == 1
    finally:
        monkeypatch.delenv("APP_ENV")
        get_settings.cache_clear()
    assert "production" in capsys.readouterr().err


def test_seeding_warns_on_periods_outside_this_servers_bell(engine, tmp_path, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(seed, "get_engine", lambda: engine)
    monkeypatch.setattr(timetable_import, "_bell_max_period", lambda: 2)
    path = tmp_path / "t.json"
    path.write_text(json.dumps(DATA), encoding="utf-8")
    assert seed.main([str(path)]) == 0
    assert "CẢNH BÁO: tiết 3 nằm ngoài giờ chuông" in capsys.readouterr().err
