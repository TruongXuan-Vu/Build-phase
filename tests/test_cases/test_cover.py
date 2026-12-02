"""Dạy thay theo giờ (giao diện v2): lời nhờ tiết chưa gấp, xin miễn, trạng thái theo giờ chuông, báo vắng, lớp tự học,
hẹn dạy bù, "Việc cần trả lời" và "Tiết cần người". Đồng hồ giả lập qua `clock.now` (giờ chuông mặc định của bản thử)."""

from datetime import UTC, date, datetime, time, timedelta

import pytest
import pytest_asyncio

from src.core import bell, clock

API = "/api/v1/cover"
WED, THU = "2026-12-02", "2026-12-03"  # hôm nay là thứ Tư 02/12/2026

# u-teacher (tổ Toán) nghỉ thứ Tư và thứ Năm: T4 tiết 1 lớp 6A, T4 tiết 3 lớp 7A, T5 tiết 2 lớp 6A
SLOTS = [
    ("u-teacher", "6A", "Toán", 3, 1),
    ("u-teacher", "7A", "Toán", 3, 3),
    ("u-teacher", "6A", "Toán", 4, 2),
    ("u-teacher3", "6A", "Văn", 1, 2),  # lớp 6A bận thứ Hai tiết 2 (người khác dạy)
]


@pytest.fixture
def at(monkeypatch, set_today):
    """Đặt "bây giờ" theo giờ Việt Nam: at("08:00") (hôm nay) hoặc at("07:46", "2026-12-03")."""

    def _at(hhmm: str, day: str = WED):
        local = datetime.combine(date.fromisoformat(day), time.fromisoformat(hhmm), clock.VN_TZ)
        monkeypatch.setattr(clock, "now", lambda: local.astimezone(UTC))
        set_today(day)

    _at("08:00")
    return _at


@pytest_asyncio.fixture
async def case3(flow, timetable, at):
    """Ca đã duyệt của u-teacher với 3 tiết open: p1 = T4 tiết 1 (đã qua lúc 08:00), p3 = T4 tiết 3, p5 = T5 tiết 2."""
    timetable(SLOTS)
    case = await flow.to_awaiting_substitute(date_from=WED, date_to=THU)
    detail = await flow.get(case)
    p1, p3, p5 = (p["id"] for p in detail["periods"])
    return detail, p1, p3, p5


def code(r):
    return r.json()["error"]["code"]


async def ask(client, auth, period_id, teacher="u-teacher2", who="u-head"):
    return await client.post(f"{API}/requests", json={"period_id": period_id, "teacher_id": teacher}, headers=auth(who))


async def get(client, auth, path, who):
    r = await client.get(f"{API}{path}", headers=auth(who))
    assert r.status_code == 200, r.text
    return r.json()


def period_status(detail, pid):
    return next(p for p in detail["periods"] if p["id"] == pid)


# ---------- giờ chuông ----------


def test_default_bell_is_the_prototype_schedule_and_can_be_overridden():
    assert bell.DEFAULT_BELL[1] == (time(7, 0), time(7, 45))
    assert bell.DEFAULT_BELL[6] == (time(13, 30), time(14, 15))
    assert bell.parse_bell("") == bell.DEFAULT_BELL
    assert bell.parse_bell("1=06:45-07:30; 2=07:35-08:20") == {1: (time(6, 45), time(7, 30)), 2: (time(7, 35), time(8, 20))}
    with pytest.raises(ValueError):
        bell.parse_bell("1=07:45-07:00")


def test_phase_follows_the_bell():
    day = date(2026, 12, 2)

    def now(hhmm):
        return datetime.combine(day, time.fromisoformat(hhmm), clock.VN_TZ)

    assert bell.phase(day, 1, now("06:59")) == bell.UPCOMING
    assert bell.phase(day, 1, now("07:00")) == bell.IN_PROGRESS
    assert bell.phase(day, 1, now("07:44")) == bell.IN_PROGRESS
    assert bell.phase(day, 1, now("07:45")) == bell.FINISHED


# ---------- lời nhờ (tiết chưa gấp) ----------


async def test_a_period_today_is_assigned_directly_not_asked(client, auth, case3):
    _, _, p3, _ = case3
    r = await ask(client, auth, p3)
    assert r.status_code == 409, r.text


