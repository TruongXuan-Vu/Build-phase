"""Quy tắc bổ sung của bố trí theo tiết: giới hạn xin miễn, người thay đang nghỉ, ngày dạy bù, báo xong theo ngày,
phạm vi xem và ẩn lý do xin miễn."""

import pytest
import pytest_asyncio

from src.core.approval_config import ApprovalConfig, get_approval_config
from tests.test_cases.conftest import FRI, MON, TUE
from tests.test_cases.test_periods import SLOTS, put, states

API = "/api/v1/cases"


def code(r):
    return r.json()["error"]["code"]


@pytest_asyncio.fixture
async def three(flow, timetable):
    """Ca của u-teacher đã duyệt với 3 tiết open: a = T2 tiết 1, b = T2 tiết 3, c = T4 tiết 2 (23/11 và 25/11)."""
    timetable(SLOTS)
    case = await flow.to_awaiting_substitute(date_to=FRI)
    detail = await flow.get(case)
    a, b, c = (p["id"] for p in detail["periods"])
    return detail, a, b, c


@pytest_asyncio.fixture
async def assigned(flow, three):
    """Cả ba tiết đã giao cho u-teacher-van (rảnh cả ba tiết) bằng dạng cũ."""
    detail, a, b, c = three
    case = await flow.assign(detail, "u-teacher-van")
    return case, a, b, c


# ---------- 1. giới hạn xin miễn: đếm theo (ca, người thay) ----------


async def test_a_substitute_can_ask_for_exemption_once_per_case_by_default(flow, assigned):
    case, a, b, c = assigned
    case = await flow.exempt(case, "u-teacher-van", period_ids=[a])
    case = await flow.resolve(case, "u-head", "keep")  # giữ phân công: lượt xin miễn KHÔNG được hoàn lại
    before = await flow.get(case)
    audit_before = len(await flow.audit(case))
    r = await flow.exempt(case, "u-teacher-van", period_ids=[b], expect=409)
    assert r["error"]["code"] == "invalid_transition" and "1/1" in r["error"]["message"]
    r = await flow.exempt(case, "u-teacher-van", expect=409)  # không chỉ rõ tiết cũng vậy
    after = await flow.get(case)
    assert (after["version"], states(after)) == (before["version"], states(before))  # không ghi gì
    assert len(await flow.audit(case)) == audit_before


async def test_one_request_with_many_periods_counts_as_one_use(flow, assigned):
    case, a, b, c = assigned
    case = await flow.exempt(case, "u-teacher-van")  # cả ba tiết trong một yêu cầu
    assert states(case) == ["exemption_requested"] * 3
    case = await flow.resolve(case, "u-head", "keep")
    await flow.exempt(case, "u-teacher-van", expect=409)


async def test_the_limit_is_per_substitute_not_per_case_or_period(flow, three):
    detail, a, b, c = three
    case = await flow.assign_periods(detail, [put(a, "u-teacher-van"), put(b, "u-teacher-van"), put(c, "u-teacher2")])
    case = await flow.exempt(case, "u-teacher-van")  # van dùng hết lượt
    case = await flow.exempt(case, "u-teacher2", reason="Họp")  # teacher2 vẫn còn lượt của mình
    assert states(case) == ["exemption_requested"] * 3
    case = await flow.resolve(case, "u-head", "keep")
    await flow.exempt(case, "u-teacher-van", expect=409)
    await flow.exempt(case, "u-teacher2", expect=409)


async def test_the_limit_does_not_carry_over_to_another_case(flow, timetable, assigned):
    case, a, b, c = assigned
    case = await flow.resolve(await flow.exempt(case, "u-teacher-van"), "u-head", "keep")
    await flow.exempt(case, "u-teacher-van", expect=409)
    timetable([("u-teacher-b", "6C", "Toán", 2, 2)])
    other = await flow.to_awaiting_substitute(owner="u-teacher-b", date_from=TUE, date_to=TUE)
    other = await flow.assign(other, "u-teacher-van", who="u-principal")
    assert (await flow.exempt(other, "u-teacher-van"))["state"] == "exemption_requested"  # ca khác: lượt riêng


