"""GET /school và GET /timetable: khung tuần, giờ chuông, và ai thấy thay đổi nào ở từng giai đoạn của đơn.

Ca mẫu (tests/test_cards/scenarios.py): u-teacher (tổ Toán) nghỉ T2 23/11 (7A tiết 1, 2) và T3 24/11 (7B tiết 3)."""

import json
from datetime import UTC, date, datetime, time

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

from src.core import clock
from src.db.models import TimetableSlot, User
from tests.test_cards import scenarios

API = "/api/v1"
WEEK = "2026-11-23"
REASON = "Việc gia đình"

REQUESTER = ["u-teacher"]
SUBSTITUTE = ["u-teacher2"]
OUTSIDERS = ["u-teacher-van", "u-head-van", "u-head-nodept"]
PLANNERS = ["u-head", "u-bgh-a", "u-principal", "u-admin"]
EVERYONE = REQUESTER + SUBSTITUTE + OUTSIDERS + PLANNERS


@pytest.fixture(autouse=True)
def slots(timetable):
    timetable([*scenarios.SLOTS, ("u-teacher2", "8A", "Toán", 1, 4)])


@pytest.fixture
def week(client, auth):
    async def _get(who, week_of=WEEK, expect=200, **params):
        r = await client.get(f"{API}/timetable", params={"week_of": week_of, **params}, headers=auth(who))
        assert r.status_code == expect, r.text
        return r.json()

    return _get


@pytest.fixture
def at(monkeypatch):
    def _at(day, hhmm):
        local = datetime.combine(date.fromisoformat(day), time.fromisoformat(hhmm), clock.VN_TZ)
        monkeypatch.setattr(clock, "now", lambda: local.astimezone(UTC))

    return _at


def cells(body):
    return [(c["date"][-2:], c["period"], c["kind"], c["status"], c["teacher_id"], c["label"]) for c in body["changes"]]


async def expect_7a(week, viewers, wanted):
    for who in viewers:
        assert cells(await week(who, class_id="7A")) == wanted, who


WAITING = [("23", n, "leave", "pending", None, "Chờ duyệt") for n in (1, 2)]
PLANNED = [("23", n, "substitute", "proposed", "u-teacher2", "Đề xuất u-teacher2") for n in (1, 2)]
COVERED = [("23", n, "substitute", "committed", "u-teacher2", "u-teacher2 dạy thay") for n in (1, 2)]


# ---------- ai thấy gì ở từng giai đoạn ----------


@pytest.mark.parametrize("stage", ["draft", "changes_requested", "rejected"])
async def test_a_request_that_is_not_in_flight_changes_nothing(flow, week, stage):
    await getattr(scenarios, stage)(flow)
    await expect_7a(week, EVERYONE, [])


async def test_submitted_shows_as_waiting_to_the_requester_and_the_planners_only(flow, week):
    await scenarios.awaiting_approval(flow)
    await expect_7a(week, REQUESTER + PLANNERS, WAITING)
    await expect_7a(week, SUBSTITUTE + OUTSIDERS, [])


@pytest.mark.parametrize("stage", ["planned", "returned"])
async def test_the_plan_shows_to_planners_and_the_requester_still_sees_waiting(flow, week, stage):
    await getattr(scenarios, stage)(flow)
    await expect_7a(week, PLANNERS, PLANNED)
    await expect_7a(week, REQUESTER, WAITING)
    await expect_7a(week, SUBSTITUTE + OUTSIDERS, [])


