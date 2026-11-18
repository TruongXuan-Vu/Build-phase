"""Thời khóa biểu có khoảng hiệu lực và một tiết nhiều giáo viên (migration 0008)."""

from datetime import date, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.db.models import Case, TimetableSlot
from src.services import periods
from tests.test_cases.conftest import engine  # noqa: F401  (fixture dùng lại: SQLite + người dùng mẫu)

MON = date(2026, 11, 23)  # thứ Hai


def slot(teacher, class_id, subject, weekday, period, *, valid_from=None, valid_to=None, tag=""):
    kwargs = {} if valid_from is None else {"valid_from": valid_from}
    return TimetableSlot(
        id=f"s-{teacher}-{class_id}-{weekday}-{period}-{subject}-{tag}",
        tenant_id="t1",
        teacher_id=teacher,
        class_id=class_id,
        subject=subject,
        weekday=weekday,
        period=period,
        valid_to=valid_to,
        **kwargs,
    )


def case(requester="u-teacher", date_from=MON, date_to=MON):
    return Case(
        id="c1", tenant_id="t1", requester_id=requester, campus_id="campus-a", leave_type="annual",
        date_from=date_from, date_to=date_to, reason="x", state="awaiting_substitute", version=3,
    )  # fmt: skip


@pytest.fixture
def session(engine):  # noqa: F811
    with Session(engine) as s:
        yield s


def test_old_rows_default_to_always_valid(session):
    session.add(slot("u-teacher", "7A", "Toán", 1, 1))
    session.commit()
    row = session.query(TimetableSlot).one()
    assert (row.valid_from, row.valid_to) == (date(1970, 1, 1), None)
    assert periods.slot_valid_on(row, date(2030, 1, 1))


def test_validity_window_includes_both_ends():
    row = slot("u-teacher", "7A", "Toán", 1, 1, valid_from=date(2026, 1, 12), valid_to=date(2026, 5, 31))
    assert not periods.slot_valid_on(row, date(2026, 1, 11))
    assert periods.slot_valid_on(row, date(2026, 1, 12))
    assert periods.slot_valid_on(row, date(2026, 5, 31))
    assert not periods.slot_valid_on(row, date(2026, 6, 1))


def test_generated_periods_use_the_timetable_version_in_force_that_day(session):
    """Hai học kỳ có hai bản khác nhau: ca nghỉ chỉ sinh tiết từ bản đang áp dụng vào từng ngày."""
    session.add_all(
        [
            slot("u-teacher", "7A", "Toán", 1, 1, valid_from=date(2026, 9, 1), valid_to=date(2026, 12, 31), tag="hk1"),
            slot("u-teacher", "8B", "Toán", 1, 2, valid_from=date(2027, 1, 4), tag="hk2"),
        ]
    )
    c = case(date_from=MON, date_to=MON + timedelta(days=42))  # từ 23/11/2026 đến 4/1/2027 (T2)
    session.add(c)
    session.flush()
    made = periods.generate_for_case(session, c)
    got = {(p.date, p.class_id, p.period) for p in made}
    assert (date(2026, 11, 23), "7A", 1) in got and (date(2027, 1, 4), "8B", 2) in got
    assert not any(p.class_id == "8B" and p.date < date(2027, 1, 4) for p in made)
    assert not any(p.class_id == "7A" and p.date > date(2026, 12, 31) for p in made)


def test_a_period_with_two_teachers_makes_periods_only_for_the_absent_one(session):
    """KHTN: hai giáo viên cùng lớp, thứ, tiết, mỗi người một dòng; ca của một người không kéo theo phần của người kia."""
    session.add_all(
        [
            slot("u-teacher", "7A", "Khoa học tự nhiên", 1, 2),
            slot("u-teacher2", "7A", "Khoa học tự nhiên", 1, 2),
            slot("u-teacher-van", "7A", "Toán", 1, 3),
        ]
    )
    c = case()
    session.add(c)
    session.flush()
    made = periods.generate_for_case(session, c)
    assert [(p.class_id, p.period, p.subject) for p in made] == [("7A", 2, "Khoa học tự nhiên")]
    assert made[0].slot_id == "s-u-teacher-7A-1-2-Khoa học tự nhiên-"


def test_co_teacher_of_the_same_period_is_busy_and_cannot_substitute_it(session):
    session.add_all([slot("u-teacher", "7A", "Khoa học tự nhiên", 1, 2), slot("u-teacher2", "7A", "Khoa học tự nhiên", 1, 2)])
    c = case()
    session.add(c)
    session.flush()
    [p] = periods.generate_for_case(session, c)
    assert "đã có tiết dạy của mình" in periods.find_conflict(session, p, "u-teacher2")
    assert periods.find_conflict(session, p, "u-teacher-van") is None


def test_own_lesson_only_conflicts_while_its_timetable_version_is_in_force(session):
    session.add_all(
        [
            slot("u-teacher", "7A", "Toán", 1, 1),
            slot("u-teacher2", "8A", "Toán", 1, 1, valid_to=date(2026, 11, 20)),  # hết hiệu lực trước ngày tiết
        ]
    )
    c = case()
    session.add(c)
    session.flush()
    [p] = periods.generate_for_case(session, c)
    assert periods.find_conflict(session, p, "u-teacher2") is None


def test_the_same_teacher_cannot_have_the_same_lesson_twice_in_one_timetable_version(session):
    session.add(slot("u-teacher", "7A", "Toán", 1, 1, tag="a"))
    session.commit()
    session.add(slot("u-teacher", "7A", "Toán", 1, 1, tag="b"))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()
    session.add(slot("u-teacher", "7A", "Toán", 1, 1, valid_from=date(2027, 1, 4), tag="c"))  # bản khác thì được
    session.commit()


def test_validity_range_must_not_end_before_it_starts(session):
    session.add(slot("u-teacher", "7A", "Toán", 1, 1, valid_from=date(2026, 6, 1), valid_to=date(2026, 5, 1)))
    with pytest.raises(IntegrityError):
        session.commit()
