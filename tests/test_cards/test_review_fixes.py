"""Các lỗi review PR #24: period_ids tường minh, /threads lọc trước khi cắt và nạp theo lô, thẻ quan sát theo phạm vi, stream không
chặn event loop và phát thẻ trước interrupt, ủy quyền, ngày dd/mm trong lý do khóa."""

import re
import threading
from datetime import timedelta

import pytest
from sqlalchemy import event

from src.core import clock
from src.services import cards as card_svc
from src.services import chat_stream
from tests.test_cards import scenarios as sc
from tests.test_cards.test_actions_match_endpoints import fill
from tests.test_cards.test_chat_stream import FakeAgent, parse, post, use_agent  # noqa: F401

C = "/api/v1/cases"
T = "/api/v1/threads"


@pytest.fixture
def world(flow, grant, timetable):
    grant("u-bgh-a", "campus-a")
    timetable(sc.SLOTS)
    return flow


async def cards_of(client, auth, case, who):
    r = await client.get(f"{C}/{case['id']}/cards", headers=auth(who))
    assert r.status_code == 200, r.text
    return {c["type"]: c for c in r.json()}


async def press(client, auth, who, card, action_id):
    action = next(a for a in card["actions"] if a["id"] == action_id)
    body, headers = fill(action)
    return await client.request(action["method"], action["path"], json=body, headers={**auth(who), **headers})


# ---------- 1. người vừa điều phối vừa dạy thay ----------


async def dual_role_case(world):
    """u-head (tổ trưởng Toán, điều phối ca của u-teacher) dạy thay tiết 1; tiết 2 dạy bù; tiết 3 giao cho u-teacher2."""
    case = await sc.awaiting_substitute(world)
    ids = await sc._period_ids(world, case)
    case = await world.assign_periods(
        case,
        [
            {"period_id": ids[0], "teacher_id": "u-head"},
            {"period_id": ids[1], "makeup_date": "2026-12-02"},
            {"period_id": ids[2], "teacher_id": "u-teacher2"},
        ],
    )
    return case, ids


async def test_report_done_sends_explicit_period_ids_so_it_never_touches_makeup_periods(world, client, auth):
    case, ids = await dual_role_case(world)
    cards = await cards_of(client, auth, case, "u-head")
    assert {"assigned_to_me", "makeup_pending"} <= set(cards)
    done = next(a for a in cards["assigned_to_me"]["actions"] if a["id"] == "report_done")
    selection = next(i for i in done["inputs"] if i["name"] == "period_ids")
    assert selection["required"] is True and selection["default"] == [ids[0]]
    assert [o["value"] for o in selection["options"]] == [ids[0]]  # tiết dạy bù và tiết của người khác không có trong lựa chọn
    r = await press(client, auth, "u-head", cards["assigned_to_me"], "report_done")
    assert r.status_code == 200, r.text
    status = {p["id"]: p["status"] for p in r.json()["periods"]}
    assert status[ids[0]] == "done" and status[ids[1]] == "makeup" and status[ids[2]] == "assigned"


async def test_confirm_makeup_sends_explicit_period_ids_so_it_never_touches_own_teaching(world, client, auth):
    case, ids = await dual_role_case(world)
    cards = await cards_of(client, auth, case, "u-head")
    confirm = next(a for a in cards["makeup_pending"]["actions"] if a["id"] == "confirm_makeup")
    selection = next(i for i in confirm["inputs"] if i["name"] == "period_ids")
    assert selection["default"] == [ids[1]] and selection["required"] is True
    assert confirm["disabled_reason"] is None
    r = await press(client, auth, "u-head", cards["makeup_pending"], "confirm_makeup")
    assert r.status_code == 200, r.text
    status = {p["id"]: p["status"] for p in r.json()["periods"]}
    assert status[ids[1]] == "done" and status[ids[0]] == "assigned"  # tiết dạy thay của chính mình không bị báo xong nhầm