@pytest.mark.parametrize("stage", ["planned", "returned", "partial"])
async def test_no_id_name_or_label_gives_a_planned_substitute_away(flow, week, engine, stage):
    """7A tiết 2 chỉ là dự kiến ở cả ba giai đoạn (ở `partial` là tiết giữ lại)."""
    with Session(engine) as s:
        s.get(User, "u-teacher2").name = "Người Được Dự Kiến"
        s.commit()
    await getattr(scenarios, stage)(flow)
    for who in REQUESTER + SUBSTITUTE + OUTSIDERS:
        for params in ({"class_id": "7A"}, {"teacher_id": "u-teacher"}):
            changes = [c for c in (await week(who, **params))["changes"] if c["period"] == 2]
            text = json.dumps(changes, ensure_ascii=False)
            assert "u-teacher2" not in text and "Dự Kiến" not in text, (who, params)
        assert 2 not in [c["period"] for c in (await week(who, teacher_id="u-teacher2"))["changes"]], who
    for who in PLANNERS:
        seen = next(c for c in (await week(who, teacher_id="u-teacher2"))["changes"] if c["period"] == 2)
        assert (seen["teacher_id"], seen["teacher_name"]) == ("u-teacher2", "Người Được Dự Kiến"), who


async def test_partly_approved_hides_the_held_period_from_everyone_but_the_planners(flow, week):
    await scenarios.partial(flow)
    held = ("23", 2, "substitute", "proposed", "u-teacher2", "Giữ lại, đề xuất u-teacher2")
    await expect_7a(week, PLANNERS, [COVERED[0], held])
    await expect_7a(week, REQUESTER, [COVERED[0], ("23", 2, "leave", "pending", None, "Chờ bố trí")])
    await expect_7a(week, SUBSTITUTE + OUTSIDERS, [COVERED[0]])


async def test_approved_shows_who_teaches_to_the_whole_school_and_open_periods_to_those_involved(flow, week):
    await scenarios.partly_assigned(flow)
    await expect_7a(week, EVERYONE, COVERED)
    for who in EVERYONE:
        wanted = [("24", 3, "leave", "pending", None, "Chờ bố trí")] if who in REQUESTER + PLANNERS else []
        assert cells(await week(who, class_id="7B")) == wanted, who


async def test_an_exemption_request_is_visible_only_to_the_requester_and_the_planners(flow, week):
    await scenarios.exemption(flow)
    asking = (*COVERED[0][:5], "u-teacher2 dạy thay, đang xin miễn")
    await expect_7a(week, REQUESTER + PLANNERS, [asking, COVERED[1]])
    await expect_7a(week, SUBSTITUTE + OUTSIDERS, COVERED)


async def test_finished_periods_stay_on_the_timetable(flow, week):
    await scenarios.completed(flow)
    await expect_7a(week, EVERYONE, COVERED)


async def test_a_withdrawn_request_leaves_the_timetable(flow, week):
    case = await scenarios.planned(flow)
    await flow.cancel(case)
    await expect_7a(week, EVERYONE, [])


async def test_a_leave_cancelled_after_approval_leaves_the_timetable(flow, week):
    case = await scenarios.cancel_requested(flow)
    await expect_7a(week, EVERYONE, COVERED)
    await flow._post(case, "/cancel-request/decision", "u-principal", {"action": "approve"}, 200)
    await expect_7a(week, EVERYONE, [])


async def test_makeup_shows_the_class_on_its_own_then_the_agreed_slot(flow, week, client, auth, at):
    await scenarios.makeup(flow)
    alone = [("23", n, "self_study", "committed", None, "Lớp tự học") for n in (1, 2)]
    await expect_7a(week, EVERYONE, alone)

    at("2026-11-23", "18:00")
    period_id = (await week("u-teacher", class_id="7A"))["changes"][0]["period_id"]
    r = await client.put(
        f"{API}/cover/periods/{period_id}/makeup-slot",
        json={"date": "2026-12-05", "period": 9},
        headers=auth("u-teacher"),
    )
    assert r.status_code == 200, r.text
    await expect_7a(week, EVERYONE, [(*alone[0][:5], "Lớp tự học, dạy bù 05/12"), alone[1]])
    for who in EVERYONE:
        for params in ({"class_id": "7A"}, {"teacher_id": "u-teacher"}):
            body = await week(who, "2026-12-05", **params)
            assert cells(body) == [("05", 9, "makeup", "committed", "u-teacher", "Dạy bù tiết ngày 23/11")], who
            assert body["days"][-1] == {"date": "2026-12-05", "holiday": None}
            assert body["periods"][-1]["period"] == 9


