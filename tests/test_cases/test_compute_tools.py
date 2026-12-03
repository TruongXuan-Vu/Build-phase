"""T-016 (C-03 số dư phép), T-022 (lịch nghỉ lễ, C-04 trùng ngày): tính thuần trên DB thật, không LLM."""

from datetime import date
from pathlib import Path

import pytest

from src.packs.loader import PROJECT_ROOT, get_pack
from src.services import calendar
from tests.test_cases.test_agent_tools import run

# ---------- lịch lễ ----------


def test_default_packs_point_at_a_holiday_file_that_exists_and_parses():
    pack = get_pack()
    assert pack.holidays is not None
    assert (PROJECT_ROOT / pack.holidays.source).is_file()
    days = calendar.holidays(pack)
    assert date(2026, 9, 2) in days and date(2026, 2, 17) in days
    assert all(h.name for h in calendar.holiday_list(pack))


def test_next_year_is_in_the_calendar():
    pack = get_pack()
    assert calendar.leave_working_days(date(2027, 1, 1), date(2027, 1, 1), pack) == 0
    # T2 1/2 đến T6 12/2: nghỉ Tết T5 4/2 đến hết T4 10/2
    assert calendar.leave_working_days(date(2027, 2, 1), date(2027, 2, 12), pack) == 5
    assert date(2027, 5, 3) not in calendar.teaching_days(date(2027, 4, 29), date(2027, 5, 4), pack)


def test_working_days_skip_holidays_and_teaching_days_skip_sunday_and_holidays():
    pack = get_pack()
    # T2 27/4 (nghỉ bù Giỗ Tổ) đến T6 1/5: 27/4, 30/4, 1/5 là lễ -> còn T3 28/4, T4 29/4
    assert calendar.leave_working_days(date(2026, 4, 27), date(2026, 5, 1), pack) == 2
    days = calendar.teaching_days(date(2026, 4, 25), date(2026, 5, 2), pack)
    assert date(2026, 4, 26) not in days  # Chủ nhật, cũng là Giỗ Tổ
    assert date(2026, 4, 25) in days and date(2026, 5, 2) in days  # thứ Bảy thường vẫn có thể có tiết
    assert [h.day for h in calendar.holidays_in(date(2026, 4, 29), date(2026, 5, 3), pack)] == [
        date(2026, 4, 30),
        date(2026, 5, 1),
    ]


def test_bad_holiday_file_is_reported_and_missing_file_counts_no_holidays(tmp_path: Path):
    bad = tmp_path / "h.csv"
    bad.write_text("date,name\n2026-13-01,Sai\n", encoding="utf-8")
    pack = get_pack().model_copy(update={"holidays": get_pack().holidays.model_copy(update={"source": str(bad)})})
    with pytest.raises(calendar.HolidayFileError, match="dòng 2"):
        calendar.holidays(pack)
    gone = pack.model_copy(update={"holidays": pack.holidays.model_copy(update={"source": str(tmp_path / "x.csv")})})
    assert calendar.holidays(gone) == frozenset()


# ---------- C-03 số dư phép ----------


async def test_balance_counts_approved_as_used_and_pending_separately(engine, flow):
    await flow.to_awaiting_substitute(date_from="2026-11-23", date_to="2026-11-24")  # nghỉ phép năm, đã duyệt: 2 ngày
    pending = await flow._create("u-teacher", date_from="2026-12-01", date_to="2026-12-01")
    await flow.submit(pending)
    r = run(engine, "u-teacher", "check_leave_balance", leave_type="annual")
    assert r.ok
    assert "hạn mức 12 ngày, đã dùng 2, còn 10" in r.text
    assert "chưa trừ 1 ngày của đơn đang chờ duyệt" in r.text
    assert r.citations and r.citations[0]["id"] == "PACK-LEAVE-ANNUAL"


async def test_balance_with_a_range_warns_when_quota_is_exceeded(engine):
    r = run(
        engine, "u-teacher", "check_leave_balance", leave_type="personal", date_from="2026-11-23", date_to="2026-11-27"
    )
    assert "vượt hạn mức 2 ngày" in r.text  # việc riêng 3 ngày/năm, xin 5 ngày làm việc


async def test_balance_is_only_for_requesters_and_unknown_type_lists_all(engine):
    assert not run(engine, "u-principal", "check_leave_balance").ok
    r = run(engine, "u-teacher", "check_leave_balance", leave_type="tôi còn bao nhiêu ngày")
    assert r.text.count("\n- ") == len(get_pack().leave_types)


async def test_count_working_days_names_the_holidays_it_skipped(engine):
    r = run(engine, "u-teacher", "count_working_days", date_from="2026-08-31", date_to="2026-09-04")
    assert "2 ngày làm việc" in r.text and "Quốc khánh" in r.text


# ---------- C-04 trùng ngày (cảnh báo, không chặn) ----------


async def test_overlap_is_a_warning_on_the_draft_and_the_approval_card(client, auth, engine, flow):
    first = await flow._create("u-teacher", date_from="2026-11-23", date_to="2026-11-25")
    await flow.submit(first)
    r = run(
        engine,
        "u-teacher",
        "draft_leave_request",
        leave_type="annual",
        date_from="2026-11-25",
        date_to="2026-11-26",
        reason="việc nhà",
    )
    assert r.ok and any("Trùng ngày với đơn đã gửi" in w for w in r.draft["warnings"])
    second = await flow._create("u-teacher", date_from="2026-11-25", date_to="2026-11-26")
    await flow.submit(second)  # không chặn: người duyệt quyết
    cards = (await client.get(f"/api/v1/cases/{second['id']}/cards", headers=auth("u-principal"))).json()
    facts = [row for c in cards for b in c["blocks"] if b["type"] == "facts" for row in b["rows"]]
    assert any(f["label"] == "Trùng ngày" and first["id"][:8] in f["value"] for f in facts)


# ---------- C-15 cấu hình (cờ ưu tiên, không đổi luồng) ----------


async def test_urgent_need_action_threads_are_pinned_first(client, auth, flow):
    urgent = await flow._create("u-teacher", date_from="2026-11-23", date_to="2026-11-23", urgent=True)
    await flow.submit(urgent)
    later = await flow._create("u-teacher2", date_from="2026-11-30", date_to="2026-11-30")
    await flow.submit(later, "u-teacher2")  # cập nhật sau nên bình thường sẽ đứng trước
    threads = (await client.get("/api/v1/threads?group=need_action", headers=auth("u-principal"))).json()
    assert [t["case_id"] for t in threads[:2]] == [urgent["id"], later["id"]]
    assert threads[0]["urgent"] is True and threads[1]["urgent"] is False


async def test_draft_starting_today_is_flagged_urgent(engine, set_today):
    set_today("2026-11-23")
    r = run(engine, "u-teacher", "draft_leave_request", leave_type="sick", date_from="2026-11-23", reason="sốt")
    assert r.draft["urgent"] is True
    assert any("đột xuất" in w for w in r.draft["warnings"])
    later = run(engine, "u-teacher", "draft_leave_request", leave_type="sick", date_from="2026-11-25", reason="sốt")
    assert later.draft["urgent"] is False
