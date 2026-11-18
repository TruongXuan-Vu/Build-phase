"""Thẻ pending_approval cho người duyệt có bằng chứng: số dư phép, giấy tờ, trích quy chế kèm cờ đã đối chiếu."""

C = "/api/v1/cases"


def _pending(cards):
    return next(c for c in cards if c["type"] == "pending_approval")


async def test_approver_sees_balance_check_and_verified_citation(client, auth, flow):
    case = await flow.submit(await flow._create("u-teacher"), "u-teacher")
    card = _pending((await client.get(f"{C}/{case['id']}/cards", headers=auth("u-principal"))).json())
    checks = next(b for b in card["blocks"] if b["type"] == "checks")["items"]
    assert checks[0]["title"] == "Số dư phép" and checks[0]["level"] == "ok" and "hạn mức 12 ngày" in checks[0]["result"]
    cites = [b for b in card["blocks"] if b["type"] == "citation"]
    assert cites[0]["verified"] is True and "Nghỉ phép năm: tối đa 12 ngày" in cites[0]["quote"]
    law = next((c for c in cites[1:] if "Bộ luật Lao động" in c["source"]), None)
    assert law is not None and law["verified"] is True and "12 ngày làm việc" in law["quote"]


async def test_sick_leave_warns_about_paperwork(client, auth, flow):
    r = await client.post(
        C,
        json={"leave_type": "sick", "date_from": "2026-11-23", "date_to": "2026-11-24", "reason": "Ốm", "urgent": False},
        headers=auth("u-teacher"),
    )
    case = await flow.submit(r.json(), "u-teacher")
    card = _pending((await client.get(f"{C}/{case['id']}/cards", headers=auth("u-principal"))).json())
    checks = next(b for b in card["blocks"] if b["type"] == "checks")["items"]
    assert any(i["title"] == "Giấy tờ" and i["level"] == "warn" for i in checks)


async def test_requester_and_non_approvers_get_no_evidence(client, auth, flow):
    case = await flow.submit(await flow._create("u-teacher"), "u-teacher")
    for who in ("u-teacher", "u-head"):
        r = await client.get(f"{C}/{case['id']}/cards", headers=auth(who))
        if r.status_code != 200:
            continue
        for card in r.json():
            assert not [b for b in card["blocks"] if b["type"] in ("checks", "citation")], (who, card["type"])