async def test_replan_selection_lists_only_periods_the_engine_allows(world, client, auth):
    case = await sc.exemption(world)
    cards = await cards_of(client, auth, case, "u-head")
    for action in cards["replan"]["actions"]:
        selection = next(i for i in action["inputs"] if i["name"] == "period_ids")
        assert selection["required"] is True and selection["default"] and len(selection["default"]) == 1
    locked = await cards_of(client, auth, case, "u-admin")
    for action in locked["replan"]["actions"]:
        selection = next(i for i in action["inputs"] if i["name"] == "period_ids")
        assert selection["default"] is None and selection["options"]  # khóa: chỉ để xem, không có mặc định


async def test_per_row_reason_why_a_period_cannot_be_reported_yet(world, client, auth, set_today):
    case = await sc.partly_assigned(world)
    set_today("2026-11-23")  # tiết thứ Hai tới ngày, thứ Ba (nếu có) chưa
    mine = (await cards_of(client, auth, case, "u-teacher2"))["assigned_to_me"]
    rows = next(b for b in mine["blocks"] if b["type"] == "period_rows")["rows"]
    assert [r["done_disabled_reason"] for r in rows] == [None, None]
    set_today("2026-11-20")
    mine = (await cards_of(client, auth, case, "u-teacher2"))["assigned_to_me"]
    rows = next(b for b in mine["blocks"] if b["type"] == "period_rows")["rows"]
    assert all("chưa báo hoàn thành" in r["done_disabled_reason"].lower() for r in rows)
    assert all(not re.search(r"\d{4}-\d{2}-\d{2}", r["done_disabled_reason"]) for r in rows)


# ---------- ngày dd/mm trong lý do khóa ----------


async def test_disabled_reasons_use_dd_mm_yyyy_not_iso(world, client, auth, set_today):
    case = await sc.partly_assigned(world)
    set_today("2026-11-20")
    mine = (await cards_of(client, auth, case, "u-teacher2"))["assigned_to_me"]
    reason = next(a for a in mine["actions"] if a["id"] == "report_done")["disabled_reason"]
    assert "23/11/2026" in reason and "20/11/2026" in reason and "2026-11" not in reason
    r = await press(client, auth, "u-teacher2", mine, "report_done")
    assert r.status_code == 409  # nút khóa vẫn bị endpoint từ chối


# ---------- 2. /threads ----------


async def test_threads_sort_and_filter_before_cutting_so_old_pending_cases_survive(world, client, auth):
    waiting = await sc.awaiting_approval(world)  # cũ nhất, hiệu trưởng còn phải duyệt
    for _ in range(3):  # ba ca mới hơn đã đóng
        await sc.rejected(world)
    only_one = (await client.get(T, params={"limit": 1}, headers=auth("u-principal"))).json()
    assert [t["id"] for t in only_one] == [f"case:{waiting['id']}"]  # need_action đứng đầu dù cũ hơn


async def test_old_closed_threads_drop_out_but_pending_ones_stay(world, client, auth, monkeypatch):
    waiting = await sc.awaiting_approval(world)
    closed = await sc.rejected(world)
    ids = {t["id"] for t in (await client.get(T, headers=auth("u-principal"))).json()}
    assert ids == {f"case:{waiting['id']}", f"case:{closed['id']}"}
    later = clock.now() + timedelta(days=card_svc.DONE_THREAD_DAYS + 1)
    monkeypatch.setattr(card_svc.clock, "now", lambda: later)  # luồng đóng sau 14 ngày thì biến mất; việc còn chờ thì ở lại
    ids = {t["id"] for t in (await client.get(T, headers=auth("u-principal"))).json()}
    assert ids == {f"case:{waiting['id']}"}


async def test_threads_are_loaded_in_batches_not_seven_queries_per_case(world, client, auth, engine):
    for _ in range(4):
        await sc.awaiting_approval(world)
        await sc.awaiting_substitute(world)
    statements = []
    event.listen(engine, "before_cursor_execute", lambda *a: statements.append(a[2]))
    r = await client.get(T, headers=auth("u-principal"))
    assert r.status_code == 200 and len(r.json()) == 8
    assert len(statements) < 30, f"{len(statements)} truy vấn cho 8 ca (trước khi nạp theo lô là hơn 60)"


async def test_batched_loading_gives_the_same_cards_as_loading_one_case(world, client, auth):
    case = await sc.exemption(world)
    for who in ("u-principal", "u-head", "u-teacher2", "u-teacher", "u-admin", "u-bgh-a"):
        detail = await client.get(f"{T}/case:{case['id']}", headers=auth(who))
        listed = {t["id"]: t for t in (await client.get(T, headers=auth(who))).json()}
        assert listed[f"case:{case['id']}"] == detail.json()["thread"], who


