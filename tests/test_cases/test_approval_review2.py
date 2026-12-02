"""Sửa lỗi review vòng 2 của nhóm duyệt: xin miễn cũ không lách được luật từ chối, phương án không dùng được lúc duyệt
bị bỏ, tổ trưởng được chỉ việc chuẩn bị gói, nút duyệt một phần thật sự giữ tiết, nhật ký không lộ tiết bị giữ, đơn bị
từ chối hoặc rút trước duyệt không còn tiết "chưa có người"."""

from datetime import UTC, date, datetime, time

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from src.core import clock
from src.db.models import CasePeriod, SubstituteProposal
from tests.test_cards.test_actions_match_endpoints import fill
from tests.test_cases.conftest import FRI, OFF_TOP_NOTE
from tests.test_cases.test_cover import SLOTS as COVER_SLOTS
from tests.test_cases.test_periods import SLOTS

API = "/api/v1/cases"
WED_DEC, FRI_DEC = "2026-12-02", "2026-12-04"


async def post(client, auth, case, path, who, body):
    return await client.post(f"{API}/{case['id']}{path}", json={"version": case["version"], **body}, headers=auth(who))


async def cards(client, auth, case, who):
    r = await client.get(f"{API}/{case['id']}/cards", headers=auth(who))
    return r.json() if r.status_code == 200 else []


def card(cards_json, card_type):
    return next(c for c in cards_json if c["type"] == card_type)


def row_tags(c):
    return {r["period_id"]: r["tag"] for b in c["blocks"] if b["type"] == "period_rows" for r in b["rows"]}


async def thread(client, auth, case, who):
    return next(
        t for t in (await client.get("/api/v1/threads", headers=auth(who))).json() if t["case_id"] == case["id"]
    )


async def submitted(flow, **create):
    return await flow.submit(await flow._create("u-teacher", **create))


# ---------- xin miễn cũ và luật từ chối ----------


@pytest.fixture
def wed_8am(monkeypatch, set_today):
    """Bây giờ là 08:00 thứ Tư 02/12/2026 (giờ Việt Nam)."""
    local = datetime.combine(date.fromisoformat(WED_DEC), time(8, 0), clock.VN_TZ)
    monkeypatch.setattr(clock, "now", lambda: local.astimezone(UTC))
    set_today(WED_DEC)


async def friday_assigned(flow, timetable):
    """Ca đã duyệt của u-teacher (T4-T6); tiết T6 tiết 4 (09:15 thứ Sáu) phân công cho u-teacher2: còn hạn từ chối."""
    timetable(COVER_SLOTS)
    case = await flow.to_awaiting_substitute(date_from=WED_DEC, date_to=FRI_DEC)
    pf = (await flow.get(case))["periods"][-1]["id"]
    detail = await flow.assign_periods(await flow.get(case), [{"period_id": pf, "teacher_id": "u-teacher2"}])
    assert next(p for p in detail["periods"] if p["id"] == pf)["respond_by"]
    return detail, pf


async def test_legacy_exemption_inside_the_reply_window_is_refused_and_points_to_decline(flow, timetable, wed_8am):
    """Review: trong hạn trả lời, POST /exemption vẫn ra 200 (tốn lượt xin miễn, tổ trưởng phải xử lý) thay vì từ chối."""
    detail, pf = await friday_assigned(flow, timetable)
    r = await flow.exempt(detail, "u-teacher2", period_ids=[pf], expect=409)
    assert "từ chối" in r["error"]["message"]
    after = await flow.get(detail)
    assert next(p for p in after["periods"] if p["id"] == pf)["status"] == "assigned"
    assert all(a["action"] != "case.request_exemption" for a in await flow.audit(after))  # không tốn lượt