async def test_ask_then_accept_assigns_the_period_and_deadline_is_capped_at_the_bell(client, auth, flow, case3):
    detail, _, _, p5 = case3
    r = await ask(client, auth, p5)
    assert r.status_code == 201, r.text
    req = r.json()
    # 24 giờ sau 08:00 thứ Tư là 08:00 thứ Năm, muộn hơn giờ vào tiết 2 (07:50) nên hạn là 07:50 thứ Năm
    assert datetime.fromisoformat(req["deadline_at"]) == datetime(2026, 12, 3, 7, 50, tzinfo=clock.VN_TZ)
    todo = await get(client, auth, "/todo", "u-teacher2")
    assert [(t["kind"], t["period"]["id"]) for t in todo] == [("cover_request", p5)]

    r = await client.post(f"{API}/requests/{req['id']}/accept", headers=auth("u-teacher2"))
    assert r.status_code == 200, r.text
    after = period_status(r.json(), p5)
    assert (after["status"], after["teacher_id"]) == ("assigned", "u-teacher2")
    assert await get(client, auth, "/todo", "u-teacher2") == []
    audit = await flow.audit(detail)
    assert audit[-1]["action"] == "cover.accept" and audit[-1]["actor_id"] == "u-teacher2"


async def test_only_one_pending_request_per_period(client, auth, case3):
    _, _, _, p5 = case3
    assert (await ask(client, auth, p5)).status_code == 201
    assert (await ask(client, auth, p5, teacher="u-teacher3")).status_code == 409


async def test_only_the_asked_teacher_can_answer(client, auth, case3):
    _, _, _, p5 = case3
    req = (await ask(client, auth, p5)).json()
    r = await client.post(f"{API}/requests/{req['id']}/accept", headers=auth("u-teacher3"))
    assert r.status_code == 404


async def test_decline_needs_a_reason_and_returns_the_period_to_the_head(client, auth, case3):
    _, _, _, p5 = case3
    req = (await ask(client, auth, p5)).json()
    r = await client.post(f"{API}/requests/{req['id']}/decline", json={"reason": "   "}, headers=auth("u-teacher2"))
    assert r.status_code == 400 and code(r) == "validation_failed"
    r = await client.post(
        f"{API}/requests/{req['id']}/decline", json={"reason": "Trùng lịch họp"}, headers=auth("u-teacher2")
    )
    assert r.status_code == 200 and r.json()["status"] == "declined"
    item = next(o for o in await get(client, auth, "/open-periods", "u-head") if o["period"]["id"] == p5)
    assert item["pending_request"] is None
    assert (item["reopened"]["kind"], item["reopened"]["reason"]) == ("declined", "Trùng lịch họp")


async def test_an_overdue_request_expires_and_the_period_needs_someone_again(client, auth, at, case3):
    _, _, _, p5 = case3
    req = (await ask(client, auth, p5)).json()
    at("07:50", THU)  # đúng hạn trả lời
    assert await get(client, auth, "/todo", "u-teacher2") == []
    item = next(o for o in await get(client, auth, "/open-periods", "u-head") if o["period"]["id"] == p5)
    assert item["pending_request"] is None and item["reopened"]["kind"] == "expired"
    r = await client.post(f"{API}/requests/{req['id']}/accept", headers=auth("u-teacher2"))
    assert r.status_code == 409


# ---------- xin miễn ----------


async def test_withdraw_with_reason_reopens_the_period_for_the_head(client, auth, flow, case3):
    detail, _, _, p5 = case3
    req = (await ask(client, auth, p5)).json()
    await client.post(f"{API}/requests/{req['id']}/accept", headers=auth("u-teacher2"))
    r = await client.post(f"{API}/periods/{p5}/withdraw", json={"reason": "  "}, headers=auth("u-teacher2"))
    assert r.status_code == 400
    r = await client.post(f"{API}/periods/{p5}/withdraw", json={"reason": "Con ốm"}, headers=auth("u-teacher2"))
    assert r.status_code == 200, r.text
    assert period_status(r.json(), p5)["status"] == "open"
    assert r.json()["state"] == "awaiting_substitute"
    item = next(o for o in await get(client, auth, "/open-periods", "u-head") if o["period"]["id"] == p5)
    assert (item["reopened"]["kind"], item["reopened"]["reason"]) == ("withdrawn", "Con ốm")
    # Người nghỉ không thấy lý do xin miễn qua nhật ký
    mine = [a for a in await flow.audit(detail, who="u-teacher") if a["action"] == "case.request_exemption"]
    assert mine and "reason" not in mine[0]["tool_result"]


