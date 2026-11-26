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
    # Giáo viên là viên chức: căn cứ nghỉ hằng năm là Thông tư 05/2025 (nghỉ hè), không phải 12 ngày của Bộ luật Lao động
    # (review 25/11/2026). Thẻ không được trích BLLĐ Điều 113 làm căn cứ "đã đối chiếu" cho đơn nghỉ phép năm của giáo viên.
    # Căn cứ phải là nguyên văn TT05 Điều 6 (đã đối chiếu), không phải ghi chép "chưa đối chiếu" của nhóm (PHAMVI-...).
    assert len(cites) == 2
    law = cites[1]
    assert law["verified"] is True and "Thông tư 05/2025" in law["source"]
    assert "Thời gian nghỉ hằng năm của giáo viên gồm" in law["quote"] and "nghỉ hè" in law["quote"]
    assert "12 ngày làm việc" not in law["quote"]


async def test_legal_basis_falls_back_to_verbatim_search_never_team_notes(client, auth, flow, monkeypatch):
    import src.packs as packs

    real = packs.get_pack()
    stripped = real.model_copy(
        update={"leave_types": [lt.model_copy(update={"legal_basis": []}) for lt in real.leave_types]}
    )
    monkeypatch.setattr(packs, "get_pack", lambda: stripped)
    case = await flow.submit(await flow._create("u-teacher"), "u-teacher")
    card = _pending((await client.get(f"{C}/{case['id']}/cards", headers=auth("u-principal"))).json())
    cites = [b for b in card["blocks"] if b["type"] == "citation"]
    # Không khai báo legal_basis: thẻ tự tìm, nhưng bỏ qua ghi chép của nhóm nên căn cứ vẫn là đoạn đã đối chiếu
    assert len(cites) == 2 and cites[1]["verified"] is True
    assert "ghi chú của nhóm" not in cites[1]["source"]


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
    cites = [b for b in card["blocks"] if b["type"] == "citation"]
    law = cites[-1]
    assert law["verified"] is True and "Bảo hiểm xã hội" in law["source"] and "chế độ ốm đau" in law["quote"]


async def test_requester_and_non_approvers_get_no_evidence(client, auth, flow):
    case = await flow.submit(await flow._create("u-teacher"), "u-teacher")
    for who in ("u-teacher", "u-head"):
        r = await client.get(f"{C}/{case['id']}/cards", headers=auth(who))
        if r.status_code != 200:
            continue
        for card in r.json():
            assert not [b for b in card["blocks"] if b["type"] in ("checks", "citation")], (who, card["type"])