async def test_keeping_the_assignment_after_an_exemption_cannot_be_undone_by_a_decline(
    flow, client, auth, engine, timetable, wed_8am
):
    """Review: xin miễn -> tổ trưởng 'keep' -> người thay vẫn từ chối được (hạn trả lời còn) và tiết lại thành open.
    Dữ liệu xin miễn dựng thẳng trong DB (như bản ghi cũ trước bản sửa chặn xin miễn trong hạn trả lời)."""
    detail, pf = await friday_assigned(flow, timetable)
    with Session(engine) as s:
        s.execute(update(CasePeriod).where(CasePeriod.id == pf).values(status="exemption_requested"))
        s.execute(
            update(SubstituteProposal)
            .where(SubstituteProposal.case_period_id == pf, SubstituteProposal.status == "assigned")
            .values(status="exemption_requested", exemption_reason="Bận")
        )
        s.commit()
    kept = await flow.resolve(await flow.get(detail), "u-head", "keep", period_ids=[pf])
    row = next(p for p in kept["periods"] if p["id"] == pf)
    assert row["status"] == "assigned"
    # tổ trưởng giữ phân công: hết hạn từ chối, nhưng KHÔNG ghi như thể người thay đã tự xác nhận
    assert (row["respond_by"], row["confirmed_at"]) == (None, None)
    r = await client.post(
        f"/api/v1/cover/periods/{pf}/decline", json={"reason": "khong thich"}, headers=auth("u-teacher2")
    )
    assert r.status_code == 409, r.text
    after = await flow.get(detail)
    assert next(p for p in after["periods"] if p["id"] == pf)["teacher_id"] == "u-teacher2"


# ---------- phương án không dùng được lúc duyệt ----------


async def planned_case(flow, client, auth, timetable):
    timetable(SLOTS)
    case = await submitted(flow, date_to=FRI)
    p1, p3, wed = [p["id"] for p in (await flow.get(case))["periods"]]
    items = [{"period_id": pid, "teacher_id": "u-teacher3", "note": OFF_TOP_NOTE} for pid in (p1, p3, wed)]
    r = await post(client, auth, case, "/plan", "u-head", {"assignments": items})
    assert r.status_code == 200, r.text
    return r.json(), (p1, p3, wed)


async def test_a_plan_skipped_at_approval_no_longer_shows_as_planned(flow, client, auth, timetable):
    """Review: u-teacher3 được dự kiến T2 tiết 1, sau đó có tiết của chính mình vào giờ đó; BGH duyệt cả gói. Tiết vẫn
    open nhưng thẻ tổ trưởng còn 'Dự kiến: u-teacher3'."""
    case, (p1, p3, wed) = await planned_case(flow, client, auth, timetable)
    timetable([("u-teacher3", "9A", "Toán", 1, 1)])  # trùng lịch phát sinh sau khi chuẩn bị
    detail = await flow.get(await flow.decide(case, "u-principal"))
    by_id = {p["id"]: p for p in detail["periods"]}
    assert (by_id[p1]["status"], by_id[p1]["teacher_id"], by_id[p1]["planned_teacher_id"]) == ("open", None, None)
    assert by_id[p3]["teacher_id"] == "u-teacher3" and by_id[wed]["teacher_id"] == "u-teacher3"

    head = await cards(client, auth, detail, "u-head")
    tag = row_tags(card(head, "period_plan"))[p1]
    assert tag is None or tag["code"] != "planned", tag
    assert "planned" not in {s["status"] for s in detail["substitutes"]}
    approve = next(a for a in await flow.audit(detail, "u-head") if a["action"] == "case.approve")
    assert [c["period_id"] for c in approve["tool_result"]["plan_conflicts"]] == [p1]


# ---------- tổ trưởng được chỉ việc chuẩn bị gói; BGH thấy gói chưa đủ ----------


async def test_unprepared_package_is_the_dept_heads_job_and_the_board_sees_it_is_incomplete(
    flow, client, auth, timetable
):
    """Review: đơn chờ duyệt có 3 tiết chưa có phương án: luồng của tổ trưởng là 'Chờ duyệt' (waiting_others), không nút
    chính; thẻ BGH không nói gói còn thiếu."""
    timetable(SLOTS)
    case = await submitted(flow, date_to=FRI)
    t = await thread(client, auth, case, "u-head")
    assert (t["group"], t["subtitle"]) == ("need_action", "Chờ duyệt · Cần chuẩn bị phương án")
    prep = card(await cards(client, auth, case, "u-head"), "period_plan")
    assert [a["id"] for a in prep["actions"] if a["kind"] == "primary" and a["disabled_reason"] is None]

    board = card(await cards(client, auth, case, "u-principal"), "pending_approval")
    facts = [r for b in board["blocks"] if b["type"] == "facts" for r in b["rows"]]
    assert any("Còn 3/3 tiết chưa có phương án" in r["value"] for r in facts), facts

    planned, _ = await planned_case_from(flow, client, auth, case)
    t = await thread(client, auth, planned, "u-head")
    assert t["group"] == "waiting_others"  # gói đủ: chờ BGH
    board = card(await cards(client, auth, planned, "u-principal"), "pending_approval")
    assert not any(
        "chưa có phương án" in r["value"] for b in board["blocks"] if b["type"] == "facts" for r in b["rows"]
    )