async def test_only_the_current_substitute_can_withdraw(client, auth, flow, case3):
    detail, _, _, p5 = case3
    await flow.assign_periods(detail, [{"period_id": p5, "teacher_id": "u-teacher2"}])
    r = await client.post(f"{API}/periods/{p5}/withdraw", json={"reason": "x"}, headers=auth("u-teacher3"))
    assert r.status_code == 404  # người khác không xem được ca


# ---------- theo giờ: tự ghi đã dạy, báo vắng, lớp tự học ----------


async def test_today_status_follows_the_bell_and_finished_periods_are_auto_marked_taught(
    client, auth, flow, at, case3
):
    detail, _, p3, _ = case3
    await flow.assign_periods(detail, [{"period_id": p3, "teacher_id": "u-teacher2"}])  # tiết 3: 08:50-09:35

    async def show():
        rows = await get(client, auth, "/today", "u-head")
        return next(x["display"] for x in rows if x["period"]["id"] == p3)

    assert await show() == "upcoming"
    at("09:00")
    assert await show() == "in_progress"
    at("09:35")
    assert await show() == "taught"
    after = await flow.get(detail)
    assert period_status(after, p3)["status"] == "done"
    auto = [a for a in await flow.audit(detail) if a["action"] == "case.auto_done"]
    assert len(auto) == 1 and auto[0]["actor_id"] is None
    assert auto[0]["tool_result"]["periods"][0]["teacher_id"] == "u-teacher2"


async def test_head_reports_the_substitute_absent_and_the_period_needs_someone_again(client, auth, flow, case3):
    detail, _, p3, p5 = case3
    detail = await flow.assign_periods(detail, [{"period_id": p3, "teacher_id": "u-teacher2"}])
    detail = await flow.assign_periods(detail, [{"period_id": p5, "teacher_id": "u-teacher3"}])
    r = await client.post(f"{API}/periods/{p5}/no-show", headers=auth("u-head"))
    assert r.status_code == 409  # tiết ngày mai: không báo vắng được
    r = await client.post(f"{API}/periods/{p3}/no-show", headers=auth("u-teacher2"))
    assert r.status_code == 403
    r = await client.post(f"{API}/periods/{p3}/no-show", headers=auth("u-head"))
    assert r.status_code == 200, r.text
    assert period_status(r.json(), p3)["status"] == "open"
    first = (await get(client, auth, "/open-periods", "u-head"))[0]
    assert first["period"]["id"] == p3 and first["urgent"] and first["reopened"]["kind"] == "no_show"


async def test_self_study_only_for_a_passed_period_and_it_then_needs_a_makeup(client, auth, case3):
    _, p1, p3, _ = case3
    r = await client.post(f"{API}/periods/{p3}/self-study", headers=auth("u-head"))
    assert r.status_code == 409  # tiết 3 chưa qua lúc 08:00
    r = await client.post(f"{API}/periods/{p1}/self-study", headers=auth("u-head"))
    assert r.status_code == 200, r.text
    assert period_status(r.json(), p1)["status"] == "makeup"
    todo = await get(client, auth, "/todo", "u-teacher")
    assert ("makeup_unscheduled", p1) in [(t["kind"], t["period"]["id"]) for t in todo]


async def test_open_periods_are_sorted_by_urgency(client, auth, case3):
    _, p1, p3, p5 = case3
    rows = await get(client, auth, "/open-periods", "u-head")
    assert [r["period"]["id"] for r in rows] == [p3, p1, p5]  # hôm nay chưa qua -> đã qua -> ngày mai
    assert (rows[0]["urgent"], rows[1]["passed"], rows[2]["urgent"]) == (True, True, False)
    assert (await get(client, auth, "/open-periods", "u-head-van")) == []  # khác tổ


