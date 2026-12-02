"""GET /threads, GET /threads/{id}, GET /cases/{id}/cards: phạm vi xem, nhóm luồng, ủy quyền, riêng tư của lý do xin miễn."""

import pytest

from tests.test_cards import scenarios as sc

T = "/api/v1/threads"
C = "/api/v1/cases"


@pytest.fixture
def world(flow, timetable):
    timetable(sc.SLOTS)
    return flow


async def threads(client, auth, who, **params):
    r = await client.get(T, params=params, headers=auth(who))
    assert r.status_code == 200, r.text
    return r.json()


async def test_login_required(client):
    assert (await client.get(T)).status_code == 401
    assert (await client.get(f"{T}/case:x")).status_code == 401
    assert (await client.get(f"{C}/x/cards")).status_code == 401


async def test_a_draft_is_only_the_requesters_thread(world, client, auth):
    case = await sc.draft(world)
    mine = await threads(client, auth, "u-teacher")
    assert [t["id"] for t in mine] == [f"case:{case['id']}"]
    assert (mine[0]["group"], mine[0]["subtitle"]) == ("need_action", "Nháp · Cần gửi duyệt")
    for other in ("u-principal", "u-head", "u-admin"):
        assert await threads(client, auth, other) == []
        r = await client.get(f"{T}/case:{case['id']}", headers=auth(other))
        assert r.status_code == 404


async def test_groups_follow_who_must_act(world, client, auth):
    case = await sc.awaiting_approval(world)
    tid = f"case:{case['id']}"
    assert [(t["id"], t["group"]) for t in await threads(client, auth, "u-teacher")] == [(tid, "waiting_others")]
    principal = (await threads(client, auth, "u-principal"))[0]
    assert (principal["id"], principal["group"], principal["subtitle"]) == (tid, "need_action", "Chờ duyệt · Cần bạn duyệt")
    assert principal["unread"] is True
    head = (await threads(client, auth, "u-head"))[0]
    # tổ trưởng không duyệt được, nhưng gói chưa có phương án nào: chuẩn bị gói là việc của tổ trưởng (UX v2)
    assert (head["group"], head["subtitle"]) == ("need_action", "Chờ duyệt · Cần chuẩn bị phương án")
    bgh = await threads(client, auth, "u-bgh-a")
    assert bgh and bgh[0]["group"] == "need_action"
    assert (await threads(client, auth, "u-bgh-a2"))[0]["group"] == "need_action"  # phó hiệu trưởng nào cũng duyệt được
    assert await threads(client, auth, "u-teacher-van") == []

    await world.decide(case, "u-principal")
    assert (await threads(client, auth, "u-teacher"))[0]["group"] == "waiting_others"
    # đã xác nhận với trường 18/11: tổ trưởng cùng tổ điều phối, hiệu trưởng chỉ dự phòng
    assert (await threads(client, auth, "u-head"))[0]["subtitle"] == "Chờ bố trí · Cần bố trí người thay"
    assert (await threads(client, auth, "u-principal"))[0]["group"] == "waiting_others"


async def test_group_filter_and_ordering(world, client, auth):
    await sc.awaiting_approval(world)
    done = await sc.rejected(world)
    everything = await threads(client, auth, "u-principal")
    assert [t["group"] for t in everything] == ["need_action", "done"]
    assert [t["id"] for t in await threads(client, auth, "u-principal", group="done")] == [f"case:{done['id']}"]
    assert len(await threads(client, auth, "u-principal", limit=1)) == 1
    r = await client.get(T, params={"group": "bogus"}, headers=auth("u-principal"))
    assert r.status_code == 400  # tham số sai theo định dạng lỗi chung


async def test_substitute_gets_a_thread_only_once_assigned_and_it_closes_after_reporting(world, client, auth):
    case = await sc.awaiting_substitute(world)
    assert await threads(client, auth, "u-teacher2") == []
    case = await world.assign(case, "u-teacher2")
    t = (await threads(client, auth, "u-teacher2"))[0]
    assert (t["group"], t["subtitle"]) == ("need_action", "Đã bố trí · Cần báo đã dạy xong")
    await world.done(case, "u-teacher2")
    t = (await threads(client, auth, "u-teacher2"))[0]
    assert t["group"] == "done"


