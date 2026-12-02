"""Dạy thay theo giờ (giao diện v2): tổ trưởng PHÂN CÔNG (tiết hôm nay có hiệu lực ngay; tiết ngày khác người được phân
công xác nhận hoặc từ chối kèm lý do chậm nhất 24 giờ trước giờ vào tiết), xin miễn, giờ chuông thật theo mùa, tự ghi
đã dạy, báo vắng, lớp tự học, hẹn dạy bù, "Việc cần trả lời" và "Tiết cần người".

Đồng hồ giả lập qua `clock.now`. Hôm nay là thứ Tư 02/12/2026 (mùa đông): tiết 1 06:45-07:30, tiết 2 07:35-08:20,
tiết 3 08:25-09:10, tiết 4 09:15-10:00, tiết 5 10:05-10:50; chiều tiết 6 từ 14:00."""

from datetime import UTC, date, datetime, time

import pytest
import pytest_asyncio
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from src.core import bell, clock
from src.core.errors import VersionConflict
from src.core.labels import audit_action_label
from src.db.models import CasePeriod, SubstituteProposal
from src.services import cover

API = "/api/v1/cover"
WED, THU, FRI = "2026-12-02", "2026-12-03", "2026-12-04"
NEXT_MON = "2026-12-07"

# u-teacher (tổ Toán) nghỉ thứ Tư tới thứ Sáu: T4 tiết 1 lớp 6A, T4 tiết 3 lớp 7A, T5 tiết 2 lớp 6A, T6 tiết 4 lớp 7A
SLOTS = [
    ("u-teacher", "6A", "Toán", 3, 1),
    ("u-teacher", "7A", "Toán", 3, 3),
    ("u-teacher", "6A", "Toán", 4, 2),
    ("u-teacher", "7A", "Toán", 5, 4),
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
async def case4(flow, timetable, at):
    """Ca đã duyệt của u-teacher với 4 tiết open: p1 = T4 tiết 1 (đã qua lúc 08:00), p3 = T4 tiết 3 (hôm nay, chưa
    vào), p5 = T5 tiết 2 (07:35 ngày mai: gần hơn 24 giờ), pf = T6 tiết 4 (09:15 thứ Sáu: còn hạn trả lời)."""
    timetable(SLOTS)
    case = await flow.to_awaiting_substitute(date_from=WED, date_to=FRI)
    detail = await flow.get(case)
    p1, p3, p5, pf = (p["id"] for p in detail["periods"])
    return detail, p1, p3, p5, pf


def code(r):
    return r.json()["error"]["code"]


async def get(client, auth, path, who):
    r = await client.get(f"{API}{path}", headers=auth(who))
    assert r.status_code == 200, r.text
    return r.json()


async def act(client, auth, period_id, what, who, reason=None):
    body = None if reason is None else {"reason": reason}
    return await client.post(f"{API}/periods/{period_id}/{what}", json=body, headers=auth(who))


def period_of(detail, pid):
    return next(p for p in detail["periods"] if p["id"] == pid)


def vn(day: str, hhmm: str) -> datetime:
    return datetime.combine(date.fromisoformat(day), time.fromisoformat(hhmm), clock.VN_TZ)


# ---------- giờ chuông thật theo mùa ----------


def test_winter_bell_has_ten_periods_45_minutes_with_5_minute_breaks():
    winter = bell.schedule_for(date(2026, 12, 2))
    assert sorted(winter) == list(range(1, 11))  # trước đây chỉ có 8 tiết
    assert winter[1] == (time(6, 45), time(7, 30))
    assert winter[2] == (time(7, 35), time(8, 20))
    assert winter[5] == (time(10, 5), time(10, 50))
    assert winter[6] == (time(14, 0), time(14, 45))
    assert winter[9] == (time(16, 30), time(17, 15))
    assert winter[10] == (time(17, 20), time(18, 5))


def test_summer_morning_starts_at_7_and_the_season_boundaries_are_inclusive():
    summer = bell.schedule_for(date(2026, 5, 4))
    assert summer[1] == (time(7, 0), time(7, 45)) and summer[5] == (time(10, 20), time(11, 5))
    assert summer[6] == (time(14, 0), time(14, 45))  # buổi chiều không đổi theo mùa
    assert bell.schedule_for(date(2026, 11, 1))[1][0] == time(6, 45)
    assert bell.schedule_for(date(2026, 10, 31))[1][0] == time(7, 0)
    assert bell.schedule_for(date(2027, 3, 31))[1][0] == time(6, 45)
    assert bell.schedule_for(date(2027, 4, 1))[1][0] == time(7, 0)


def test_bell_is_configurable_and_rejects_bad_values():
    from src.config import Settings

    cfg = bell.config_from_settings(
        Settings(bell_morning_start_winter="07:15", bell_winter_from="12-01", bell_winter_to="02-28")
    )
    assert bell.schedule_for(date(2026, 12, 2), cfg)[1] == (time(7, 15), time(8, 0))
    assert bell.schedule_for(date(2026, 11, 30), cfg)[1] == (time(7, 0), time(7, 45))  # tháng 11 thành mùa hè
    with pytest.raises(ValueError):
        bell.config_from_settings(Settings(bell_afternoon_start="2 giờ"))
    with pytest.raises(ValueError):  # buổi chiều vào trước khi buổi sáng tan
        bell.schedule_for(date(2026, 12, 2), bell.config_from_settings(Settings(bell_afternoon_start="10:00")))


def test_bell_check_covers_both_seasons_not_only_today():
    """Review: khởi động chỉ dựng giờ chuông của HÔM NAY. Giờ mùa hè sai (sáng 12:00 tràn qua 14:00) lọt qua vào tháng
    12, rồi mọi phân công tiết mùa hè (tính hạn trả lời) lỗi 500."""
    from src.config import Settings

    cfg = bell.config_from_settings(Settings(bell_morning_start_summer="12:00"))
    bell.schedule_for(date(2026, 12, 2), cfg)  # mùa đông vẫn dựng được: kiểm theo hôm nay thì lọt
    with pytest.raises(ValueError, match="BELL_"):
        bell.check_config(cfg)
    with pytest.raises(ValueError, match="BELL_"):  # mùa đông sai, kiểm vào mùa hè cũng phải bắt được
        bell.check_config(bell.config_from_settings(Settings(bell_morning_start_winter="12:00")))
    bell.check_config(bell.config_from_settings(Settings()))


async def test_app_refuses_to_start_with_a_wrong_bell_for_the_other_season(monkeypatch, set_today):
    from src.config import get_settings
    from src.main import app

    set_today(WED)  # tháng 12: mùa đông
    monkeypatch.setenv("BELL_MORNING_START_SUMMER", "12:00")
    get_settings.cache_clear()
    try:
        with pytest.raises(ValueError, match="BELL_"):
            async with app.router.lifespan_context(app):
                pass
    finally:
        monkeypatch.delenv("BELL_MORNING_START_SUMMER")
        get_settings.cache_clear()


def test_phase_follows_the_bell():
    day = date(2026, 12, 2)

    def now(hhmm):
        return datetime.combine(day, time.fromisoformat(hhmm), clock.VN_TZ)

    assert bell.phase(day, 1, now("06:44")) == bell.UPCOMING
    assert bell.phase(day, 1, now("06:45")) == bell.IN_PROGRESS
    assert bell.phase(day, 1, now("07:29")) == bell.IN_PROGRESS
    assert bell.phase(day, 1, now("07:30")) == bell.FINISHED
    assert bell.phase(day, 9, now("16:00")) == bell.UPCOMING  # tiết 9 có giờ thật, không còn "kéo dài cả ngày"


async def test_a_period_missing_from_the_bell_is_never_auto_marked_taught(client, auth, flow, timetable, at):
    timetable([("u-teacher", "9A", "Toán", 3, 11)])  # tiết 11: không có trong giờ chuông
    case = await flow.to_awaiting_substitute(date_from=WED, date_to=WED)
    [p11] = [p["id"] for p in (await flow.get(case))["periods"]]
    await flow.assign_periods(await flow.get(case), [{"period_id": p11, "teacher_id": "u-teacher2"}])
    at("08:00", THU)  # hôm sau: trước đây bị tự ghi "đã dạy" vì tiết ngoài giờ chuông coi như hết lúc 23:59:59
    await get(client, auth, "/today", "u-head")
    assert period_of(await flow.get(case), p11)["status"] == "assigned"


# ---------- phân công: tiết hôm nay ----------


async def test_assigning_a_period_today_takes_effect_now_and_needs_no_reply(client, auth, flow, case4):
    detail, _, p3, _, _ = case4
    after = await flow.assign_periods(detail, [{"period_id": p3, "teacher_id": "u-teacher2"}])
    row = period_of(after, p3)
    assert (row["status"], row["teacher_id"], row["respond_by"]) == ("assigned", "u-teacher2", None)
    todo = await get(client, auth, "/todo", "u-teacher2")
    assert [(t["kind"], t["period"]["id"], t["assignment"]["needs_reply"]) for t in todo] == [
        ("cover_assignment", p3, False)
    ]  # được báo ngay, không chờ xác nhận
    assert (await act(client, auth, p3, "confirm", "u-teacher2")).status_code == 409
    assert (await act(client, auth, p3, "decline", "u-teacher2", "Bận")).status_code == 409


async def test_a_period_less_than_24_hours_away_also_takes_effect_without_reply(client, auth, flow, case4):
    detail, _, _, p5, _ = case4  # thứ Năm 07:35, bây giờ thứ Tư 08:00: hạn 24 giờ trước đã qua
    after = await flow.assign_periods(detail, [{"period_id": p5, "teacher_id": "u-teacher2"}])
    assert period_of(after, p5)["respond_by"] is None
    r = await act(client, auth, p5, "decline", "u-teacher2", "Bận")
    assert r.status_code == 409
    # Review: tiết sáng mai không phải "hôm nay" nên trước đây bị bỏ khỏi /todo: không ai báo cho người được phân công
    todo = await get(client, auth, "/todo", "u-teacher2")
    assert [(t["kind"], t["period"]["id"], t["assignment"]["needs_reply"]) for t in todo] == [
        ("cover_assignment", p5, False)
    ]


async def test_reassigning_after_the_reply_window_closed_still_tells_the_new_assignee(client, auth, flow, at, case4):
    """Từ chối rồi tổ trưởng phân công lại SAU khi hạn 24 giờ đã đóng: phân công có hiệu lực ngay, người mới phải thấy
    ở "Việc cần trả lời" (chỉ báo, không cần trả lời)."""
    detail, _, _, _, pf = case4
    await flow.assign_periods(detail, [{"period_id": pf, "teacher_id": "u-teacher2"}])
    assert (await act(client, auth, pf, "decline", "u-teacher2", "Họp chuyên môn")).status_code == 200
    at("10:00", THU)  # thứ Sáu tiết 4 vào 09:15: hạn trả lời đã qua
    after = await flow.assign_periods(await flow.get(detail), [{"period_id": pf, "teacher_id": "u-teacher3"}])
    assert period_of(after, pf)["respond_by"] is None
    todo = await get(client, auth, "/todo", "u-teacher3")
    assert [(t["kind"], t["period"]["id"], t["assignment"]["needs_reply"]) for t in todo] == [
        ("cover_assignment", pf, False)
    ]


def test_reply_deadline_is_none_for_a_period_today_whatever_the_configured_hours():
    """Review: COVER_DECLINE_HOURS=0 (hoặc 2 cho tiết 14:00) làm tiết hôm nay có hạn từ chối; tiết gấp phải có hiệu lực
    ngay. Tiết ngày khác vẫn theo số giờ cấu hình."""
    now = vn(WED, "08:00")
    assert bell.reply_deadline(date(2026, 12, 2), 3, now, hours=0) is None
    assert bell.reply_deadline(date(2026, 12, 2), 6, now, hours=2) is None
    assert bell.reply_deadline(date(2026, 12, 3), 2, now, hours=2) == vn(THU, "05:35")


async def test_with_zero_decline_hours_a_period_today_still_cannot_be_declined(monkeypatch, client, auth, flow, case4):
    from src.config import get_settings

    detail, _, p3, _, _ = case4
    monkeypatch.setenv("COVER_DECLINE_HOURS", "0")
    get_settings.cache_clear()
    try:
        after = await flow.assign_periods(detail, [{"period_id": p3, "teacher_id": "u-teacher2"}])
        assert period_of(after, p3)["respond_by"] is None
        assert (await act(client, auth, p3, "decline", "u-teacher2", "Bận")).status_code == 409
    finally:
        monkeypatch.delenv("COVER_DECLINE_HOURS")
        get_settings.cache_clear()


async def test_the_old_ask_endpoints_are_gone(client, auth, case4):
    _, _, _, _, pf = case4
    r = await client.post(f"{API}/requests", json={"period_id": pf, "teacher_id": "u-teacher2"}, headers=auth("u-head"))
    assert r.status_code in (404, 405)


# ---------- phân công: tiết ngày khác (xác nhận / từ chối) ----------


async def test_a_future_period_is_assigned_at_once_with_a_reply_deadline_24_hours_before_the_bell(
    client, auth, flow, case4
):
    detail, _, _, _, pf = case4
    after = await flow.assign_periods(detail, [{"period_id": pf, "teacher_id": "u-teacher2"}])
    row = period_of(after, pf)
    assert (row["status"], row["teacher_id"]) == ("assigned", "u-teacher2")  # đã là người dạy, không chờ
    # thứ Sáu tiết 4 vào 09:15 -> hạn 09:15 thứ Năm (24 giờ trước), không phải giờ vào tiết
    assert datetime.fromisoformat(row["respond_by"]) == vn(THU, "09:15")
    todo = await get(client, auth, "/todo", "u-teacher2")
    item = next(t for t in todo if t["period"]["id"] == pf)
    assert item["assignment"]["needs_reply"] is True
    assert datetime.fromisoformat(item["assignment"]["respond_by"]) == vn(THU, "09:15")


async def test_reply_deadline_uses_the_configured_hours(monkeypatch, flow, case4):
    from src.config import get_settings

    detail, _, _, _, pf = case4
    monkeypatch.setenv("COVER_DECLINE_HOURS", "48")
    get_settings.cache_clear()
    try:
        after = await flow.assign_periods(detail, [{"period_id": pf, "teacher_id": "u-teacher2"}])
    finally:
        monkeypatch.delenv("COVER_DECLINE_HOURS")
        get_settings.cache_clear()
    assert datetime.fromisoformat(period_of(after, pf)["respond_by"]) == vn(WED, "09:15")


async def test_confirm_records_the_answer_and_then_decline_is_refused(client, auth, flow, case4):
    detail, _, _, _, pf = case4
    await flow.assign_periods(detail, [{"period_id": pf, "teacher_id": "u-teacher2"}])
    r = await act(client, auth, pf, "confirm", "u-teacher2")
    assert r.status_code == 200, r.text
    row = period_of(r.json(), pf)
    assert row["status"] == "assigned" and row["confirmed_at"] is not None
    assert (await act(client, auth, pf, "confirm", "u-teacher2")).status_code == 409
    assert (await act(client, auth, pf, "decline", "u-teacher2", "Đổi ý")).status_code == 409
    assert pf not in [t["period"]["id"] for t in await get(client, auth, "/todo", "u-teacher2")]  # đã trả lời xong
    audit = await flow.audit(detail, who="u-head")
    assert audit[-1]["action"] == "cover.confirm" and audit[-1]["actor_id"] == "u-teacher2"


async def test_decline_needs_a_reason_and_returns_the_period_to_the_head(client, auth, flow, case4):
    detail, _, _, _, pf = case4
    await flow.assign_periods(detail, [{"period_id": pf, "teacher_id": "u-teacher2"}])
    r = await act(client, auth, pf, "decline", "u-teacher2", "   ")
    assert r.status_code == 400 and code(r) == "validation_failed"
    r = await act(client, auth, pf, "decline", "u-teacher2", "Trùng lịch họp")
    assert r.status_code == 200, r.text
    row = period_of(r.json(), pf)
    assert (row["status"], row["teacher_id"]) == ("open", None)
    item = next(o for o in await get(client, auth, "/open-periods", "u-head") if o["period"]["id"] == pf)
    assert (item["reopened"]["kind"], item["reopened"]["reason"], item["reopened"]["by"]) == (
        "declined",
        "Trùng lịch họp",
        "u-teacher2",
    )
    assert [t for t in await get(client, auth, "/todo", "u-teacher2") if t["kind"] == "cover_assignment"] == []


async def test_decline_after_the_deadline_is_refused_and_silence_means_accepted(client, auth, flow, at, case4):
    detail, _, _, _, pf = case4
    await flow.assign_periods(detail, [{"period_id": pf, "teacher_id": "u-teacher2"}])
    at("09:14", THU)
    assert [t["period"]["id"] for t in await get(client, auth, "/todo", "u-teacher2")] == [pf]
    at("09:15", THU)  # đúng hạn: coi như nhận
    r = await act(client, auth, pf, "decline", "u-teacher2", "Bận")
    assert r.status_code == 409
    assert period_of(await flow.get(detail), pf)["teacher_id"] == "u-teacher2"
    assert await get(client, auth, "/todo", "u-teacher2") == []  # không còn việc phải trả lời


async def test_the_decline_reason_is_hidden_from_the_absent_teacher_and_other_substitutes(client, auth, flow, case4):
    """Review: lý do từ chối lộ qua nhật ký của ca (người nghỉ, người dạy thay tiết khác đều đọc được)."""
    detail, _, p3, _, pf = case4
    detail = await flow.assign_periods(detail, [{"period_id": p3, "teacher_id": "u-teacher3"}])
    await flow.assign_periods(detail, [{"period_id": pf, "teacher_id": "u-teacher2"}])
    assert (await act(client, auth, pf, "decline", "u-teacher2", "Con ốm nằm viện")).status_code == 200

    async def decline_rows(who):
        return [a["tool_result"] for a in await flow.audit(detail, who=who) if a["action"] == "cover.decline"]

    for who in ("u-teacher", "u-teacher3"):  # người nghỉ; người dạy thay tiết khác của ca
        [row] = await decline_rows(who)
        assert "reason" not in row and "Con ốm nằm viện" not in str(row)
    assert (await decline_rows("u-head"))[0]["reason"] == "Con ốm nằm viện"
    assert (await decline_rows("u-principal"))[0]["reason"] == "Con ốm nằm viện"
    mine = await flow.get(detail, who="u-teacher")
    assert "Con ốm nằm viện" not in str(mine)


async def test_only_the_assigned_teacher_can_confirm_decline_or_withdraw(client, auth, flow, case4):
    """u-teacher3 xem được ca (dạy thay p3) nhưng không phải người được phân công pf: 403, không phải 404."""
    detail, _, p3, p5, pf = case4
    detail = await flow.assign_periods(detail, [{"period_id": p3, "teacher_id": "u-teacher3"}])
    detail = await flow.assign_periods(detail, [{"period_id": p5, "teacher_id": "u-teacher2"}])
    await flow.assign_periods(detail, [{"period_id": pf, "teacher_id": "u-teacher2"}])
    assert (await act(client, auth, pf, "confirm", "u-teacher3")).status_code == 403
    assert (await act(client, auth, pf, "decline", "u-teacher3", "x")).status_code == 403
    assert (await act(client, auth, p5, "withdraw", "u-teacher3", "x")).status_code == 403
    assert (await act(client, auth, pf, "confirm", "u-teacher-van")).status_code == 404  # không xem được ca


async def test_after_a_decline_and_reassignment_the_old_assignee_has_nothing_left(client, auth, flow, case4):
    """Review: lời nhờ cũ "sống lại" sau khi tiết được phân công thẳng cho người khác. Nay chỉ có một luật phân công:
    từ chối -> phân công người khác -> người đó từ chối -> người cũ không còn việc gì, tổ trưởng phân công lại được."""
    detail, _, _, _, pf = case4
    detail = await flow.assign_periods(detail, [{"period_id": pf, "teacher_id": "u-teacher2"}])
    assert (await act(client, auth, pf, "decline", "u-teacher2", "Họp chuyên môn")).status_code == 200
    detail = await flow.assign_periods(await flow.get(detail), [{"period_id": pf, "teacher_id": "u-teacher3"}])
    # người cũ không còn xem được ca (bản ghi đã từ chối không cho xem), càng không trả lời được
    assert (await act(client, auth, pf, "confirm", "u-teacher2")).status_code == 404
    assert [t for t in await get(client, auth, "/todo", "u-teacher2") if t["kind"] == "cover_assignment"] == []
    assert (await act(client, auth, pf, "decline", "u-teacher3", "Đi tập huấn")).status_code == 200
    rows = [o for o in await get(client, auth, "/open-periods", "u-head") if o["period"]["id"] == pf]
    assert rows[0]["reopened"]["by"] == "u-teacher3"
    again = await flow.assign_periods(await flow.get(detail), [{"period_id": pf, "teacher_id": "u-teacher2"}])
    assert period_of(again, pf)["teacher_id"] == "u-teacher2"


async def test_resolving_an_exemption_by_replacement_follows_the_same_assignment_rule(client, auth, flow, case4):
    detail, _, _, _, pf = case4
    detail = await flow.assign_periods(detail, [{"period_id": pf, "teacher_id": "u-teacher2"}])
    r = await act(client, auth, pf, "confirm", "u-teacher2")
    detail = await flow.exempt(r.json(), "u-teacher2", period_ids=[pf])  # luồng xin miễn cũ (chờ xử lý)
    after = await flow.resolve(detail, "u-head", "replace", teacher="u-teacher3", period_ids=[pf])
    row = period_of(after, pf)
    assert row["teacher_id"] == "u-teacher3" and datetime.fromisoformat(row["respond_by"]) == vn(THU, "09:15")


async def test_confirm_and_decline_use_a_conditional_update(engine, flow, case4):
    """Bấm xác nhận và từ chối gần như cùng lúc: bản ghi đổi có điều kiện, bên thứ hai nhận 409."""
    detail, _, _, _, pf = case4
    await flow.assign_periods(detail, [{"period_id": pf, "teacher_id": "u-teacher2"}])
    with Session(engine) as s:
        prop = s.scalars(select(SubstituteProposal).where(SubstituteProposal.case_period_id == pf)).one()
        s.execute(update(SubstituteProposal).where(SubstituteProposal.id == prop.id).values(confirmed_at=clock.now()))
        with pytest.raises(VersionConflict):  # đối tượng trong bộ nhớ vẫn "chưa xác nhận" nhưng DB đã đổi
            cover._cas_proposal(s, prop, status="declined", decline_reason="x")
        s.rollback()


# ---------- trùng lịch với giờ dạy bù đã hẹn ----------


async def test_a_teacher_with_a_booked_makeup_cannot_be_assigned_at_that_time(client, auth, flow, timetable, case4):
    """Review: find_conflict bỏ qua giờ dạy bù đã hẹn, nên một người đứng hai lớp cùng lúc."""
    _, p1, _, _, _ = case4
    await act(client, auth, p1, "self-study", "u-head")
    r = await client.put(
        f"{API}/periods/{p1}/makeup-slot", json={"date": NEXT_MON, "period": 1}, headers=auth("u-teacher")
    )
    assert r.status_code == 200, r.text
    timetable([("u-teacher3", "8A", "Toán", 1, 1)])
    other = await flow.to_awaiting_substitute(owner="u-teacher3", date_from=NEXT_MON, date_to=NEXT_MON)
    other = await flow.get(other)
    [q1] = [p["id"] for p in other["periods"] if p["period"] == 1]
    await flow.assign_periods(other, [{"period_id": q1, "teacher_id": "u-teacher"}], expect=400)


# ---------- xin miễn ----------


async def test_withdraw_with_reason_reopens_the_period_for_the_head(client, auth, flow, case4):
    detail, _, _, p5, _ = case4
    await flow.assign_periods(detail, [{"period_id": p5, "teacher_id": "u-teacher2"}])
    r = await act(client, auth, p5, "withdraw", "u-teacher2", "  ")
    assert r.status_code == 400
    r = await act(client, auth, p5, "withdraw", "u-teacher2", "Con ốm")
    assert r.status_code == 200, r.text
    assert period_of(r.json(), p5)["status"] == "open"
    item = next(o for o in await get(client, auth, "/open-periods", "u-head") if o["period"]["id"] == p5)
    assert (item["reopened"]["kind"], item["reopened"]["reason"]) == ("withdrawn", "Con ốm")
    mine = [a for a in await flow.audit(detail, who="u-teacher") if a["action"] == "case.request_exemption"]
    assert mine and "reason" not in mine[0]["tool_result"]


async def test_withdraw_counts_against_the_exemption_limit(client, auth, flow, case4):
    detail, _, _, p5, _ = case4
    await flow.assign_periods(detail, [{"period_id": p5, "teacher_id": "u-teacher2"}])
    assert (await act(client, auth, p5, "withdraw", "u-teacher2", "Con ốm")).status_code == 200
    await flow.assign_periods(await flow.get(detail), [{"period_id": p5, "teacher_id": "u-teacher2"}])
    r = await act(client, auth, p5, "withdraw", "u-teacher2", "Lại có việc")
    assert r.status_code == 409 and "1/1" in r.text  # pack: tối đa 1 lần mỗi ca


async def test_withdraw_is_refused_once_the_period_has_started(client, auth, flow, at, case4):
    detail, _, p3, _, _ = case4
    await flow.assign_periods(detail, [{"period_id": p3, "teacher_id": "u-teacher2"}])
    at("08:30")  # tiết 3 vào 08:25
    r = await act(client, auth, p3, "withdraw", "u-teacher2", "Đột xuất")
    assert r.status_code == 409
    assert period_of(await flow.get(detail), p3)["status"] == "assigned"


async def test_withdraw_inside_the_reply_window_points_to_decline(client, auth, flow, case4):
    detail, _, _, _, pf = case4
    await flow.assign_periods(detail, [{"period_id": pf, "teacher_id": "u-teacher2"}])
    r = await act(client, auth, pf, "withdraw", "u-teacher2", "Bận")
    assert r.status_code == 409 and "từ chối" in r.json()["error"]["message"]


# ---------- theo giờ: tự ghi đã dạy, báo vắng, lớp tự học ----------


async def test_today_status_follows_the_bell_and_finished_periods_are_auto_marked_taught(client, auth, flow, at, case4):
    detail, _, p3, _, _ = case4
    await flow.assign_periods(detail, [{"period_id": p3, "teacher_id": "u-teacher2"}])  # tiết 3: 08:25-09:10

    async def show():
        rows = await get(client, auth, "/today", "u-head")
        return next(x["display"] for x in rows if x["period"]["id"] == p3)

    assert await show() == "upcoming"
    at("08:30")
    assert await show() == "in_progress"
    at("09:10")
    assert await show() == "taught"
    after = await flow.get(detail)
    assert period_of(after, p3)["status"] == "done"
    auto = [a for a in await flow.audit(detail) if a["action"] == "case.auto_done"]
    assert len(auto) == 1 and auto[0]["actor_id"] is None
    assert auto[0]["tool_result"]["periods"][0]["teacher_id"] == "u-teacher2"
    assert audit_action_label("case.auto_done") == "Tự ghi đã dạy"


async def test_the_background_sweep_marks_periods_without_anyone_opening_cover(engine, flow, at, case4):
    """Review: tự ghi "đã dạy" chỉ chạy khi có người gọi /cover/*. Việc nền (src/main.py) gọi `sweep_all`."""
    detail, _, p3, _, _ = case4
    await flow.assign_periods(detail, [{"period_id": p3, "teacher_id": "u-teacher2"}])
    at("09:10")
    with Session(engine) as s:
        assert cover.sweep_all(s) == {"tenants": 1, "done": 1}
        assert cover.sweep_all(s)["done"] == 0  # chạy lại không ghi trùng
    assert period_of(await flow.get(detail), p3)["status"] == "done"


async def test_head_reports_the_substitute_absent_and_the_period_needs_someone_again(client, auth, flow, case4):
    detail, _, p3, p5, _ = case4
    detail = await flow.assign_periods(detail, [{"period_id": p3, "teacher_id": "u-teacher2"}])
    detail = await flow.assign_periods(detail, [{"period_id": p5, "teacher_id": "u-teacher3"}])
    assert (await act(client, auth, p5, "no-show", "u-head")).status_code == 409  # tiết ngày mai
    assert (await act(client, auth, p3, "no-show", "u-teacher2")).status_code == 403
    r = await act(client, auth, p3, "no-show", "u-head")
    assert r.status_code == 200, r.text
    assert period_of(r.json(), p3)["status"] == "open"
    first = (await get(client, auth, "/open-periods", "u-head"))[0]
    assert first["period"]["id"] == p3 and first["urgent"] and first["reopened"]["kind"] == "no_show"


async def test_head_can_still_report_absent_after_the_period_was_auto_marked_taught(client, auth, flow, at, case4):
    """Review: tiết đã tự ghi "đã dạy" lúc hết giờ thì tổ trưởng không còn sửa được: 09:40 mới biết người thay tiết 3
    (08:25-09:10) không đến, bản ghi vẫn "đã dạy" đứng tên người đó (lệch thống kê). Nay báo vắng được trong ngày, rồi
    ghi nhận lớp tự học."""
    detail, _, p3, _, _ = case4
    await flow.assign_periods(detail, [{"period_id": p3, "teacher_id": "u-teacher2"}])
    at("09:40")
    await get(client, auth, "/today", "u-head")  # sweep: tự ghi đã dạy
    assert period_of(await flow.get(detail), p3)["status"] == "done"
    r = await act(client, auth, p3, "no-show", "u-head")
    assert r.status_code == 200, r.text
    assert (period_of(r.json(), p3)["status"], period_of(r.json(), p3)["teacher_id"]) == ("open", None)
    await get(client, auth, "/today", "u-head")  # quét lại không tự ghi lại "đã dạy"
    r = await act(client, auth, p3, "self-study", "u-head")
    assert r.status_code == 200, r.text
    assert period_of(r.json(), p3)["status"] == "makeup"
    no_show = [a for a in await flow.audit(detail) if a["action"] == "cover.no_show"]
    assert no_show[-1]["tool_result"]["teacher_id"] == "u-teacher2"


async def test_report_absent_after_auto_done_also_reopens_a_case_that_just_completed(client, auth, flow, at, timetable):
    """Ca một tiết: tự ghi "đã dạy" làm ca hoàn thành; tổ trưởng vẫn sửa được trong ngày. Hôm sau thì không."""
    timetable([("u-teacher", "7A", "Toán", 3, 3)])
    case = await flow.to_awaiting_substitute(date_from=WED, date_to=WED)
    [p3] = [p["id"] for p in (await flow.get(case))["periods"]]
    await flow.assign_periods(await flow.get(case), [{"period_id": p3, "teacher_id": "u-teacher2"}])
    at("09:40")
    await get(client, auth, "/today", "u-head")
    assert (await flow.get(case))["state"] == "completed"
    at("08:00", THU)
    assert (await act(client, auth, p3, "no-show", "u-head")).status_code == 409  # không phải tiết hôm nay
    at("09:40")
    assert (await act(client, auth, p3, "no-show", "u-teacher2")).status_code == 403
    r = await act(client, auth, p3, "no-show", "u-head")
    assert r.status_code == 200, r.text
    assert (r.json()["state"], period_of(r.json(), p3)["status"]) == ("awaiting_substitute", "open")


async def test_a_held_period_assigned_then_withdrawn_is_not_held_again(client, auth, flow, at, timetable):
    """Review (nhóm approval): chốt tiết BGH giữ lại bằng người dạy thay không xóa `held`; người đó xin miễn thì tiết
    quay lại open mà vẫn "BGH giữ lại, chờ tổ trưởng chốt". Mọi đường phân công nay qua POST /assignment (xóa `held`)."""
    timetable(SLOTS)
    case = await flow.submit(await flow._create("u-teacher", date_from=WED, date_to=FRI), "u-teacher")
    r = await client.post(
        f"/api/v1/cases/{case['id']}/decision",
        json={"version": case["version"], "action": "approve", "hold": [{"date": FRI, "period": 4}]},
        headers=auth("u-principal"),
    )
    assert r.status_code == 200, r.text
    detail = await flow.get(r.json())
    [pf] = [p["id"] for p in detail["periods"] if p["held"]]
    detail = await flow.assign_periods(detail, [{"period_id": pf, "teacher_id": "u-teacher2"}])
    assert period_of(detail, pf)["held"] is False
    at("10:00", THU)  # hết hạn trả lời: chỉ còn xin miễn
    r = await act(client, auth, pf, "withdraw", "u-teacher2", "Có việc đột xuất")
    assert r.status_code == 200, r.text
    row = period_of(await flow.get(detail, who="u-head"), pf)
    assert (row["status"], row["held"]) == ("open", False)


async def test_self_study_only_for_a_passed_period_by_the_head_and_it_then_needs_a_makeup(client, auth, case4):
    _, p1, p3, _, _ = case4
    assert (await act(client, auth, p3, "self-study", "u-head")).status_code == 409  # tiết 3 chưa qua lúc 08:00
    assert (await act(client, auth, p1, "self-study", "u-teacher")).status_code == 403  # người nghỉ không tự ghi
    r = await act(client, auth, p1, "self-study", "u-head")
    assert r.status_code == 200, r.text
    assert period_of(r.json(), p1)["status"] == "makeup"
    todo = await get(client, auth, "/todo", "u-teacher")
    assert ("makeup_unscheduled", p1) in [(t["kind"], t["period"]["id"]) for t in todo]


async def test_open_periods_are_sorted_by_urgency(client, auth, case4):
    _, p1, p3, p5, pf = case4
    rows = await get(client, auth, "/open-periods", "u-head")
    assert [r["period"]["id"] for r in rows] == [p3, p1, p5, pf]  # hôm nay chưa qua -> đã qua -> ngày khác
    assert (rows[0]["urgent"], rows[1]["passed"], rows[2]["urgent"]) == (True, True, False)
    assert (await get(client, auth, "/open-periods", "u-head-van")) == []  # khác tổ
    r = await client.get(f"{API}/open-periods", headers=auth("u-teacher2"))
    assert r.status_code == 403


# ---------- dạy bù ----------


async def test_makeup_options_are_after_the_leave_and_free_for_teacher_and_class(client, auth, flow, timetable, case4):
    _, p1, _, _, _ = case4
    await act(client, auth, p1, "self-study", "u-head")
    # u-teacher dạy thay một tiết thứ Ba 08/12 tiết 3, và có đơn nghỉ khác thứ Năm 10/12
    timetable([("u-teacher3", "8A", "Toán", 2, 3)])
    other = await flow.get(
        await flow.to_awaiting_substitute(owner="u-teacher3", date_from="2026-12-08", date_to="2026-12-08")
    )
    [q] = [p["id"] for p in other["periods"]]
    await flow.assign_periods(other, [{"period_id": q, "teacher_id": "u-teacher"}])
    await flow.to_awaiting_substitute(date_from="2026-12-10", date_to="2026-12-10")

    opts = await get(client, auth, f"/periods/{p1}/makeup-options", "u-teacher")
    slots = {(date.fromisoformat(o["date"]), o["period"]) for o in opts}
    assert all(d > date(2026, 12, 4) for d, _ in slots)  # sau ngày nghỉ (nghỉ tới thứ Sáu)
    assert (date(2026, 12, 7), 1) in slots  # thứ Hai tuần sau tiết 1: cả hai trống
    assert (date(2026, 12, 7), 2) not in slots  # lớp 6A có tiết khác
    assert (date(2026, 12, 8), 3) not in slots  # giáo viên đang dạy thay giờ này
    assert (date(2026, 12, 9), 1) not in slots  # giáo viên có tiết của mình (thứ Tư tiết 1)
    assert not [d for d, _ in slots if d == date(2026, 12, 10)]  # giáo viên nghỉ cả ngày
    assert (date(2026, 12, 7), 9) in slots  # buổi chiều có tới tiết 10


async def test_set_and_change_makeup_slot_then_auto_mark_made_up(client, auth, flow, at, case4):
    detail, p1, _, _, _ = case4
    await act(client, auth, p1, "self-study", "u-head")
    url = f"{API}/periods/{p1}/makeup-slot"
    r = await client.put(url, json={"date": NEXT_MON, "period": 2}, headers=auth("u-teacher"))
    assert r.status_code == 400  # lớp không trống
    r = await client.put(url, json={"date": THU, "period": 4}, headers=auth("u-teacher"))
    assert r.status_code == 400  # còn trong ngày nghỉ
    r = await client.put(url, json={"date": NEXT_MON, "period": 11}, headers=auth("u-teacher"))
    assert r.status_code == 400  # không có trong giờ chuông
    r = await client.put(url, json={"date": NEXT_MON, "period": 1}, headers=auth("u-teacher2"))
    assert r.status_code == 404  # người ngoài ca
    r = await client.put(url, json={"date": NEXT_MON, "period": 1}, headers=auth("u-teacher"))
    assert r.status_code == 200 and (r.json()["makeup_date"], r.json()["makeup_period"]) == (NEXT_MON, 1)
    r = await client.put(url, json={"date": NEXT_MON, "period": 3}, headers=auth("u-teacher"))  # đổi giờ
    assert r.status_code == 200 and r.json()["makeup_period"] == 3
    todo = await get(client, auth, "/todo", "u-teacher")
    assert "makeup_unscheduled" not in [t["kind"] for t in todo]

    at("09:09", NEXT_MON)  # tiết 3 mùa đông: 08:25-09:10
    await get(client, auth, "/today", "u-teacher")
    assert period_of(await flow.get(detail), p1)["status"] == "makeup"
    at("09:10", NEXT_MON)
    await get(client, auth, "/today", "u-teacher")
    assert period_of(await flow.get(detail), p1)["status"] == "done"


async def test_two_makeups_for_one_class_at_the_same_time_cannot_both_be_booked(
    client, auth, flow, monkeypatch, timetable, case4
):
    """Review: hẹn dạy bù kiểm rồi mới ghi, không khóa: hai người hẹn cùng lúc đều qua. Chỉ mục duy nhất chặn bên sau
    (giả lập bằng cách bỏ qua bước kiểm tra, như khi hai request chạy song song)."""
    _, p1, _, _, _ = case4
    other = await flow.get(
        await flow.to_awaiting_substitute(owner="u-teacher3", date_from="2026-11-30", date_to="2026-11-30")
    )
    [q] = [p["id"] for p in other["periods"]]  # thứ Hai 30/11 tiết 2 lớp 6A, đã qua
    await act(client, auth, p1, "self-study", "u-head")
    await act(client, auth, q, "self-study", "u-head")
    body = {"date": NEXT_MON, "period": 1}
    r = await client.put(f"{API}/periods/{p1}/makeup-slot", json=body, headers=auth("u-teacher"))
    assert r.status_code == 200, r.text
    monkeypatch.setattr(cover, "slot_conflict", lambda *a, **k: None)
    r = await client.put(f"{API}/periods/{q}/makeup-slot", json=body, headers=auth("u-teacher3"))
    assert r.status_code == 409, r.text


def test_the_class_makeup_slot_is_unique_in_the_database(engine):
    from sqlalchemy.exc import IntegrityError

    with Session(engine) as s:
        rows = [
            CasePeriod(
                id=f"mk-{i}",
                tenant_id="t1",
                case_id="c-x",
                date=date(2026, 12, 1),
                class_id="6A",
                status="makeup",
                makeup_date=date(2026, 12, 7),
                makeup_period=1,
            )  # fmt: skip
            for i in (1, 2)
        ]
        s.add_all(rows)
        with pytest.raises(IntegrityError):
            s.flush()
        s.rollback()


# ---------- việc cần trả lời, nhãn ----------


async def test_todo_lists_periods_without_a_handover_note(client, auth, case4):
    _, p1, p3, p5, pf = case4
    todo = await get(client, auth, "/todo", "u-teacher")
    missing = [t["period"]["id"] for t in todo if t["kind"] == "handover_missing"]
    assert missing == [p1, p3, p5, pf]  # mọi tiết hôm nay trở đi chưa có ghi chú
    assert await get(client, auth, "/todo", "u-teacher2") == []


def test_new_audit_actions_have_labels():
    for action in ("cover.confirm", "cover.decline", "cover.no_show", "case.auto_done", "case.makeup_slot"):
        assert audit_action_label(action) != "Thao tác khác"
