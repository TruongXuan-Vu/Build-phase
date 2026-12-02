"""Thẻ theo pack: vai trò đọc từ pack (không viết cứng ở card builder); pack doanh nghiệp không có luồng bố trí người thay."""

from tests.test_cases.test_pack_roles import CASES, create

T = "/api/v1/threads"


async def test_bo07_manager_gets_an_approval_card_and_no_substitute_cards(client, bo07):
    case = await create(client, bo07["b-emp"])
    await client.post(f"{CASES}/{case['id']}/submit", json={"version": case["version"]}, headers=bo07["b-emp"])

    cards = (await client.get(f"{CASES}/{case['id']}/cards", headers=bo07["b-mgr"])).json()
    assert [c["type"] for c in cards] == ["pending_approval"]
    assert [(a["id"], a["disabled_reason"]) for a in cards[0]["actions"]] == [
        ("approve", None),
        ("request_changes", None),
        ("reject", None),
    ]
    assert [t["group"] for t in (await client.get(T, headers=bo07["b-mgr"])).json()] == ["need_action"]

    # nhân viên khác cùng cơ sở không xem được đơn của người khác; người tạo thấy thẻ của mình
    assert (await client.get(f"{CASES}/{case['id']}/cards", headers=bo07["b-emp2"])).status_code == 404
    own = (await client.get(f"{CASES}/{case['id']}/cards", headers=bo07["b-emp"])).json()
    assert [c["type"] for c in own] == ["own_request"]

    approve = cards[0]["actions"][0]
    done = await client.post(approve["path"], json=approve["body_template"], headers=bo07["b-mgr"])
    assert done.status_code == 200, done.text
    after = (await client.get(f"{CASES}/{case['id']}/cards", headers=bo07["b-mgr"])).json()
    assert [c["type"] for c in after] == ["pending_approval"] and after[0]["actions"] == []  # không có thẻ bố trí


async def test_bo07_approval_buttons_are_locked_for_the_wrong_roles(client, bo07):
    case = await create(client, bo07["b-emp"])
    await client.post(f"{CASES}/{case['id']}/submit", json={"version": case["version"]}, headers=bo07["b-emp"])
    deputy = (await client.get(f"{CASES}/{case['id']}/cards", headers=bo07["b-dep"]))
    assert deputy.status_code == 200  # phó phòng cùng quyền duyệt, không cần ủy quyền
    assert next(a for a in deputy.json()[0]["actions"] if a["id"] == "approve")["disabled_reason"] is None
    other = await client.get(f"{CASES}/{case['id']}/cards", headers=bo07["b-emp2"])
    assert other.status_code == 404  # nhân viên khác không thấy đơn


async def test_renamed_roles_drive_the_buttons(client, renamed):
    case = await create(client, renamed["n-gv"])
    await client.post(f"{CASES}/{case['id']}/submit", json={"version": case["version"]}, headers=renamed["n-gv"])
    principal = (await client.get(f"{CASES}/{case['id']}/cards", headers=renamed["n-ht"])).json()
    assert all(a["disabled_reason"] is None for a in principal[0]["actions"])
    head = (await client.get(f"{CASES}/{case['id']}/cards", headers=renamed["n-tt"])).json()
    locked = {a["disabled_reason"] for a in head[0]["actions"]}
    assert len(locked) == 1 and "không duyệt đơn" in locked.pop()