@pytest.mark.parametrize("stage", ["planned", "partial", "exemption", "completed"])
async def test_the_leave_type_and_reason_are_never_sent(flow, week, stage):
    await getattr(scenarios, stage)(flow)
    for who in EVERYONE:
        text = json.dumps(await week(who, teacher_id="u-teacher"), ensure_ascii=False)
        assert REASON not in text and "annual" not in text and "Nghỉ phép" not in text


# ---------- lịch của một giáo viên, tên, trường khác ----------


async def test_a_substitute_finds_the_cover_on_their_own_timetable(flow, week):
    await scenarios.partly_assigned(flow)
    body = await week("u-teacher2", teacher_id="u-teacher2")
    assert [(s["class_id"], s["period"]) for s in body["slots"]] == [("8A", 4)]
    assert [(c["class_id"], c["period"], c["absent_teacher_id"]) for c in body["changes"]] == [
        ("7A", 1, "u-teacher"),
        ("7A", 2, "u-teacher"),
    ]


async def test_names_come_with_the_ids_and_nothing_else_about_people(flow, week, engine):
    with Session(engine) as s:
        s.get(User, "u-teacher").name, s.get(User, "u-teacher2").name = "Cô Mẫu Một", "Thầy {Mẫu} Hai"
        s.commit()
    await scenarios.partly_assigned(flow)
    body = await week("u-teacher-van", class_id="7A")
    assert {s["teacher_name"] for s in body["slots"]} == {"Cô Mẫu Một"}
    change = body["changes"][0]
    assert (change["absent_teacher_name"], change["teacher_name"]) == ("Cô Mẫu Một", "Thầy {Mẫu} Hai")
    assert change["label"] == "Thầy {Mẫu} Hai dạy thay"
    waiting = (await week("u-teacher", class_id="7B"))["changes"][0]
    assert (waiting["teacher_id"], waiting["teacher_name"]) == (None, None)
    text = json.dumps(body, ensure_ascii=False)
    assert "@" not in text and "campus" not in text and "dept" not in text


async def test_another_school_gets_an_empty_week(flow, week):
    await scenarios.partly_assigned(flow)
    for params in ({"class_id": "7A"}, {"teacher_id": "u-teacher"}, {"teacher_id": "u-teacher2"}):
        body = await week("u-principal-t2", **params)
        assert body["slots"] == [] and body["changes"] == []


# ---------- khung tuần ----------


async def test_the_week_starts_on_monday_and_lists_the_slots_by_day(week):
    body = await week("u-teacher-van", "2026-11-26", teacher_id="u-teacher")
    assert body["week_start"] == "2026-11-23"
    assert [(s["date"], s["period"], s["class_id"], s["subject"]) for s in body["slots"]] == [
        ("2026-11-23", 1, "7A", "Toán"),
        ("2026-11-23", 2, "7A", "Toán"),
        ("2026-11-24", 3, "7B", "Toán"),
    ]
    assert [d["date"] for d in body["days"]] == ["2026-11-23", "2026-11-24"]
    assert [p["period"] for p in body["periods"]] == [1, 2, 3, 4]


async def test_a_timetable_that_changes_mid_week_gives_each_day_the_one_in_force(week, engine):
    old, new = (date(2026, 9, 1), date(2026, 11, 25)), (date(2026, 11, 26), None)
    with Session(engine) as s:
        s.add_all(
            TimetableSlot(
                id=f"{subject}-{weekday}",
                tenant_id="t1",
                teacher_id="u-teacher3",
                class_id="9A",
                subject=subject,
                weekday=weekday,
                period=1,
                valid_from=valid[0],
                valid_to=valid[1],
            )
            for subject, valid in (("Cũ", old), ("Mới", new))
            for weekday in (1, 4)
        )
        s.commit()
    body = await week("u-teacher3", class_id="9A")
    assert [(x["date"], x["subject"]) for x in body["slots"]] == [("2026-11-23", "Cũ"), ("2026-11-26", "Mới")]


