"""Luồng gửi -> duyệt một bước qua HTTP (Quy trình v2): duyệt, ủy quyền, sửa lại, từ chối, hủy."""

from tests.test_cases.conftest import FRI, TUE

API = "/api/v1/cases"


async def test_happy_path_teacher_submits_and_principal_approves_in_one_step(flow, new_case):
    case = await new_case(date_to=FRI)  # số ngày không ảnh hưởng đường đi
    assert (case["state"], case["version"], case["campus_id"]) == ("draft", 1, "campus-a")

    case = await flow.submit(case)
    assert (case["state"], case["version"]) == ("awaiting_approval", 2)
    case = await flow.decide(case, "u-principal", note="Đồng ý")
    assert (case["state"], case["version"]) == ("awaiting_substitute", 3)  # MỘT bước duyệt là đủ

    detail = await flow.get(case)
    assert [(s["level"], s["approver_id"], s["decision"], s["note"]) for s in detail["approval_steps"]] == [
        (1, "u-principal", "approve", "Đồng ý")
    ]
    trail = await flow.audit(case)
    assert [(a["action"], a["actor_id"]) for a in trail] == [
        ("case.create", "u-teacher"),
        ("case.submit", "u-teacher"),
        ("case.approve", "u-principal"),
    ]
    assert [a["tool_result"]["to"] for a in trail] == ["draft", "awaiting_approval", "awaiting_substitute"]
    assert [a["tool_result"]["version"] for a in trail] == [1, 2, 3]  # mỗi lần ghi đúng một dòng audit


async def test_urgent_flag_does_not_change_the_flow(flow, new_case):
    case = await flow.submit(await new_case(date_to=FRI, urgent=True))
    assert case["state"] == "awaiting_approval"
    case = await flow.decide(case, "u-principal")
    assert case["state"] == "awaiting_substitute" and case["urgent"] is True


async def test_dept_head_and_bgh_submit_like_teachers_and_principal_approves(flow, new_case):
    for owner in ("u-head", "u-bgh-a"):
        case = await flow.submit(await new_case(owner=owner), owner)
        case = await flow.decide(case, "u-principal")
        assert case["state"] == "awaiting_substitute", owner


# ---------- ủy quyền ----------


async def test_delegated_bgh_approves_and_audit_records_acting_for(flow, new_case, grant):
    grant("u-bgh-a", "campus-a")
    case = await flow.submit(await new_case())
    case = await flow.decide(case, "u-bgh-a", note="Duyệt thay")
    assert case["state"] == "awaiting_substitute"
    trail = await flow.audit(case)
    approve = next(a for a in trail if a["action"] == "case.approve")
    assert approve["actor_id"] == "u-bgh-a"
    assert approve["tool_result"]["acting_for"] == "u-principal"  # hiệu trưởng đã ủy quyền
    detail = await flow.get(case)
    assert detail["approval_steps"][0]["approver_id"] == "u-bgh-a"


async def test_principal_direct_approval_has_no_acting_for(flow, new_case):
    case = await flow.submit(await new_case())
    await flow.decide(case, "u-principal")
    approve = next(a for a in await flow.audit(case) if a["action"] == "case.approve")
    assert "acting_for" not in approve["tool_result"]


async def test_delegated_bgh_can_reject_and_request_changes_too(flow, new_case, grant):
    grant("u-bgh-a", "campus-a")
    a = await flow.submit(await new_case())
    assert (await flow.decide(a, "u-bgh-a", "reject", note="Trùng kỳ thi"))["state"] == "rejected"
    b = await flow.submit(await new_case())
    assert (await flow.decide(b, "u-bgh-a", "request_changes", note="Bổ sung"))["state"] == "changes_requested"


async def test_bgh_with_expired_or_revoked_or_not_yet_valid_delegation_gets_403(flow, new_case, grant):
    cases = {}
    for name, kw in {
        "expired": dict(start=-30, end=-1),
        "revoked": dict(start=-5, end=30, revoked=True),
        "future": dict(start=3, end=30),
    }.items():
        cases[name] = await flow.submit(await new_case())
        grant("u-bgh-a", "campus-a", **kw)
        await flow.decide(cases[name], "u-bgh-a", expect=403)
        assert (await flow.get(cases[name]))["state"] == "awaiting_approval"  # không ủy quyền nào hiệu lực


async def test_expired_delegation_message_is_clear(client, auth, flow, new_case, grant):
    grant("u-bgh-a", "campus-a", start=-30, end=-1)
    case = await flow.submit(await new_case())
    r = await client.post(
        f"{API}/{case['id']}/decision", json={"action": "approve", "version": 2}, headers=auth("u-bgh-a")
    )
    assert r.status_code == 403 and "hết hạn hoặc bị thu hồi" in r.json()["error"]["message"]


async def test_bgh_from_another_campus_or_without_delegation_cannot_touch_the_case(flow, new_case, grant):
    grant("u-bgh-b", "campus-b")  # có ủy quyền, nhưng cho cơ sở khác
    case = await flow.submit(await new_case())  # đơn ở campus-a
    await flow.decide(case, "u-bgh-b", expect=404)  # không thấy ca của cơ sở khác
    await flow.decide(case, "u-bgh-a2", expect=404)  # bgh cùng cơ sở nhưng chưa được ủy quyền
    assert (await flow.get(case))["state"] == "awaiting_approval"


async def test_delegation_is_per_campus_bgh_b_approves_campus_b_only(flow, new_case, grant):
    grant("u-bgh-b", "campus-b")
    case_b = await flow.submit(await new_case(owner="u-teacher-b"), "u-teacher-b")
    case_a = await flow.submit(await new_case())
    assert (await flow.decide(case_b, "u-bgh-b"))["state"] == "awaiting_substitute"
    await flow.decide(case_a, "u-bgh-b", expect=404)