async def test_a_substitute_who_was_released_loses_the_thread_unless_other_periods_remain(world, client, auth):
    case = await sc.exemption(world)  # u-teacher2 giữ tiết 1 (đang xin miễn) và tiết 2
    ids = [p["id"] for p in (await world.get(case))["periods"]]
    case = await world.resolve(case, "u-head", "makeup", period_ids=[ids[0]])
    assert await threads(client, auth, "u-teacher2")  # còn tiết 2 nên còn thấy
    case = await world.exempt(case, "u-teacher2", period_ids=[ids[1]], expect=409)  # hết lượt xin miễn
    other = await sc.awaiting_substitute(world)
    other_ids = [p["id"] for p in (await world.get(other))["periods"]]
    other = await world.assign_periods(other, [{"period_id": other_ids[0], "teacher_id": "u-teacher-van"}])
    assert any(t["id"] == f"case:{other['id']}" for t in await threads(client, auth, "u-teacher-van"))
    other = await world.exempt(other, "u-teacher-van", period_ids=[other_ids[0]])
    other = await world.resolve(other, "u-head", "makeup", period_ids=[other_ids[0]])
    assert not any(t["id"] == f"case:{other['id']}" for t in await threads(client, auth, "u-teacher-van"))


async def test_thread_detail_equals_case_cards_and_other_tenants_cannot_open_it(world, client, auth):
    case = await sc.partly_assigned(world)
    detail = await client.get(f"{T}/case:{case['id']}", headers=auth("u-principal"))
    cards = await client.get(f"{C}/{case['id']}/cards", headers=auth("u-principal"))
    assert detail.status_code == cards.status_code == 200
    assert detail.json()["cards"] == cards.json()
    assert detail.json()["thread"]["id"] == f"case:{case['id']}"
    for who in ("u-principal-t2", "u-teacher-van", "u-head-van"):
        assert (await client.get(f"{T}/case:{case['id']}", headers=auth(who))).status_code == 404
        assert (await client.get(f"{C}/{case['id']}/cards", headers=auth(who))).status_code == 404
    assert (await client.get(f"{T}/bogus", headers=auth("u-principal"))).status_code == 404
    assert (await client.get(f"{T}/case:", headers=auth("u-principal"))).status_code in (404, 405)


async def test_requester_never_sees_the_exemption_reason_in_cards(world, client, auth):
    case = await sc.exemption(world)  # u-teacher2 xin miễn với lý do mặc định của Flow.exempt
    reason = "Có việc gia đình đột xuất"
    for who in ("u-principal", "u-head"):
        text = (await client.get(f"{C}/{case['id']}/cards", headers=auth(who))).text
        assert reason in text, who
    mine = await client.get(f"{C}/{case['id']}/cards", headers=auth("u-teacher"))
    assert [c["type"] for c in mine.json()] == ["own_request"]
    assert reason not in mine.text
    assert reason not in (await client.get(f"{T}/case:{case['id']}", headers=auth("u-teacher"))).text


async def test_cards_carry_the_current_version_so_a_stale_click_is_a_409(world, client, auth):
    case = await sc.awaiting_approval(world)
    cards = (await client.get(f"{C}/{case['id']}/cards", headers=auth("u-principal"))).json()
    approve = next(a for c in cards for a in c["actions"] if a["id"] == "approve")
    assert approve["body_template"]["version"] == case["version"] and cards[0]["version"] == case["version"]
    await world.decide(case, "u-principal")  # người khác (hoặc chính bạn ở tab khác) đã duyệt
    r = await client.post(approve["path"], json=approve["body_template"], headers=auth("u-principal"))
    assert (r.status_code, r.json()["error"]["code"]) == (409, "invalid_transition")  # bị khóa, nêu ai đã duyệt
    assert "u-principal đã duyệt" in r.json()["error"]["message"]
    fresh = (await client.get(f"{C}/{case['id']}/cards", headers=auth("u-principal"))).json()
    assert next(c for c in fresh if c["type"] == "pending_approval")["actions"] == []  # đã duyệt: hết nút
    assert "đã duyệt đơn" in next(c for c in fresh if c["type"] == "pending_approval")["stamp"]["text"]


async def test_pending_card_for_a_vice_principal_has_no_delegation_wording(world, client, auth):
    case = await sc.awaiting_approval(world)
    cards = (await client.get(f"{C}/{case['id']}/cards", headers=auth("u-bgh-a"))).json()
    assert "ủy quyền" not in str(cards)


async def test_no_delegation_threads_any_more(world, client, auth):
    listed = await threads(client, auth, "u-principal")
    assert not [t for t in listed if t["id"].startswith("delegation:")]
    assert (await client.get(f"{T}/delegation:x", headers=auth("u-principal"))).status_code == 404
