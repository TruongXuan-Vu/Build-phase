"""Ban Giám hiệu duyệt (qua HTTP): hiệu trưởng và phó hiệu trưởng cùng quyền; duyệt cả gói hoặc một phần (giữ tiết
ngoại lệ); trả lại cho tổ trưởng kèm lý do; giáo viên rút đơn trước duyệt và xin hủy nghỉ sau duyệt; người đến sau
nhận 409 kèm tên người đã quyết định."""

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from src.core.auth import CurrentUser
from src.core.errors import InvalidTransition
from src.db.models import Case, User
from src.services import cases as svc
from src.services.audit import record_audit
from tests.test_cases.conftest import FRI, OFF_TOP_NOTE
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


# ---------- sửa sau review ----------

T = "/api/v1/threads"
# Tên bịa, KHÁC id, để test bắt được trường hợp code lấy nhầm id thay cho tên người quyết định
NAMES = {"u-principal": "Thầy Hiệu Trưởng Bịa", "u-bgh-a": "Cô Phó Hiệu Bịa", "u-head": "Thầy Tổ Trưởng Bịa"}


@pytest.fixture
def named(engine):
    with Session(engine) as s:
        for uid, name in NAMES.items():
            s.execute(update(User).where(User.id == uid).values(name=name))
        s.commit()
    return NAMES


async def cards(client, auth, case, who):
    r = await client.get(f"{API}/{case['id']}/cards", headers=auth(who))
    return r.json() if r.status_code == 200 else []


def action(cards_json, card_type, action_id):
    card = next(c for c in cards_json if c["type"] == card_type)
    return next(a for a in card["actions"] if a["id"] == action_id)


async def thread(client, auth, case, who):
    return next(t for t in (await client.get(T, headers=auth(who))).json() if t["case_id"] == case["id"])


async def test_second_board_member_409_names_the_decider_by_name_not_id(flow, client, auth, named):
    case = await submitted(flow)
    await flow.decide(case, "u-bgh-a")
    r = await post(client, auth, case, "/decision", "u-principal", {"action": "approve"})
    assert r.status_code == 409 and "Cô Phó Hiệu Bịa đã duyệt đơn này" in err(r)["message"]
    assert "u-bgh-a" not in err(r)["message"]


async def test_409_after_resubmit_and_withdraw_blames_the_withdrawal_not_the_old_decision(flow, client, auth, named):
    """Review: hiệu trưởng yêu cầu sửa -> giáo viên sửa, gửi lại -> giáo viên rút -> phó hiệu trưởng bấm duyệt."""
    case = await submitted(flow)
    case = await flow.decide(case, "u-principal", action="request_changes", note="Ghi rõ lý do")
    case = await flow.patch(case, reason="Đi khám bệnh theo lịch hẹn")
    case = await flow.submit(case)
    await flow.cancel(case)
    r = await post(client, auth, case, "/decision", "u-bgh-a", {"action": "approve"})
    assert r.status_code == 409
    message = err(r)["message"]
    assert "rút đơn" in message and "Thầy Hiệu Trưởng Bịa" not in message and "yêu cầu sửa" not in message


async def test_concurrent_decision_cas_branch_reports_who_won(flow, engine, named):
    """Nhánh VersionConflict: người kia quyết định xong (đã ghi) sau khi mình đọc ca nhưng trước khi mình ghi."""
    case = await submitted(flow)
    principal = CurrentUser("u-principal", "t1", "p@x.vn", "x", "principal", None)
    with Session(engine) as s:
        stale = svc.get_case(s, principal, case["id"])  # đọc: còn chờ duyệt, version cũ
        s.execute(  # người kia ghi trước, không qua đối tượng đã nạp nên đối tượng của mình vẫn cũ
            update(Case)
            .where(Case.id == case["id"])
            .values(state="awaiting_substitute", version=stale.version + 1)
            .execution_options(synchronize_session=False)
        )
        record_audit(s, tenant_id="t1", case_id=case["id"], actor_id="u-bgh-a", action="case.approve",
                     tool_result={"from": "awaiting_approval", "to": "awaiting_substitute"})  # fmt: skip
        assert stale.state == "awaiting_approval"
        with pytest.raises(InvalidTransition) as exc:
            svc.decide(s, principal, case["id"], action="approve", version=case["version"])
        assert "Cô Phó Hiệu Bịa đã duyệt đơn này" in exc.value.message


