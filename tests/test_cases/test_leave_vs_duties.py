"""Xin nghỉ đúng ngày đã nhận dạy thay hoặc đã hẹn dạy bù: báo trước, và duyệt thì xếp lại, không để lớp trống."""

from datetime import datetime

import pytest
from sqlalchemy.orm import Session

from src.core import clock
from src.services import cover
from tests.test_cases.conftest import MON
from tests.test_cases.test_compute_tools import run

NEXT_MON = "2026-11-30"


def cards_text(cards):
    return " ".join(r["value"] for c in cards for b in c["blocks"] if b["type"] == "facts" for r in b["rows"])


@pytest.fixture
def _before(set_today, monkeypatch):
    set_today("2026-11-20")
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 11, 20, 8, tzinfo=clock.VN_TZ))


@pytest.fixture
async def covered(_before, flow, timetable):
    """u-teacher nghỉ, u-teacher2 được phân công dạy thay tiết 2 lớp 6B."""
    timetable([("u-teacher", "6B", "Toán", 1, 2), ("u-teacher2", "7C", "Toán", 1, 1)])
    case = await flow.submit(await flow._create("u-teacher", date_from=MON, date_to=MON))
    return await flow.assign(await flow.decide(case, "u-principal"), "u-teacher2")


async def cards_of(flow, case, who):
    return (await flow.c.get(f"{flow.API}/{case['id']}/cards", headers=flow.auth(who))).json()


async def test_the_draft_and_the_cards_say_which_duty_is_affected(covered, flow, engine):
    draft = run(engine, "u-teacher2", "draft_leave_request", date_from=MON, reason="việc nhà").draft
    assert any("dạy thay tiết 2 lớp 6B ngày 23/11/2026" in w for w in draft["warnings"])

    leave = await flow._create("u-teacher2", date_from=MON, date_to=MON)
    assert "dạy thay tiết 2 lớp 6B" in cards_text(await cards_of(flow, leave, "u-teacher2"))
    leave = await flow.submit(leave, who="u-teacher2")
    assert "dạy thay tiết 2 lớp 6B" in cards_text(await cards_of(flow, leave, "u-principal"))


async def test_another_day_is_not_mentioned(covered, flow, engine):
    draft = run(engine, "u-teacher2", "draft_leave_request", date_from="2026-11-24", reason="việc nhà").draft
    assert not any("dạy thay" in w for w in draft["warnings"])


async def test_approval_gives_the_cover_back_and_it_is_not_recorded_as_taught(covered, flow, engine):
    leave = await flow.submit(await flow._create("u-teacher2", date_from=MON, date_to=MON), who="u-teacher2")
    assert (await flow.get(covered))["periods"][0]["status"] == "assigned"

    await flow.decide(leave, "u-principal")

    case = await flow.get(covered)
    assert (case["state"], case["periods"][0]["status"]) == ("awaiting_substitute", "open")
    rows = (await flow.c.get("/api/v1/cover/open-periods", headers=flow.auth("u-head"))).json()
    again = next(r for r in rows if r["case_id"] == covered["id"])
    assert (again["reopened"]["kind"], again["reopened"]["by"]) == ("on_leave", "u-teacher2")
    with Session(engine) as s:
        assert cover.sweep(s, "t1", now=datetime(2026, 11, 23, 20, tzinfo=clock.VN_TZ))["done"] == 0
    await flow.assign(case, "u-teacher2", expect=400)


async def test_rejection_keeps_the_cover(covered, flow):
    leave = await flow.submit(await flow._create("u-teacher2", date_from=MON, date_to=MON), who="u-teacher2")
    await flow.decide(leave, "u-principal", "reject", note="Không đủ điều kiện")
    assert (await flow.get(covered))["periods"][0]["status"] == "assigned"


async def test_approval_frees_a_booked_makeup_slot(_before, flow, timetable, engine):
    timetable([("u-teacher", "6B", "Toán", 1, 2)])
    case = await flow.submit(await flow._create("u-teacher", date_from=MON, date_to=MON))
    case = await flow.makeup(await flow.decide(case, "u-principal"))
    url = f"/api/v1/cover/periods/{case['periods'][0]['id']}/makeup-slot"
    r = await flow.c.put(url, json={"date": NEXT_MON, "period": 3}, headers=flow.auth("u-teacher"))
    assert r.status_code == 200, r.text

    leave = await flow.submit(await flow._create("u-teacher", date_from=NEXT_MON, date_to=NEXT_MON))
    assert "dạy bù tiết 3 lớp 6B ngày 30/11/2026" in cards_text(await cards_of(flow, leave, "u-principal"))
    await flow.decide(leave, "u-principal")

    period = (await flow.get(case))["periods"][0]
    assert (period["status"], period["makeup_date"]) == ("makeup", None)
    with Session(engine) as s:
        assert cover.sweep(s, "t1", now=datetime(2026, 11, 30, 20, tzinfo=clock.VN_TZ))["done"] == 0


async def test_while_the_leave_is_pending_the_cover_waits_for_the_decision(covered, flow, engine):
    period_id = covered["periods"][0]["id"]
    url = f"/api/v1/cover/periods/{period_id}"
    assert "chờ bạn trả lời" in run(engine, "u-teacher2", "list_my_substitute_periods").text
    leave = await flow.submit(await flow._create("u-teacher2", date_from=MON, date_to=MON), who="u-teacher2")

    card = next(c for c in await cards_of(flow, covered, "u-teacher2") if c["type"] == "assigned_to_me")
    notes = [i["text"] for b in card["blocks"] if b["type"] == "impact_notes" for i in b["items"]]
    assert any("đơn đang chờ duyệt" in n for n in notes)
    actions = {a["id"]: a for a in card["actions"]}
    assert actions[f"cover_confirm_{period_id}"]["disabled_reason"]
    decline = actions[f"cover_decline_{period_id}"]
    assert decline["disabled_reason"] is None and decline["inputs"][0]["default"] == "Tôi đã xin nghỉ ngày 23/11"
    assert (await flow.c.post(f"{url}/confirm", headers=flow.auth("u-teacher2"))).status_code == 409
    todo = (await flow.c.get("/api/v1/cover/todo", headers=flow.auth("u-teacher2"))).json()
    assert not any((t["assignment"] or {}).get("needs_reply") for t in todo)
    assert "tự về tổ trưởng" in run(engine, "u-teacher2", "list_my_substitute_periods").text

    await flow.decide(leave, "u-principal")
    assert "dạy thay tiết 2 lớp 6B ngày 23/11/2026" in cards_text(await cards_of(flow, leave, "u-teacher2"))


async def test_after_rejection_the_cover_can_be_confirmed(covered, flow):
    leave = await flow.submit(await flow._create("u-teacher2", date_from=MON, date_to=MON), who="u-teacher2")
    await flow.decide(leave, "u-principal", "reject", note="Không đủ điều kiện")
    url = f"/api/v1/cover/periods/{covered['periods'][0]['id']}/confirm"
    r = await flow.c.post(url, headers=flow.auth("u-teacher2"))
    assert r.status_code == 200, r.text


async def test_a_teacher_asking_for_suggestions_still_gets_their_own_covers(covered, engine):
    r = run(engine, "u-teacher2", "suggest_substitutes")
    assert "không sắp xếp người dạy thay" in r.text and "tiết 2 lớp 6B" in r.text
    assert r.card_refs == [f"case:{covered['id']}"]