async def test_exemptions_left_is_shown_to_the_substitute_only(client, auth, flow, assigned):
    case, a, b, c = assigned
    url = f"{API}/{case['id']}/periods"

    async def left(who):
        r = await client.get(url, headers=auth(who))
        assert r.status_code == 200, (who, r.text)
        return [p["exemptions_left"] for p in r.json()]

    assert await left("u-teacher-van") == [1, 1, 1]
    for who in ("u-teacher", "u-head", "u-principal", "u-admin"):
        assert await left(who) == [None, None, None], who  # chỉ người thay thấy số lượt
    detail = (await client.get(f"{API}/{case['id']}", headers=auth("u-teacher-van"))).json()
    assert [p["exemptions_left"] for p in detail["periods"]] == [1, 1, 1]  # cùng giá trị ở GET /cases/{id}
    case = await flow.exempt(case, "u-teacher-van", period_ids=[a])
    assert await left("u-teacher-van") == [0, 0, 0]  # đã dùng: UI ẩn nút xin miễn ở mọi tiết còn assigned
    case = await flow.resolve(case, "u-head", "keep")
    assert await left("u-teacher-van") == [0, 0, 0]  # keep không hoàn lại lượt
    case = await flow.done(case, "u-teacher-van", period_ids=[b])
    assert await left("u-teacher-van") == [0, None, 0]  # tiết đã done không còn nút xin miễn nên không có số lượt


async def test_exemptions_left_is_per_substitute_for_each_periods_own_holder(client, auth, flow, three):
    detail, a, b, c = three
    case = await flow.assign_periods(detail, [put(a, "u-teacher-van"), put(b, "u-teacher2"), put(c, "u-teacher2")])
    r = await client.get(f"{API}/{case['id']}/periods", headers=auth("u-teacher2"))
    assert [p["exemptions_left"] for p in r.json()] == [None, 1, 1]  # tiết a của van: người gọi không phải người thay


async def test_a_configured_limit_of_two_allows_two_and_unlimited_never_blocks(client, app, auth, flow, assigned):
    case, a, b, c = assigned
    app.dependency_overrides[get_approval_config] = lambda: ApprovalConfig(max_exemption_requests=2)
    case = await flow.resolve(await flow.exempt(case, "u-teacher-van", period_ids=[a]), "u-head", "keep")
    r = await client.get(f"{API}/{case['id']}/periods", headers=auth("u-teacher-van"))
    assert [p["exemptions_left"] for p in r.json()] == [1, 1, 1]
    case = await flow.resolve(await flow.exempt(case, "u-teacher-van", period_ids=[b]), "u-head", "keep")
    await flow.exempt(case, "u-teacher-van", period_ids=[c], expect=409)

    app.dependency_overrides[get_approval_config] = lambda: ApprovalConfig(max_exemption_requests=None)
    case = await flow.resolve(
        await flow.exempt(case, "u-teacher-van", period_ids=[c]), "u-head", "keep"
    )  # không giới hạn
    r = await client.get(f"{API}/{case['id']}/periods", headers=auth("u-teacher-van"))
    assert [p["exemptions_left"] for p in r.json()] == [None, None, None]


# ---------- 2. người thay đang nghỉ ----------


async def _leave(flow, owner, state="submitted", date_from=MON, date_to=TUE):
    """Ca nghỉ của `owner` ở trạng thái mong muốn: draft, submitted (awaiting_approval), rejected, cancelled, approved."""
    case = await flow._create(owner, date_from=date_from, date_to=date_to)
    if state == "draft":
        return case
    if state == "cancelled":
        return await flow.cancel(case, owner)
    case = await flow.submit(case, owner)
    if state == "rejected":
        return await flow.decide(case, "u-principal", action="reject")
    if state == "approved":
        return await flow.decide(case, "u-principal")
    if state == "changes_requested":
        return await flow.decide(case, "u-principal", action="request_changes", note="Sửa lại")
    return case


@pytest.mark.parametrize("state", ["submitted", "approved", "changes_requested"])
async def test_a_substitute_on_leave_that_day_is_refused_400_naming_the_period(client, auth, flow, three, state):
    detail, a, b, c = three
    await _leave(
        flow, "u-teacher-van", state
    )  # van nghỉ 23 và 24/11: trùng tiết a và b (ngày 23/11), không trùng c (25/11)
    r = await client.post(
        f"{API}/{detail['id']}/assignment",
        json={"assignments": [put(a, "u-teacher-van")], "version": detail["version"]},
        headers=auth("u-head"),
    )
    assert (r.status_code, code(r), r.json()["error"]["fields"]) == (400, "validation_failed", ["assignments"])
    message = r.json()["error"]["message"]
    assert "u-teacher-van" in message and "đang nghỉ" in message and "tiết 1 ngày 2026-11-23" in message
    assert "2026-11-23 đến 2026-11-24" in message
    ok = await flow.assign_periods(detail, [put(c, "u-teacher-van")])  # ngày 25/11 van không nghỉ
    assert states(ok) == ["open", "open", "assigned"]


