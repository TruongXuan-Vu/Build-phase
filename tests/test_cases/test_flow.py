"""Luồng đầu đến cuối qua HTTP (Quy trình v2): gửi -> duyệt một bước -> bố trí -> hoàn thành / xin miễn / dạy bù."""

from tests.test_cases.conftest import FRI, TUE

API = "/api/v1/cases"


async def test_happy_path_principal_approves_dept_head_assigns_substitute_reports_done(flow, new_case):
    case = await new_case(date_to=FRI)  # số ngày không ảnh hưởng đường đi
    assert (case["state"], case["version"], case["campus_id"]) == ("draft", 1, "campus-a")

    case = await flow.submit(case)
    assert (case["state"], case["version"]) == ("awaiting_approval", 2)
    case = await flow.decide(case, "u-principal", note="Đồng ý")
    assert (case["state"], case["version"]) == ("awaiting_substitute", 3)  # MỘT bước duyệt là đủ
    case = await flow.assign(case, "u-teacher2", "u-head")  # tổ trưởng cùng tổ bố trí
    assert (case["state"], case["version"]) == ("substitute_assigned", 4)
    assert [(s["teacher_id"], s["status"]) for s in case["substitutes"]] == [("u-teacher2", "assigned")]
    case = await flow.done(case, "u-teacher2")  # người thay báo hoàn thành
    assert (case["state"], case["version"]) == ("completed", 5)
    assert [s["status"] for s in case["substitutes"]] == ["done"]

    detail = await flow.get(case)
    assert [(s["level"], s["approver_id"], s["decision"], s["note"]) for s in detail["approval_steps"]] == [
        (1, "u-principal", "approve", "Đồng ý")
    ]
    trail = await flow.audit(case)
    assert [(a["action"], a["actor_id"]) for a in trail] == [
        ("case.create", "u-teacher"),
        ("case.submit", "u-teacher"),
        ("case.approve", "u-principal"),
        ("case.assign", "u-head"),
        ("case.report_done", "u-teacher2"),
    ]
    assert [a["tool_result"]["to"] for a in trail] == [
        "draft",
        "awaiting_approval",
        "awaiting_substitute",
        "substitute_assigned",
        "completed",
    ]
    assert [a["tool_result"]["version"] for a in trail] == [1, 2, 3, 4, 5]  # mỗi lần ghi đúng một dòng audit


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
    assigned = await flow.to_substitute_assigned()
    await flow.cancel(assigned, expect=409)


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


# ---------- xin miễn: ba hướng xử lý ----------


async def test_exemption_keep_the_assignment(flow):
    case = await flow.to_substitute_assigned()
    case = await flow.exempt(case, "u-teacher2", reason="Trùng lịch họp phụ huynh")
    assert case["state"] == "exemption_requested"
    assert case["substitutes"][0]["status"] == "exemption_requested"
    assert case["substitutes"][0]["exemption_reason"] == "Trùng lịch họp phụ huynh"
    case = await flow.resolve(case, "u-head", "keep", note="Không có người khác")
    assert case["state"] == "substitute_assigned"
    assert [(s["teacher_id"], s["status"]) for s in case["substitutes"]] == [("u-teacher2", "assigned")]
    case = await flow.done(case, "u-teacher2")
    assert case["state"] == "completed"


async def test_exemption_replace_with_another_teacher(flow):
    case = await flow.to_substitute_assigned()
    case = await flow.exempt(case, "u-teacher2")
    case = await flow.resolve(case, "u-head", "replace", teacher="u-teacher-van")
    assert case["state"] == "substitute_assigned"
    assert [(s["teacher_id"], s["status"]) for s in case["substitutes"]] == [
        ("u-teacher2", "released"),
        ("u-teacher-van", "assigned"),
    ]
    await flow.done(case, "u-teacher2", expect=404)  # người cũ bị thay (released) không còn thấy ca
    assert (await flow.done(case, "u-teacher-van"))["state"] == "completed"


async def test_exemption_resolved_by_scheduling_a_makeup(flow, grant):
    grant("u-bgh-a", "campus-a")
    case = await flow.to_substitute_assigned(owner="u-head", coordinator="u-principal")  # tổ trưởng nghỉ: lãnh đạo điều phối
    case = await flow.exempt(case, "u-teacher2")
    case = await flow.resolve(case, "u-bgh-a", "makeup")  # BGH được ủy quyền xử lý (dự phòng)
    assert case["state"] == "makeup_pending"
    assert [s["status"] for s in case["substitutes"]] == ["released"]
    resolve = next(a for a in await flow.audit(case) if a["action"] == "case.resolve_exemption")
    assert resolve["tool_result"]["option"] == "makeup" and resolve["tool_result"]["acting_for"] == "u-principal"


async def test_no_substitute_found_goes_to_makeup_pending_then_completed(flow):
    case = await flow.to_awaiting_substitute()
    case = await flow.makeup(case, "u-head", note="Dạy bù thứ Bảy")
    assert case["state"] == "makeup_pending"
    await flow.done(case, "u-teacher", expect=403)  # chính người xin nghỉ không tự xác nhận
    await flow.done(case, "u-teacher2", expect=404)  # giáo viên không liên quan không thấy ca
    await flow.done(case, "u-head", expect=400)  # xác nhận dạy bù phải có ngày dạy bù
    case = await flow.done(case, "u-head", makeup_date="2026-12-02")  # người điều phối xác nhận đã dạy bù
    assert case["state"] == "completed"
    assert [a["action"] for a in await flow.audit(case)][-2:] == ["case.schedule_makeup", "case.report_done"]


async def test_substitute_cannot_decline_there_is_no_such_endpoint(client, auth, flow):
    case = await flow.to_substitute_assigned()
    for path in ("substitute-response", "decline", "reject"):
        r = await client.post(
            f"{API}/{case['id']}/{path}",
            json={"action": "decline", "version": case["version"]},
            headers=auth("u-teacher2"),
        )
        assert r.status_code in (404, 405)
    assert (await flow.get(case))["state"] == "substitute_assigned"