async def test_bgh_requests_are_only_approved_by_principal_even_with_delegation(flow, new_case, grant):
    grant("u-bgh-a2", "campus-a")
    case = await flow.submit(await new_case(owner="u-bgh-a"), "u-bgh-a")
    await flow.decide(case, "u-bgh-a2", expect=403)  # không duyệt chéo giữa các bgh
    await flow.decide(case, "u-bgh-a", expect=403)  # càng không tự duyệt
    assert (await flow.decide(case, "u-principal"))["state"] == "awaiting_substitute"


async def test_revoking_through_the_api_takes_effect_immediately(client, auth, flow, new_case):
    r = await client.post(
        "/api/v1/delegations",
        json={"delegate_id": "u-bgh-a", "campus_id": "campus-a", "valid_from": "2020-01-01", "valid_to": "2999-12-31"},
        headers=auth("u-principal"),
    )
    d = r.json()
    one = await flow.submit(await new_case())
    assert (await flow.decide(one, "u-bgh-a"))["state"] == "awaiting_substitute"
    await client.delete(f"/api/v1/delegations/{d['id']}", headers=auth("u-principal"))
    two = await flow.submit(await new_case())
    await flow.decide(two, "u-bgh-a", expect=403)


# ---------- ai không được duyệt ----------


async def test_dept_head_teacher_admin_cannot_approve(flow, new_case):
    case = await flow.submit(await new_case())
    for who in ("u-head", "u-head-van", "u-teacher", "u-teacher2", "u-admin"):
        await flow.decide(case, who, expect=403)
    await flow.decide(case, "u-head-t2", expect=403)  # route chặn trước, không cần biết ca
    assert (await flow.get(case))["state"] == "awaiting_approval"


async def test_dept_head_cannot_approve_even_own_departments_case_but_can_still_see_it(flow, new_case):
    case = await flow.submit(await new_case())
    assert (await flow.get(case, "u-head"))["id"] == case["id"]  # thấy đơn cùng tổ
    await flow.decide(case, "u-head", expect=403)


async def test_principal_cannot_create_a_case(client, auth):
    body = {"leave_type": "annual", "date_from": "2026-11-23", "date_to": "2026-11-24", "reason": "x"}
    r = await client.post(API, json=body, headers=auth("u-principal"))
    assert r.status_code == 403 and "ngoài hệ thống" in r.json()["error"]["message"]


# ---------- hai người duyệt cùng lúc ----------


async def test_two_approvers_only_one_wins_the_second_gets_409(flow, new_case, grant):
    grant("u-bgh-a", "campus-a")
    case = await flow.submit(await new_case())
    first = await flow.decide(case, "u-principal", version=case["version"])
    assert first["state"] == "awaiting_substitute"
    # người thứ hai còn giữ version cũ: version_conflict; có version mới: ca không còn chờ duyệt
    stale = await flow.decide(case, "u-bgh-a", expect=409, version=case["version"])
    assert stale["error"]["code"] == "version_conflict"
    fresh = await flow.decide(case, "u-bgh-a", expect=409, version=first["version"])
    assert fresh["error"]["code"] == "invalid_transition"
    steps = (await flow.get(case))["approval_steps"]
    assert [s["approver_id"] for s in steps] == ["u-principal"]  # đúng một quyết định được ghi
    assert len([a for a in await flow.audit(case) if a["action"] == "case.approve"]) == 1


# ---------- yêu cầu sửa, từ chối, hủy ----------


async def test_request_changes_edit_resubmit_then_approve(flow, new_case):
    case = await flow.submit(await new_case())
    case = await flow.decide(case, "u-principal", "request_changes", note="Cần minh chứng")
    assert case["state"] == "changes_requested"
    case = await flow.patch(case, reason="Đã bổ sung", date_to=TUE)
    assert case["state"] == "changes_requested"
    case = await flow.submit(case)
    assert case["state"] == "awaiting_approval"  # gửi lại vào lại bước duyệt duy nhất
    case = await flow.decide(case, "u-principal")
    assert case["state"] == "awaiting_substitute"
    detail = await flow.get(case)
    assert [s["decision"] for s in detail["approval_steps"]] == ["request_changes", "approve"]


async def test_reject_is_final(flow, new_case):
    case = await flow.submit(await new_case())
    case = await flow.decide(case, "u-principal", "reject", note="Trùng kỳ kiểm tra")
    assert case["state"] == "rejected"
    await flow.decide(case, "u-principal", expect=409)
    await flow.submit(case, expect=409)
    await flow.patch(case, expect=409, reason="x")
    await flow.cancel(case, expect=409)
    assert (await flow.get(case))["approval_steps"][-1]["note"] == "Trùng kỳ kiểm tra"


async def test_cancel_before_approval_but_not_after(flow, new_case):
    case = await flow.cancel(await flow.submit(await new_case()))
    assert (case["state"], case["version"]) == ("cancelled", 3)
    await flow.decide(case, "u-principal", expect=409)
    approved = await flow.to_awaiting_substitute()
    await flow.cancel(approved, expect=409)  # hủy ca đã duyệt cần cả hai bên, chưa hỗ trợ


async def test_other_tenant_cannot_touch_a_case_at_all(client, auth, flow, new_case):
    case = await flow.submit(await new_case())
    other = auth("u-principal-t2")
    for r in (
        await client.get(f"{API}/{case['id']}", headers=other),
        await client.get(f"{API}/{case['id']}/audit", headers=other),
        await client.post(f"{API}/{case['id']}/decision", json={"action": "approve", "version": 2}, headers=other),
    ):
        assert r.status_code == 404
    assert (await client.get(API, headers=other)).json() == []
    assert (await flow.get(case))["state"] == "awaiting_approval"