@pytest.mark.parametrize("state", ["draft", "rejected", "cancelled"])
async def test_leave_that_is_not_alive_does_not_block(flow, three, state):
    detail, a, b, c = three
    await _leave(flow, "u-teacher-van", state)
    assert states(await flow.assign_periods(detail, [put(a, "u-teacher-van")]))[0] == "assigned"


async def test_leave_outside_the_period_date_does_not_block(flow, three):
    detail, a, b, c = three
    await _leave(flow, "u-teacher-van", "submitted", date_from="2026-11-24", date_to="2026-11-24")  # chỉ ngày 24/11
    assert states(await flow.assign_periods(detail, [put(a, "u-teacher-van"), put(c, "u-teacher-van")])) == [
        "assigned",
        "open",
        "assigned",
    ]


async def test_replace_is_also_refused_when_the_new_teacher_is_on_leave(client, auth, flow, assigned):
    case, a, b, c = assigned
    case = await flow.exempt(case, "u-teacher-van", period_ids=[a])
    await _leave(flow, "u-teacher-b", "approved")  # u-teacher-b nghỉ 23 và 24/11
    r = await client.post(
        f"{API}/{case['id']}/exemption/resolve",
        json={"option": "replace", "teacher_id": "u-teacher-b", "version": case["version"]},
        headers=auth("u-head"),
    )
    assert (r.status_code, code(r), r.json()["error"]["fields"]) == (400, "validation_failed", ["teacher_id"])
    assert "đang nghỉ" in r.json()["error"]["message"]
    assert states(await flow.get(case))[0] == "exemption_requested"  # không đổi gì


async def test_the_representative_period_is_also_checked_for_leave(client, auth, flow):
    case = await flow.to_awaiting_substitute()  # không có thời khóa biểu: một tiết đại diện ngày 23/11
    await _leave(flow, "u-teacher-van", "submitted")
    r = await client.post(
        f"{API}/{case['id']}/assignment",
        json={"teacher_id": "u-teacher-van", "version": case["version"]},
        headers=auth("u-head"),
    )
    assert (r.status_code, r.json()["error"]["fields"]) == (400, ["assignments"])
    assert "ngày 2026-11-23" in r.json()["error"]["message"]


# ---------- 4. makeup_date khi xác nhận dạy bù ----------


async def test_confirming_a_makeup_needs_a_makeup_date_not_before_the_original_day(client, auth, flow, three):
    detail, a, b, c = three
    case = await flow.makeup(detail, "u-head")  # xếp dạy bù nhưng chưa chọn ngày
    assert states(case) == ["makeup"] * 3
    r = await client.post(f"{API}/{case['id']}/report-done", json={"version": case["version"]}, headers=auth("u-head"))
    assert (r.status_code, code(r), r.json()["error"]["fields"]) == (400, "validation_failed", ["makeup_date"])
    assert "makeup_date" in r.json()["error"]["message"]
    early = await flow.done(case, "u-head", makeup_date="2026-11-24", expect=400)  # tiết c ngày 25/11: 24/11 là sớm hơn
    assert early["error"]["fields"] == ["makeup_date"] and "2026-11-25" in early["error"]["message"]
    after = await flow.get(case)
    assert (after["version"], states(after)) == (case["version"], ["makeup"] * 3)  # nguyên tử: không tiết nào xong
    done = await flow.done(case, "u-head", makeup_date="2026-11-25")  # đúng ngày của tiết c (>=) và muộn hơn a, b
    assert (done["state"], states(done)) == ("completed", ["done"] * 3)
    assert {p["makeup_date"] for p in done["periods"]} == {"2026-11-25"}
    last = (await flow.audit(done))[-1]
    assert last["action"] == "case.report_done" and last["tool_result"]["makeup_date"] == "2026-11-25"
    assert [p["makeup_date"] for p in last["tool_result"]["periods"]] == ["2026-11-25"] * 3


async def test_a_makeup_date_set_earlier_is_enough_to_confirm(flow, three):
    detail, a, b, c = three
    case = await flow.makeup(detail, "u-head", makeup_date="2026-12-07")
    assert {p["makeup_date"] for p in case["periods"]} == {"2026-12-07"}
    done = await flow.done(case, "u-head")  # không gửi kèm: dùng ngày có sẵn
    assert done["state"] == "completed" and done["periods"][0]["makeup_date"] == "2026-12-07"


