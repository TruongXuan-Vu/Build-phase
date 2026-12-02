"""Ban Giám hiệu duyệt (qua HTTP): hiệu trưởng và phó hiệu trưởng cùng quyền; duyệt cả gói hoặc một phần (giữ tiết
ngoại lệ); trả lại cho tổ trưởng kèm lý do; giáo viên rút đơn trước duyệt và xin hủy nghỉ sau duyệt; người đến sau
nhận 409 kèm tên người đã quyết định."""

import pytest

from tests.test_cases.conftest import FRI
from tests.test_cases.test_periods import SLOTS

API = "/api/v1/cases"


def err(r):
    return r.json()["error"]


async def submitted(flow, owner="u-teacher", **create):
    case = await flow._create(owner, **create)
    return await flow.submit(case, owner)


async def post(client, auth, case, path, who, body):
    return await client.post(f"{API}/{case['id']}{path}", json={"version": case["version"], **body}, headers=auth(who))


# ---------- cùng quyền duyệt ----------


@pytest.mark.parametrize("board", ["u-principal", "u-bgh-a", "u-bgh-b"])
async def test_principal_and_every_vice_principal_approve_the_whole_package(flow, board):
    case = await flow.decide(await submitted(flow), board)
    assert (case["state"], case["approver_id"]) == ("awaiting_substitute", board)
    approve = next(a for a in await flow.audit(case) if a["action"] == "case.approve")
    assert approve["actor_id"] == board and "partial" not in approve["tool_result"]


async def test_second_board_member_gets_409_with_the_name_of_who_decided(flow, client, auth):
    case = await submitted(flow)
    await flow.decide(case, "u-bgh-a")
    for action in ("approve", "reject", "return"):
        r = await post(client, auth, case, "/decision", "u-principal", {"action": action, "note": "Lý do"})
        assert r.status_code == 409, action
        assert "u-bgh-a đã duyệt đơn này" in err(r)["message"]


# ---------- duyệt một phần ----------


async def test_partial_approval_holds_exception_periods_until_the_dept_head_finalizes(flow, client, auth, timetable):
    timetable(SLOTS)
    case = await submitted(flow, date_to=FRI)
    r = await post(client, auth, case, "/decision", "u-bgh-a", {"action": "approve", "hold": [{"date": "2026-11-23", "period": 3}]})
    assert r.status_code == 200, r.text
    detail = await flow.get(r.json())
    held = [(p["date"], p["period"]) for p in detail["periods"] if p["held"]]
    assert held == [("2026-11-23", 3)]
    approve = next(a for a in await flow.audit(detail) if a["action"] == "case.approve")
    assert approve["tool_result"]["partial"] is True
    assert [x["period_id"] for x in approve["tool_result"]["periods"] if x.get("held")] == [
        p["id"] for p in detail["periods"] if p["held"]
    ]

    period = next(p for p in detail["periods"] if p["held"])
    after = await flow.assign_periods(detail, [{"period_id": period["id"], "teacher_id": "u-teacher3"}])
    assert not next(p for p in after["periods"] if p["id"] == period["id"])["held"]  # tổ trưởng chốt xong


async def test_hold_outside_the_case_or_with_another_action_is_rejected(flow, client, auth, timetable):
    timetable(SLOTS)
    case = await submitted(flow, date_to=FRI)
    r = await post(client, auth, case, "/decision", "u-principal", {"action": "approve", "hold": [{"date": "2026-11-23", "period": 9}]})
    assert (r.status_code, err(r)["fields"]) == (400, ["hold"])
    r = await post(client, auth, case, "/decision", "u-principal",
                   {"action": "reject", "note": "x", "hold": [{"date": "2026-11-23", "period": 1}]})  # fmt: skip
    assert (r.status_code, err(r)["fields"]) == (400, ["hold"])
    assert (await flow.get(case))["state"] == "awaiting_approval"  # không ghi gì


# ---------- trả lại cho tổ trưởng ----------