async def test_a_period_already_asked_sorts_after_those_nobody_was_asked_for(client, auth, flow, timetable, case3):
    _, p1, p3, p5 = case3
    timetable([("u-teacher3", "8A", "Toán", 4, 1)])  # tiết 1 thứ Năm: vào sớm hơn p5 (tiết 2)
    other = await flow.to_awaiting_substitute(owner="u-teacher3", date_from=THU, date_to=THU)
    [q] = [p["id"] for p in (await flow.get(other))["periods"]]
    assert [r["period"]["id"] for r in await get(client, auth, "/open-periods", "u-head")] == [p3, p1, q, p5]
    assert (await ask(client, auth, q)).status_code == 201
    rows = await get(client, auth, "/open-periods", "u-head")
    assert [r["period"]["id"] for r in rows] == [p3, p1, p5, q]  # đã nhờ, đang chờ trả lời: xuống cuối
    assert rows[-1]["pending_request"]["teacher_id"] == "u-teacher2"


# ---------- dạy bù ----------


async def test_makeup_options_are_after_the_leave_and_free_for_teacher_and_class(client, auth, at, case3):
    _, p1, _, _ = case3
    await client.post(f"{API}/periods/{p1}/self-study", headers=auth("u-head"))
    opts = await get(client, auth, f"/periods/{p1}/makeup-options", "u-teacher")
    assert opts
    slots = {(date.fromisoformat(o["date"]), o["period"]) for o in opts}
    assert all(d > date(2026, 12, 3) for d, _ in slots)  # sau ngày nghỉ (nghỉ tới thứ Năm)
    assert (date(2026, 12, 7), 1) in slots  # thứ Hai tuần sau tiết 1: cả hai trống
    assert (date(2026, 12, 7), 2) not in slots  # lớp 6A có tiết khác
    assert (date(2026, 12, 9), 1) not in slots  # giáo viên có tiết của mình (thứ Tư tiết 1)


async def test_set_and_change_makeup_slot_then_auto_mark_made_up(client, auth, flow, at, case3):
    detail, p1, _, _ = case3
    await client.post(f"{API}/periods/{p1}/self-study", headers=auth("u-head"))
    url = f"{API}/periods/{p1}/makeup-slot"
    r = await client.put(url, json={"date": "2026-12-07", "period": 2}, headers=auth("u-teacher"))
    assert r.status_code == 400  # lớp không trống
    r = await client.put(url, json={"date": "2026-12-03", "period": 4}, headers=auth("u-teacher"))
    assert r.status_code == 400  # còn trong ngày nghỉ
    r = await client.put(url, json={"date": "2026-12-07", "period": 1}, headers=auth("u-teacher2"))
    assert r.status_code == 404  # người ngoài ca
    r = await client.put(url, json={"date": "2026-12-07", "period": 1}, headers=auth("u-teacher"))
    assert r.status_code == 200 and (r.json()["makeup_date"], r.json()["makeup_period"]) == ("2026-12-07", 1)
    r = await client.put(url, json={"date": "2026-12-07", "period": 3}, headers=auth("u-teacher"))  # đổi giờ
    assert r.status_code == 200 and r.json()["makeup_period"] == 3
    todo = await get(client, auth, "/todo", "u-teacher")
    assert "makeup_unscheduled" not in [t["kind"] for t in todo]

    at("09:34", "2026-12-07")
    await get(client, auth, "/today", "u-teacher")
    assert period_status(await flow.get(detail), p1)["status"] == "makeup"
    at("09:35", "2026-12-07")
    await get(client, auth, "/today", "u-teacher")
    assert period_status(await flow.get(detail), p1)["status"] == "done"


# ---------- việc cần trả lời ----------


async def test_todo_lists_periods_without_a_handover_note(client, auth, case3):
    _, p1, p3, p5 = case3
    todo = await get(client, auth, "/todo", "u-teacher")
    missing = [t["period"]["id"] for t in todo if t["kind"] == "handover_missing"]
    assert missing == [p1, p3, p5]  # mọi tiết hôm nay trở đi chưa có ghi chú
    assert await get(client, auth, "/todo", "u-teacher2") == []


def test_reply_deadline_is_configurable(monkeypatch):
    from src.config import Settings

    monkeypatch.setenv("COVER_REPLY_HOURS", "6")
    assert Settings().cover_reply_hours == 6
    assert timedelta(hours=Settings().cover_reply_hours) == timedelta(hours=6)