async def test_a_date_sent_with_the_confirmation_overrides_the_earlier_one(flow, three):
    detail, a, b, c = three
    case = await flow.makeup(detail, "u-head", makeup_date="2026-12-07")
    done = await flow.done(case, "u-head", makeup_date="2026-12-09")
    assert {p["makeup_date"] for p in done["periods"]} == {"2026-12-09"}


async def test_the_confirmation_date_rule_is_checked_per_period_id(flow, three):
    detail, a, b, c = three
    case = await flow.makeup(detail, "u-head")
    await flow.done(case, "u-head", period_ids=[c], makeup_date="2026-11-24", expect=400)
    partial = await flow.done(
        case, "u-head", period_ids=[a], makeup_date="2026-11-24"
    )  # tiết a ngày 23/11: 24/11 hợp lệ
    assert (partial["state"], states(partial)) == ("makeup_pending", ["done", "makeup", "makeup"])


async def test_a_substitute_report_does_not_need_a_makeup_date(flow, assigned):
    case, a, b, c = assigned
    assert (await flow.done(case, "u-teacher-van"))["state"] == "completed"


# ---------- 5. báo hoàn thành theo ngày ----------


async def test_a_substitute_cannot_report_a_period_before_its_date(flow, set_today, assigned):
    case, a, b, c = assigned  # a, b ngày 23/11; c ngày 25/11
    set_today("2026-11-22")
    r = await flow.done(case, "u-teacher-van", expect=409)
    assert r["error"]["code"] == "invalid_transition"
    assert "tiết 1 ngày 2026-11-23" in r["error"]["message"] or "tiết 3 ngày 2026-11-23" in r["error"]["message"]
    assert "hôm nay mới là 2026-11-22" in r["error"]["message"]
    r = await flow.done(case, "u-teacher-van", period_ids=[a], expect=409)
    assert "tiết 1 ngày 2026-11-23" in r["error"]["message"]
    after = await flow.get(case)
    assert (after["version"], states(after)) == (case["version"], ["assigned"] * 3)  # không ghi gì


async def test_on_the_day_and_later_the_period_can_be_reported_and_future_ones_wait(flow, set_today, assigned):
    case, a, b, c = assigned
    set_today("2026-11-23")  # đúng ngày của a và b
    case = await flow.done(case, "u-teacher-van")  # bỏ trống: chỉ các tiết đã tới ngày
    assert (case["state"], states(case)) == ("substitute_assigned", ["done", "done", "assigned"])
    await flow.done(case, "u-teacher-van", period_ids=[c], expect=409)  # c ngày 25/11 còn sớm
    set_today("2026-11-25")
    assert (await flow.done(case, "u-teacher-van"))["state"] == "completed"


async def test_other_people_still_get_403_not_409_for_a_future_period(flow, set_today, assigned):
    case, *_ = assigned
    set_today("2026-11-01")
    await flow.done(case, "u-head", expect=403)  # sai người được báo trước chuyện chưa tới ngày
    await flow.done(case, "u-teacher", expect=403)


async def test_confirming_a_makeup_is_not_blocked_by_the_clock(flow, set_today, three):
    detail, *_ = three
    case = await flow.makeup(detail, "u-head", makeup_date="2026-12-07")
    set_today("2026-11-20")  # trước cả ngày tiết gốc; người điều phối xác nhận vẫn được
    assert (await flow.done(case, "u-head"))["state"] == "completed"


# ---------- 6. phạm vi xem và ẩn lý do xin miễn ----------


async def test_replace_releases_the_old_holder_who_then_gets_404(client, auth, flow, assigned):
    case, a, b, c = assigned
    url = f"{API}/{case['id']}"
    case = await flow.exempt(case, "u-teacher-van")
    case = await flow.resolve(case, "u-head", "replace", teacher="u-head-van")
    assert case["state"] == "substitute_assigned"
    assert (await client.get(url, headers=auth("u-teacher-van"))).status_code == 404
    assert (await client.get(url + "/periods", headers=auth("u-teacher-van"))).status_code == 404
    assert (await client.get(API, headers=auth("u-teacher-van"))).json() == []  # cũng không có trong danh sách
    assert (await client.get(url, headers=auth("u-head-van"))).status_code == 200  # người mới thấy
    await flow.done(case, "u-teacher-van", expect=404)