async def test_return_requires_a_reason_and_hides_it_from_the_requester(flow, client, auth):
    case = await submitted(flow)
    r = await post(client, auth, case, "/decision", "u-bgh-a", {"action": "return"})
    assert (r.status_code, err(r)["fields"]) == (400, ["note"])
    returned = await flow.decide(case, "u-bgh-a", action="return", note="Tiết 3 chưa ổn, xếp lại")
    assert returned["state"] == "returned"

    mine = await flow.get(returned, "u-teacher")
    assert all(s["note"] is None for s in mine["approval_steps"])  # người xin nghỉ không thấy lý do
    assert "Tiết 3 chưa ổn" not in str(await flow.audit(returned, "u-teacher"))
    head = await flow.get(returned, "u-head")
    assert any(s["note"] == "Tiết 3 chưa ổn, xếp lại" for s in head["approval_steps"])

    await flow._post(returned, "/resubmit", "u-teacher", {}, 403)  # chỉ người điều phối gửi lại
    again = await flow._post(returned, "/resubmit", "u-head", {}, 200)
    assert again["state"] == "awaiting_approval"
    assert (await flow.decide(again, "u-principal"))["state"] == "awaiting_substitute"


async def test_teacher_can_withdraw_while_returned_or_awaiting_approval(flow):
    case = await submitted(flow)
    assert (await flow.cancel(case))["state"] == "cancelled"
    returned = await flow.decide(await submitted(flow), "u-principal", action="return", note="Xếp lại")
    assert (await flow.cancel(returned))["state"] == "cancelled"


# ---------- xin hủy nghỉ sau duyệt ----------


async def test_withdraw_after_approval_is_refused_and_points_to_the_cancel_request(flow):
    case = await flow.to_awaiting_substitute()
    r = await flow.cancel(case, expect=409)
    assert "xin hủy nghỉ" in r["error"]["message"]


async def test_cancel_request_approved_cancels_the_case_and_releases_substitutes(flow, client, auth):
    case = await flow.to_substitute_assigned()
    r = await post(client, auth, case, "/cancel-request", "u-teacher", {"reason": ""})
    assert r.status_code == 400
    r = await post(client, auth, case, "/cancel-request", "u-teacher2", {"reason": "Khỏi ốm"})
    assert r.status_code in (403, 404)  # chỉ người xin nghỉ
    r = await post(client, auth, case, "/cancel-request", "u-teacher", {"reason": "Đã khỏi ốm"})
    assert r.status_code == 200, r.text
    case = r.json()
    assert case["cancel_reason"] == "Đã khỏi ốm" and case["cancel_requested_at"] and case["state"] == "substitute_assigned"

    r = await post(client, auth, case, "/cancel-request/decision", "u-head", {"action": "approve"})
    assert r.status_code == 403  # tổ trưởng không quyết định hủy nghỉ
    r = await post(client, auth, case, "/cancel-request/decision", "u-bgh-b", {"action": "approve"})
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["state"] == "cancelled" and done["cancel_requested_at"] is None
    assert [s["status"] for s in (await flow.get(done))["substitutes"]] == ["released"]
    approve_cancel = next(a for a in await flow.audit(done) if a["action"] == "case.approve_cancel")
    assert approve_cancel["actor_id"] == "u-bgh-b" and approve_cancel["tool_result"]["released"] == ["u-teacher2"]

    r = await post(client, auth, case, "/cancel-request/decision", "u-principal", {"action": "reject"})
    assert r.status_code == 409 and "u-bgh-b" in err(r)["message"]


async def test_cancel_request_denied_keeps_the_case_and_clears_the_request(flow, client, auth):
    case = await flow.to_awaiting_substitute()
    case = (await post(client, auth, case, "/cancel-request", "u-teacher", {"reason": "Đổi kế hoạch"})).json()
    r = await post(client, auth, case, "/cancel-request", "u-teacher", {"reason": "Lần nữa"})
    assert r.status_code == 409  # đã gửi yêu cầu rồi
    r = await post(client, auth, case, "/cancel-request/decision", "u-principal", {"action": "reject", "note": "Đã xếp người"})
    assert r.status_code == 200, r.text
    assert (r.json()["state"], r.json()["cancel_requested_at"]) == ("awaiting_substitute", None)
    actions = [a["action"] for a in await flow.audit(case)]
    assert "case.request_cancel" in actions and "case.deny_cancel" in actions