async def test_a_holiday_is_named_and_has_no_lessons(week, timetable):
    timetable([("u-teacher3", "9A", "Toán", 4, 1), ("u-teacher3", "9A", "Toán", 1, 1)])
    body = await week("u-teacher3", "2026-01-01", class_id="9A")
    assert next(d for d in body["days"] if d["date"] == "2026-01-01")["holiday"]
    assert [s["date"] for s in body["slots"]] == ["2025-12-29"]


async def test_bell_times_follow_the_season_of_the_week_asked_for(week, timetable):
    timetable([("u-teacher3", "9A", "Toán", 1, 6)])
    winter = (await week("u-teacher", class_id="9A"))["periods"]
    summer = (await week("u-teacher", "2026-09-07", class_id="9A"))["periods"]
    first = {"period": 1, "session": "morning", "label": "Tiết 1", "short": "1"}
    assert winter[0] == {**first, "starts_at": "06:45", "ends_at": "07:30"}
    assert summer[0] == {**first, "starts_at": "07:00", "ends_at": "07:45"}
    afternoon = {"period": 6, "session": "afternoon", "label": "Chiều · Tiết 1", "short": "C1"}
    assert winter[-1] == {**afternoon, "starts_at": "14:00", "ends_at": "14:45"}


@pytest.mark.parametrize("params", [{}, {"class_id": "7A", "teacher_id": "u-teacher"}, {"class_id": ""}])
async def test_exactly_one_of_class_and_teacher_is_required(week, params):
    assert (await week("u-teacher", expect=400, **params))["error"]["code"] == "validation_failed"


@pytest.mark.parametrize("week_of", ["9999-12-31", "0001-01-01", "hôm nay"])
async def test_a_date_out_of_range_is_a_client_error(week, week_of):
    await week("u-teacher", week_of, expect=400, class_id="7A")


async def test_the_number_of_queries_does_not_grow_with_the_slots_or_the_cases(flow, week, engine, timetable):
    seen = []

    def count(_conn, _cur, statement, *_):
        seen.append(statement)

    await scenarios.partly_assigned(flow)
    event.listen(engine, "before_cursor_execute", count)
    await week("u-head", class_id="7A")
    one_case = len(seen)
    for who, period in (("u-teacher3", 4), ("u-teacher-b", 5)):
        timetable([(who, "7A", "Toán", weekday, period) for weekday in range(1, 6)])
        await flow.submit(await flow._create(who), who)
    seen.clear()
    body = await week("u-head", class_id="7A")
    event.remove(engine, "before_cursor_execute", count)
    assert len({c["case_id"] for c in body["changes"]}) == 3
    assert len(seen) == one_case


# ---------- GET /school ----------


async def test_school_describes_the_callers_own_school(client, auth, timetable, at):
    timetable([("u-teacher3", "10A", "Toán", 3, 6)])
    at("2026-12-03", "08:05")
    for who in EVERYONE:
        r = await client.get(f"{API}/school", headers=auth(who))
        assert r.status_code == 200, r.text
    body = r.json()
    assert (body["now"], body["today"]) == ("2026-12-03T08:05:00+07:00", "2026-12-03")
    assert body["name"] == "Trường THCS (mẫu)"
    assert (body["days"], body["classes"]) == ([1, 2, 3], ["7A", "7B", "8A", "10A"])
    assert [(p["period"], p["starts_at"]) for p in body["periods"]][-2:] == [(4, "09:15"), (6, "14:00")]
    assert {"code": "sick", "name": "Nghỉ ốm"} in body["leave_types"]
    assert {"code": "principal", "label": "Hiệu trưởng"} in body["roles"]
    assert body["assistant_enabled"] is False
    other = (await client.get(f"{API}/school", headers=auth("u-teacher-t2"))).json()
    assert other["classes"] == []


async def test_both_need_a_signed_in_user(client):
    assert (await client.get(f"{API}/school")).status_code == 401
    assert (await client.get(f"{API}/timetable", params={"week_of": WEEK, "class_id": "7A"})).status_code == 401
