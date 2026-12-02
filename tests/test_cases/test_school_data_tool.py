"""Tool `read_school_data`: trả đúng thời khóa biểu và không cho xem quá quyền của người hỏi trên giao diện."""

import pytest
from sqlalchemy.orm import Session

from src.db.models import User
from tests.test_cards import scenarios
from tests.test_cases.test_agent_tools import run

TOOL = "read_school_data"
MON = "2026-11-23"


@pytest.fixture(autouse=True)
def slots(timetable, set_today):
    timetable([*scenarios.SLOTS, ("u-teacher2", "8A", "Toán", 1, 4)])
    set_today(MON)


def test_my_lessons_default_to_today(engine):
    out = run(engine, "u-teacher", TOOL, dataset="timetable").text
    assert "Thứ hai 23/11/2026, 2 tiết" in out and out.count("lớp 7A, môn Toán") == 2 and "đến" in out
    assert "7B" not in out and "8A" not in out


def test_a_day_without_lessons_says_so(engine):
    assert "không có tiết nào" in run(engine, "u-teacher", TOOL, dataset="timetable", date_from="2026-11-28").text


def test_a_class_week_names_its_teachers(engine):
    out = run(engine, "u-teacher-van", TOOL, dataset="timetable", class_name="lớp 7b", week="this").text
    assert "lớp 7B, môn Toán, u-teacher" in out and "7A" not in out
    assert not run(engine, "u-teacher", TOOL, dataset="timetable", class_name="99Z").ok


def test_only_people_who_may_browse_teachers_can_look_up_someone_else(engine):
    with Session(engine) as s:
        s.get(User, "u-teacher2").name = "Trần Minh Mẫu"
        s.commit()
    ask = {"dataset": "timetable", "teacher_name": "thầy Mẫu"}
    denied = run(engine, "u-teacher", TOOL, **ask)
    assert not denied.ok and "8A" not in denied.text
    assert "lớp 8A" in run(engine, "u-head", TOOL, **ask).text
    assert not run(engine, "u-teacher", TOOL, dataset="staff").ok
    assert "Trần Minh Mẫu" in run(engine, "u-head", TOOL, dataset="staff", department="tổ Toán").text


def test_staff_of_another_school_never_appear(engine):
    assert "-t2" not in run(engine, "u-principal", TOOL, dataset="staff").text


async def test_changes_are_shown_only_to_whoever_the_screen_shows_them_to(engine, flow):
    await scenarios.awaiting_approval(flow)
    ask = {"dataset": "timetable", "class_name": "7A", "date_from": MON}
    assert "Chờ duyệt" in run(engine, "u-teacher", TOOL, **ask).text
    outsider = run(engine, "u-teacher-van", TOOL, **ask).text
    assert "lớp 7A" in outsider and "nghỉ" not in outsider
    for who in ("u-teacher", "u-teacher-van", "u-head", "u-principal"):
        assert "Việc gia đình" not in run(engine, who, TOOL, **ask).text


async def test_a_covered_lesson_shows_in_the_substitutes_own_schedule(engine, flow):
    await scenarios.partly_assigned(flow)
    out = run(engine, "u-teacher2", TOOL, dataset="timetable", date_from=MON).text
    assert out.count("u-teacher2 dạy thay (tiết của u-teacher)") == 2 and "lớp 8A" in out