async def test_cancel_request_cannot_be_approved_once_a_period_was_taught_while_waiting(flow, client, auth, timetable):
    """Review: xin hủy -> người thay báo xong tiết 1 -> BGH đồng ý hủy. Phải 409, chỉ còn không đồng ý."""
    timetable(SLOTS)
    case = await flow.decide(await submitted(flow, date_to=FRI), "u-principal")
    first = (await flow.get(case))["periods"][0]["id"]
    case = await flow.assign_periods(case, [{"period_id": first, "teacher_id": "u-teacher3"}])
    case = (await post(client, auth, case, "/cancel-request", "u-teacher", {"reason": "Đã khỏi ốm"})).json()
    case = await flow.done(case, "u-teacher3", period_ids=[first])

    board = await cards(client, auth, case, "u-principal")
    assert action(board, "pending_approval", "approve_cancel")["disabled_reason"]
    assert action(board, "pending_approval", "deny_cancel")["disabled_reason"] is None
    r = await post(client, auth, case, "/cancel-request/decision", "u-principal", {"action": "approve"})
    assert r.status_code == 409 and "dạy" in err(r)["message"]
    detail = await flow.get(case)
    assert detail["state"] != "cancelled" and detail["cancel_requested_at"]
    r = await post(client, auth, case, "/cancel-request/decision", "u-principal", {"action": "reject"})
    assert r.status_code == 200 and r.json()["cancel_requested_at"] is None


async def test_vice_principal_cannot_decide_a_cancel_request_on_another_vice_principals_case(flow, client, auth):
    case = await flow.to_awaiting_substitute(owner="u-bgh-a")
    case = (await post(client, auth, case, "/cancel-request", "u-bgh-a", {"reason": "Lịch công tác bị hoãn"})).json()
    r = await post(client, auth, case, "/cancel-request/decision", "u-bgh-b", {"action": "approve"})
    assert r.status_code == 403
    r = await post(client, auth, case, "/cancel-request/decision", "u-principal", {"action": "approve"})
    assert r.status_code == 200 and r.json()["state"] == "cancelled"


# ---------- gói phương án trước duyệt, duyệt một phần có tác dụng thật ----------


async def planned_case(flow, client, auth, timetable):
    """3 tiết (T2 tiết 1, T2 tiết 3, T4 tiết 2); tổ trưởng dự kiến tiết 1 và T4 cho u-teacher3, T2 tiết 3 cho
    u-teacher-van."""
    timetable(SLOTS)
    case = await submitted(flow, date_to=FRI)
    p1, p3, wed = [p["id"] for p in (await flow.get(case))["periods"]]
    items = [
        {"period_id": p1, "teacher_id": "u-teacher3", "note": OFF_TOP_NOTE},
        {"period_id": p3, "teacher_id": "u-teacher-van", "note": OFF_TOP_NOTE},
        {"period_id": wed, "teacher_id": "u-teacher3", "note": OFF_TOP_NOTE},
    ]
    r = await post(client, auth, case, "/plan", "u-head", {"assignments": items})
    assert r.status_code == 200, r.text
    return r.json(), (p1, p3, wed)


async def test_prepared_plan_is_hidden_until_approval(flow, client, auth, timetable):
    case, _ = await planned_case(flow, client, auth, timetable)
    assert case["state"] == "awaiting_approval"
    head = await flow.get(case, "u-head")
    assert [p["planned_teacher_id"] for p in head["periods"]] == ["u-teacher3", "u-teacher-van", "u-teacher3"]
    assert all(p["status"] == "open" and p["teacher_id"] is None for p in head["periods"])
    # người được dự kiến chưa được báo: không thấy ca, không có thẻ
    assert (await client.get(f"{API}/{case['id']}", headers=auth("u-teacher3"))).status_code == 404
    assert await cards(client, auth, case, "u-teacher3") == []
    # người xin nghỉ không thấy phương án (qua chi tiết, nhật ký)
    mine = await flow.get(case, "u-teacher")
    assert mine["substitutes"] == [] and all(p["planned_teacher_id"] is None for p in mine["periods"])
    assert all(a["action"] != "case.plan" for a in await flow.audit(case, "u-teacher"))
    # BGH thấy gói trên thẻ duyệt
    board = await cards(client, auth, case, "u-bgh-a")
    rows = next(b for b in board[0]["blocks"] if b["type"] == "period_rows")["rows"]
    assert [r["tag"]["code"] for r in rows] == ["planned"] * 3