async def planned_case_from(flow, client, auth, case):
    ids = [p["id"] for p in (await flow.get(case))["periods"]]
    items = [{"period_id": pid, "teacher_id": "u-teacher3", "note": OFF_TOP_NOTE} for pid in ids]
    r = await post(client, auth, await flow.get(case), "/plan", "u-head", {"assignments": items})
    assert r.status_code == 200, r.text
    return r.json(), ids


# ---------- nút duyệt một phần ----------


async def test_the_partial_approval_button_really_holds_a_period(flow, client, auth, timetable):
    """Review: ma trận nút điền period_selection bằng None nên nút 'duyệt một phần' gửi hold rỗng và thành duyệt cả gói;
    server cũng nhận hold rỗng như duyệt cả gói."""
    case, _ = await planned_case(flow, client, auth, timetable)
    button = next(a for a in card(await cards(client, auth, case, "u-principal"), "pending_approval")["actions"]
                  if a["id"] == "approve_partial")  # fmt: skip
    body, _ = fill(button)
    r = await client.post(button["path"], json=body, headers=auth("u-principal"))
    assert r.status_code == 200, r.text
    approve = next(a for a in await flow.audit(r.json()) if a["action"] == "case.approve")
    assert approve["tool_result"].get("partial") is True
    assert sum(1 for p in (await flow.get(r.json()))["periods"] if p["held"]) == 1


async def test_partial_approval_with_nothing_held_is_rejected(flow, client, auth, timetable):
    case, _ = await planned_case(flow, client, auth, timetable)
    r = await post(client, auth, case, "/decision", "u-principal", {"action": "approve", "partial": True,
                                                                    "hold_period_ids": []})  # fmt: skip
    assert r.status_code == 400 and r.json()["error"]["fields"] == ["hold_period_ids"]
    assert (await flow.get(case))["state"] == "awaiting_approval"  # không ngầm duyệt cả gói


# ---------- nhật ký không lộ tiết bị giữ ----------


async def test_the_audit_does_not_reveal_held_periods_to_the_requester_or_substitute(flow, client, auth, timetable):
    case, (p1, p3, wed) = await planned_case(flow, client, auth, timetable)
    r = await post(client, auth, case, "/decision", "u-bgh-a", {"action": "approve", "hold_period_ids": [p3]})
    assert r.status_code == 200, r.text
    for who in ("u-teacher", "u-teacher3"):
        approve = next(a for a in await flow.audit(r.json(), who) if a["action"] == "case.approve")
        assert "partial" not in approve["tool_result"] and "plan_conflicts" not in approve["tool_result"], who
        assert all("held" not in e for e in approve["tool_result"]["periods"]), who
    head = next(a for a in await flow.audit(r.json(), "u-head") if a["action"] == "case.approve")
    assert head["tool_result"]["partial"] is True
    assert [e["period_id"] for e in head["tool_result"]["periods"] if e.get("held")] == [p3]


# ---------- đơn bị từ chối hoặc rút trước duyệt ----------


@pytest.mark.parametrize("how", ["reject", "cancel"])
async def test_rejected_or_withdrawn_case_has_no_open_periods_left(flow, engine, timetable, how):
    """Review: đơn bị từ chối (hoặc rút khi chờ duyệt) vẫn giữ tiết open: get_case_status báo 'Chưa có người N',
    suggest_substitutes vẫn gợi ý cho đơn đó."""
    from tests.test_cases.test_agent_tools import run

    timetable(SLOTS)
    case = await submitted(flow, date_to=FRI)
    assert len((await flow.get(case))["periods"]) == 3
    if how == "reject":
        case = await flow.decide(case, "u-principal", action="reject", note="Không đủ lý do")
    else:
        case = await flow.cancel(case)
    assert (await flow.get(case))["periods"] == []
    assert "Chưa có người" not in run(engine, "u-head", "get_case_status", case_id=case["id"]).text
    assert "đề xuất" not in run(engine, "u-head", "suggest_substitutes", case_id=case["id"]).text