async def test_a_substitute_released_by_makeup_loses_sight_but_a_done_one_keeps_it(client, auth, flow, three):
    detail, a, b, c = three
    case = await flow.assign_periods(detail, [put(a, "u-teacher-van"), put(b, "u-teacher-van"), put(c, "u-teacher2")])
    case = await flow.done(case, "u-teacher-van", period_ids=[a])  # van có một tiết done và một tiết assigned
    case = await flow.exempt(case, "u-teacher2")
    case = await flow.resolve(case, "u-head", "makeup", makeup_date="2026-12-03")  # teacher2 bị released
    url = f"{API}/{case['id']}"
    assert (await client.get(url, headers=auth("u-teacher2"))).status_code == 404
    assert (await client.get(url, headers=auth("u-teacher-van"))).status_code == 200  # còn tiết của mình
    case = await flow.done(case, "u-teacher-van")
    assert case["state"] == "makeup_pending"
    assert (await client.get(url, headers=auth("u-teacher-van"))).status_code == 200  # tiết done: vẫn xem được lịch sử


async def test_the_requester_does_not_see_the_exemption_reason_anywhere(client, auth, flow, assigned):
    case, a, b, c = assigned
    reason = "Việc riêng rất nhạy cảm"
    case = await flow.exempt(case, "u-teacher-van", reason=reason, period_ids=[a])
    url = f"{API}/{case['id']}"

    def reasons(detail):
        return (
            [p["exemption_reason"] for p in detail["periods"]],
            [s["exemption_reason"] for s in detail["substitutes"]],
        )

    for who in ("u-teacher-van", "u-head", "u-principal", "u-admin"):  # người thay, điều phối và quản trị thấy lý do
        detail = (await client.get(url, headers=auth(who))).json()
        assert reasons(detail) == ([reason, None, None], [reason, None, None]), who
    mine = (await client.get(url, headers=auth("u-teacher"))).json()  # người xin nghỉ
    assert reason not in str(mine)
    assert reasons(mine) == ([None, None, None], [None, None, None])
    assert reason not in (await client.get(url + "/periods", headers=auth("u-teacher"))).text
    assert reason in (await client.get(url + "/periods", headers=auth("u-head"))).text
    audit_mine = (await client.get(url + "/audit", headers=auth("u-teacher"))).text
    assert reason not in audit_mine and "case.request_exemption" in audit_mine  # vẫn thấy có xin miễn, không thấy lý do
    assert reason in (await client.get(url + "/audit", headers=auth("u-head"))).text
    assert reason in (await client.get(url + "/audit", headers=auth("u-teacher-van"))).text


async def test_a_requester_who_is_also_a_coordinator_role_still_does_not_see_the_reason(client, auth, flow, timetable):
    timetable([("u-head", "9A", "Toán", 1, 1)])
    case = await flow.to_awaiting_substitute(owner="u-head", approver="u-principal", date_to=MON)  # tổ trưởng xin nghỉ
    case = await flow.assign(case, "u-teacher-van", who="u-principal")
    case = await flow.exempt(case, "u-teacher-van", reason="Lý do kín")
    r = await client.get(
        f"{API}/{case['id']}/substitutes", headers=auth("u-head")
    )  # route cho tổ trưởng, nhưng là chủ đơn
    assert r.status_code == 200 and "Lý do kín" not in r.text and r.json()[0]["status"] == "exemption_requested"
    assert "Lý do kín" in (await client.get(f"{API}/{case['id']}/substitutes", headers=auth("u-principal"))).text


# ---------- 8. thứ Bảy: working_days hiển thị chỉ T2 đến T6, tiết theo thời khóa biểu ----------


async def test_saturday_period_exists_while_working_days_counts_monday_to_friday_only(flow, timetable):
    timetable([("u-teacher", "9A", "Toán", 5, 4), ("u-teacher", "9A", "Toán", 6, 2)])  # T6 tiết 4 và T7 tiết 2
    case = await flow.to_awaiting_substitute(date_from=FRI, date_to="2026-11-28")
    assert case["working_days"] == 1  # chỉ thứ Sáu 27/11; thứ Bảy 28/11 không tính vào số ngày hiển thị
    detail = await flow.get(case)
    assert [(p["date"], p["period"]) for p in detail["periods"]] == [("2026-11-27", 4), ("2026-11-28", 2)]


@pytest.mark.parametrize("bad", ["2026-13-01", "khong-phai-ngay"])
async def test_makeup_date_must_be_a_valid_date(client, auth, flow, three, bad):
    detail, *_ = three
    case = await flow.makeup(detail, "u-head")
    r = await client.post(
        f"{API}/{case['id']}/report-done", json={"makeup_date": bad, "version": case["version"]}, headers=auth("u-head")
    )
    assert (r.status_code, code(r)) == (400, "validation_failed")