async def test_partial_approval_finalizes_the_plan_except_held_periods(flow, client, auth, timetable):
    """Duyệt một phần: tiết không giữ được chốt theo phương án và báo người thay; tiết giữ lại không báo ai, là việc của
    tổ trưởng; tổ trưởng chốt xong thì người thay của tiết đó mới được báo."""
    case, (p1, p3, wed) = await planned_case(flow, client, auth, timetable)
    r = await post(client, auth, case, "/decision", "u-bgh-a", {"action": "approve", "hold_period_ids": [p3]})
    assert r.status_code == 200, r.text
    detail = await flow.get(r.json())
    by_id = {p["id"]: p for p in detail["periods"]}
    assert (by_id[p1]["status"], by_id[p1]["teacher_id"]) == ("assigned", "u-teacher3")
    assert (by_id[wed]["status"], by_id[wed]["teacher_id"]) == ("assigned", "u-teacher3")
    assert (by_id[p3]["status"], by_id[p3]["teacher_id"], by_id[p3]["held"]) == ("open", None, True)
    assert detail["state"] == "awaiting_substitute"  # còn tiết giữ lại chưa có người

    # người thay của tiết đã chốt được báo (thấy ca, có thẻ với đúng 2 tiết của mình)
    sub = await cards(client, auth, detail, "u-teacher3")
    mine = next(c for c in sub if c["type"] == "assigned_to_me")
    rows = next(b for b in mine["blocks"] if b["type"] == "period_rows")["rows"]
    assert sorted(r["period_id"] for r in rows) == sorted([p1, wed])
    # người được dự kiến cho tiết bị giữ KHÔNG được báo
    assert (await client.get(f"{API}/{detail['id']}", headers=auth("u-teacher-van"))).status_code == 404
    assert await cards(client, auth, detail, "u-teacher-van") == []
    # người xin nghỉ không thấy tiết bị giữ trong danh sách đã chốt
    own = (await cards(client, auth, detail, "u-teacher"))[0]
    own_rows = [r["period_id"] for b in own["blocks"] if b["type"] == "period_rows" for r in b["rows"]]
    assert p3 not in own_rows and set(own_rows) == {p1, wed}
    assert not next(p for p in (await flow.get(detail, "u-teacher"))["periods"] if p["id"] == p3)["held"]

    # tổ trưởng thấy tiết bị giữ là việc của mình
    head = await cards(client, auth, detail, "u-head")
    plan = next(c for c in head if c["type"] == "period_plan")
    tags = {r["period_id"]: r["tag"] for b in plan["blocks"] if b["type"] == "period_rows" for r in b["rows"]}
    assert tags[p3]["code"] == "held"
    t = await thread(client, auth, detail, "u-head")
    assert t["group"] == "need_action" and "giữ lại" in t["subtitle"]

    # tổ trưởng chốt tiết bị giữ: lúc này người thay mới được báo, phương án dự kiến cũ bị bỏ
    after = await flow.assign_periods(detail, [{"period_id": p3, "teacher_id": "u-teacher-van"}])
    assert after["state"] == "substitute_assigned"
    assert not next(p for p in after["periods"] if p["id"] == p3)["held"]
    assert any(c["type"] == "assigned_to_me" for c in await cards(client, auth, after, "u-teacher-van"))
    assert "planned" not in {s["status"] for s in (await flow.get(after))["substitutes"]}


async def test_whole_package_approval_assigns_every_planned_period(flow, client, auth, timetable):
    case, _ = await planned_case(flow, client, auth, timetable)
    approved = await flow.decide(case, "u-principal")
    assert approved["state"] == "substitute_assigned"
    detail = await flow.get(approved)
    assert [p["teacher_id"] for p in detail["periods"]] == ["u-teacher3", "u-teacher-van", "u-teacher3"]
    approve = next(a for a in await flow.audit(detail) if a["action"] == "case.approve")
    assert approve["tool_result"]["to"] == "substitute_assigned" and "partial" not in approve["tool_result"]


async def test_returned_package_is_the_dept_heads_job_to_edit_and_resubmit(flow, client, auth, timetable):
    case, (p1, _, _) = await planned_case(flow, client, auth, timetable)
    case = await flow.decide(case, "u-bgh-a", action="return", note="Tiết 1 nên đổi người")
    head = await cards(client, auth, case, "u-head")
    assert action(head, "period_plan", "resubmit")["disabled_reason"] is None
    t = await thread(client, auth, case, "u-head")
    assert t["group"] == "need_action" and "trả lại" in t["subtitle"]
    board = await cards(client, auth, case, "u-principal")  # BGH khác: dấu nêu đúng người trả lại
    assert "trả gói cho tổ trưởng" in board[0]["stamp"]["text"] and board[0]["actions"] == []

    r = await post(client, auth, case, "/plan", "u-head",
                   {"assignments": [{"period_id": p1, "teacher_id": "u-teacher2", "note": OFF_TOP_NOTE}]})  # fmt: skip
    assert r.status_code == 400  # u-teacher2 có tiết của mình vào T2 tiết 1
    r = await post(client, auth, case, "/plan", "u-head", {"teacher_id": "u-head", "period_ids": [p1], "note": OFF_TOP_NOTE})
    assert r.status_code == 200, r.text
    case = await flow._post(r.json(), "/resubmit", "u-head", {"note": "Đã đổi tiết 1"}, 200)
    approved = await flow.decide(case, "u-principal")
    detail = await flow.get(approved)
    assert [p["teacher_id"] for p in detail["periods"]] == ["u-head", "u-teacher-van", "u-teacher3"]