# ---------- 7. thẻ quan sát theo phạm vi ----------


async def test_a_substitute_from_another_department_only_gets_their_own_card(world, client, auth):
    case = await sc.awaiting_substitute(world)
    ids = await sc._period_ids(world, case)
    case = await world.assign_periods(case, [{"period_id": ids[0], "teacher_id": "u-head-van"}, {"period_id": ids[1], "teacher_id": "u-teacher2"}])
    case = await world.exempt(case, "u-teacher2", reason="Lý do riêng của người khác", period_ids=[ids[1]])
    r = await client.get(f"{C}/{case['id']}/cards", headers=auth("u-head-van"))
    assert [c["type"] for c in r.json()] == ["assigned_to_me"]  # tổ trưởng Văn chỉ là người thay: không thẻ duyệt/điều phối
    assert "Lý do riêng của người khác" not in r.text
    assert "Lý do riêng của người khác" in (await client.get(f"{C}/{case['id']}/cards", headers=auth("u-head"))).text


async def test_a_bgh_delegated_for_another_campus_gets_no_cards_for_this_case(world, client, auth, grant):
    grant("u-bgh-b", "campus-b")
    case = await sc.awaiting_approval(world)  # đơn của cơ sở A
    assert (await client.get(f"{C}/{case['id']}/cards", headers=auth("u-bgh-b"))).status_code == 404
    assert [t for t in (await client.get(T, headers=auth("u-bgh-b"))).json() if t["case_id"] == case["id"]] == []


# ---------- 3 và 8. /chat/stream ----------


async def test_cards_are_built_off_the_event_loop_thread():
    seen = {}

    def build(refs, draft=None):
        seen["thread"] = threading.current_thread().name
        return []

    agent = FakeAgent([{"finalize": {"response": "ok", "card_refs": ["case:x"]}}])
    events = [e async for e in chat_stream.stream_events(agent, {}, {}, "s1", build)]
    assert events[-1][0] == "done" and seen["thread"] != threading.main_thread().name


async def test_cards_are_emitted_before_an_interrupt(world, client, auth, use_agent):  # noqa: F811
    case = await sc.awaiting_approval(world)
    use_agent(
        FakeAgent(
            [
                {"reason": {"card_refs": [f"case:{case['id']}"]}},
                {"__interrupt__": ({"tool": "send_email", "question": "Gửi email nhắc họp?"},)},
            ]
        )
    )
    events = parse((await post(client, auth, who="u-principal")).text)
    assert [e for e, _ in events] == ["meta", "status", "card", "interrupt"]
    assert events[2][1]["card"]["case_id"] == case["id"] and "done" not in [e for e, _ in events]


# ---------- 5. ủy quyền ----------


async def test_delegation_buttons_on_revoked_and_expired_ones(world, client, auth, grant):
    revoked = grant("u-bgh-a2", "campus-a", start=-5, end=30, revoked=True)
    expired = grant("u-bgh-b", "campus-b", start=-20, end=-2)
    soon = grant("u-bgh-a", "campus-b", start=-5, end=2)
    card = lambda r: r.json()["cards"][0]  # noqa: E731
    gone = card(await client.get(f"{T}/delegation:{revoked}", headers=auth("u-principal")))
    renew = next(a for a in gone["actions"] if a["id"] == "renew")
    assert renew["kind"] == "secondary" and renew["label"] == "Cấp lại ủy quyền" and "MỚI" in renew["confirm"]["consequence"]
    assert next(a for a in gone["actions"] if a["id"] == "revoke")["disabled_reason"]  # đã thu hồi: khóa
    old = card(await client.get(f"{T}/delegation:{expired}", headers=auth("u-principal")))
    assert [a["id"] for a in old["actions"]] == ["renew"]  # hết hạn: không còn gì để thu hồi
    assert next(a for a in old["actions"])["kind"] == "primary"
    near = card(await client.get(f"{T}/delegation:{soon}", headers=auth("u-principal")))
    assert next(a for a in near["actions"] if a["id"] == "renew")["kind"] == "primary"