async def test_plan_rules(flow, client, auth, timetable):
    case, (p1, _, _) = await planned_case(flow, client, auth, timetable)
    body = {"teacher_id": "u-teacher3", "period_ids": [p1], "note": OFF_TOP_NOTE}
    assert (await post(client, auth, case, "/plan", "u-teacher", body)).status_code == 403  # người xin nghỉ
    assert (await post(client, auth, case, "/plan", "u-head-van", body)).status_code in (403, 404)  # khác tổ
    r = await post(client, auth, case, "/plan", "u-head", {"assignments": [{"period_id": p1}]})  # bỏ phương án tiết 1
    assert r.status_code == 200, r.text
    assert next(p for p in r.json()["periods"] if p["id"] == p1)["planned_teacher_id"] is None
    approved = await flow.decide(r.json(), "u-principal")
    assert next(p for p in (await flow.get(approved))["periods"] if p["id"] == p1)["status"] == "open"
    assert (await post(client, auth, approved, "/plan", "u-head", body)).status_code == 409  # sau duyệt: dùng bố trí


async def test_request_changes_discards_periods_and_the_next_submit_rebuilds_them(flow, client, auth, timetable):
    case, _ = await planned_case(flow, client, auth, timetable)
    case = await flow.decide(case, "u-principal", action="request_changes", note="Sửa ngày nghỉ")
    detail = await flow.get(case)
    assert detail["periods"] == [] and detail["substitutes"] == []
    case = await flow.patch(case, date_to="2026-11-23")  # chỉ còn thứ Hai
    detail = await flow.get(await flow.submit(case))
    assert [(p["date"], p["period"]) for p in detail["periods"]] == [("2026-11-23", 1), ("2026-11-23", 3)]


async def test_card_buttons_for_cancel_request(flow, client, auth):
    case = await flow.to_awaiting_substitute()
    own = await cards(client, auth, case, "u-teacher")
    req = action(own, "own_request", "request_cancel")
    assert req["disabled_reason"] is None and req["path"].endswith("/cancel-request")
    assert all(a["id"] != "cancel" for a in own[0]["actions"])  # đã duyệt: không còn nút rút đơn
    case = (await post(client, auth, case, "/cancel-request", "u-teacher", {"reason": "Đổi kế hoạch"})).json()
    assert action(await cards(client, auth, case, "u-teacher"), "own_request", "request_cancel")["disabled_reason"]
    board = await cards(client, auth, case, "u-bgh-a")
    assert action(board, "pending_approval", "approve_cancel")["disabled_reason"] is None
    t = await thread(client, auth, case, "u-bgh-a")
    assert t["group"] == "need_action" and "hủy nghỉ" in t["subtitle"]


async def test_assistant_lists_waiting_cancel_requests_for_the_board(flow, client, auth, engine):
    from tests.test_cases.test_agent_tools import run

    case = await flow.to_awaiting_substitute()
    assert "Hiện không có đơn nào chờ bạn duyệt" in run(engine, "u-bgh-a", "cases_to_approve").text
    case = (await post(client, auth, case, "/cancel-request", "u-teacher", {"reason": "Đổi kế hoạch"})).json()
    result = run(engine, "u-bgh-a", "cases_to_approve")
    assert "xin hủy nghỉ" in result.text and f"case:{case['id']}" in result.card_refs


async def test_planned_periods_get_a_decline_deadline_when_approved(flow, client, auth, timetable, monkeypatch):
    """Phương án chuẩn bị trước duyệt thành phân công lúc duyệt: người được phân công phải có hạn từ chối (24 giờ trước tiết)."""
    from datetime import datetime

    from src.core import clock

    case, _ = await planned_case(flow, client, auth, timetable)
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 11, 19, 8, 0, tzinfo=clock.VN_TZ))  # trước tiết đầu > 24 giờ
    detail = await flow.get(await flow.decide(case, "u-principal"))
    assert all(p["respond_by"] for p in detail["periods"] if p["teacher_id"]), detail["periods"]
