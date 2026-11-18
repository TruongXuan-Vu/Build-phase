"""Sau duyệt (Quy trình v2): bố trí, báo hoàn thành, xin miễn, xử lý xin miễn, dạy bù, danh sách bố trí."""

import pytest

API = "/api/v1/cases"


def code(r):
    return r.json()["error"]["code"]


# ---------- bố trí ----------


async def test_who_can_assign_dept_head_same_department_principal_delegated_bgh(flow, grant):
    # Đã xác nhận với trường 18/11: tổ trưởng cùng tổ điều phối; hiệu trưởng/BGH chỉ dự phòng
    grant("u-bgh-a", "campus-a")
    case = await flow.to_awaiting_substitute()
    for who in ("u-principal", "u-bgh-a"):
        await flow.assign(case, "u-teacher2", who, expect=403)  # tổ Toán còn tổ trưởng
    assert (await flow.assign(case, "u-teacher2", "u-head"))["state"] == "substitute_assigned"
    for who in ("u-principal", "u-bgh-a"):  # tổ trưởng là người xin nghỉ: lãnh đạo điều phối thay
        own = await flow.to_awaiting_substitute(owner="u-head")
        assert (await flow.assign(own, "u-teacher2", who))["state"] == "substitute_assigned", who


async def test_assign_denied_for_other_department_no_department_no_delegation_and_non_coordinators(flow):
    case = await flow.to_awaiting_substitute()
    await flow.assign(case, who="u-head-van", expect=404)  # tổ trưởng khác tổ không thấy ca (engine vẫn chặn 403)
    await flow.assign(case, who="u-head-nodept", expect=404)
    await flow.assign(case, who="u-teacher2", expect=403)
    await flow.assign(case, who="u-admin", expect=403)
    await flow.assign(case, who="u-bgh-a", expect=404)  # bgh chưa có ủy quyền: không thấy ca
    await flow.assign(case, who="u-principal-t2", expect=404)
    assert (await flow.get(case))["state"] == "awaiting_substitute"


async def test_requester_dept_head_cannot_assign_a_substitute_for_own_leave(flow):
    case = await flow.to_awaiting_substitute(owner="u-head")
    await flow.assign(case, "u-teacher2", "u-head", expect=403)
    assert (await flow.assign(case, "u-teacher2", "u-principal"))["state"] == "substitute_assigned"


async def test_assign_validates_the_substitute_and_writes_nothing(client, auth, flow):
    case = await flow.to_awaiting_substitute()
    for bad in (
        "u-teacher-t2",
        "u-principal",
        "u-admin",
        "u-teacher",
        "u-nobody",
    ):  # khác tenant, sai vai trò, chính chủ đơn
        r = await client.post(
            f"{API}/{case['id']}/assignment", json={"teacher_id": bad, "version": 3}, headers=auth("u-head")
        )
        assert (r.status_code, code(r), r.json()["error"]["fields"]) == (400, "validation_failed", ["teacher_id"]), bad
    r = await client.post(f"{API}/{case['id']}/assignment", json={"version": 3}, headers=auth("u-head"))
    assert (r.status_code, r.json()["error"]["fields"]) == (400, ["teacher_id"])
    detail = await flow.get(case)
    assert (detail["state"], detail["version"], detail["substitutes"]) == ("awaiting_substitute", 3, [])


async def test_dept_head_can_be_assigned_as_a_substitute(flow):
    case = await flow.to_awaiting_substitute()
    case = await flow.assign(case, "u-head-van", "u-head")
    assert case["substitutes"][0]["teacher_id"] == "u-head-van"


async def test_assign_state_and_version_errors(client, auth, flow, new_case):
    draft = await new_case()
    r = await client.post(
        f"{API}/{draft['id']}/assignment", json={"teacher_id": "u-teacher2", "version": 1}, headers=auth("u-principal")
    )
    assert (r.status_code, code(r)) == (409, "invalid_transition")
    case = await flow.to_awaiting_substitute()
    r = await client.post(
        f"{API}/{case['id']}/assignment", json={"teacher_id": "u-teacher2", "version": 2}, headers=auth("u-head")
    )
    assert (r.status_code, code(r)) == (409, "version_conflict")
    assigned = await flow.assign(case)
    r = await client.post(  # đã bố trí rồi: đổi người phải qua xin miễn
        f"{API}/{case['id']}/assignment",
        json={"teacher_id": "u-teacher-van", "version": assigned["version"]},
        headers=auth("u-head"),
    )
    assert (r.status_code, code(r)) == (409, "invalid_transition")


# ---------- người thay: hoàn thành ----------


async def test_only_the_assigned_substitute_reports_done(flow):
    case = await flow.to_substitute_assigned()
    for who in ("u-teacher", "u-head", "u-principal", "u-admin"):  # thấy ca nhưng không phải người được bố trí
        await flow.done(case, who, expect=403)
    await flow.done(case, "u-teacher-van", expect=404)  # giáo viên khác không thấy ca
    assert (await flow.get(case))["state"] == "substitute_assigned"
    assert (await flow.done(case, "u-teacher2"))["state"] == "completed"
    await flow.done(case, "u-teacher2", expect=409, version=5)  # đã xong: trạng thái cuối


async def test_report_done_needs_a_fresh_version_and_right_state(flow):
    awaiting = await flow.to_awaiting_substitute()
    await flow.done(awaiting, "u-principal", expect=409)  # chưa bố trí người thay
    case = await flow.assign(awaiting)
    await flow.done(case, "u-teacher2", expect=409, version=1)


# ---------- xin miễn ----------


async def test_exemption_requires_a_reason(client, auth, flow):
    case = await flow.to_substitute_assigned()
    r = await client.post(
        f"{API}/{case['id']}/exemption", json={"reason": "  ", "version": case["version"]}, headers=auth("u-teacher2")
    )
    assert (r.status_code, r.json()["error"]["fields"]) == (400, ["reason"])  # chỉ có khoảng trắng
    r = await client.post(
        f"{API}/{case['id']}/exemption", json={"version": case["version"]}, headers=auth("u-teacher2")
    )
    assert (r.status_code, r.json()["error"]["fields"]) == (400, ["reason"])
    assert (await flow.get(case))["state"] == "substitute_assigned"


async def test_only_the_assigned_substitute_can_ask_for_exemption_and_only_once(flow):
    case = await flow.to_substitute_assigned()
    await flow.exempt(case, "u-teacher", expect=403)  # chủ đơn thấy ca nhưng không phải người thay
    await flow.exempt(case, "u-teacher-van", expect=404)
    asked = await flow.exempt(case, "u-teacher2")
    await flow.exempt(asked, "u-teacher2", expect=409)  # đã xin rồi, đang chờ xử lý
    await flow.done(asked, "u-teacher2", expect=409)  # đang chờ xử lý: chưa báo hoàn thành được


# ---------- xử lý xin miễn ----------


async def test_resolve_exemption_who_and_validation(client, auth, flow, grant):
    case = await flow.exempt(await flow.to_substitute_assigned(), "u-teacher2")
    await flow.resolve(case, "u-head-van", "keep", expect=404)  # tổ trưởng khác tổ không thấy ca
    await flow.resolve(case, "u-teacher2", "keep", expect=403)
    await flow.resolve(case, "u-teacher", "keep", expect=403)
    await flow.resolve(case, "u-bgh-a", "keep", expect=404)  # bgh chưa ủy quyền
    url = f"{API}/{case['id']}/exemption/resolve"
    v = case["version"]
    r = await client.post(url, json={"option": "decline", "version": v}, headers=auth("u-head"))
    assert (r.status_code, r.json()["error"]["fields"]) == (400, ["option"])
    r = await client.post(url, json={"option": "replace", "version": v}, headers=auth("u-head"))
    assert (r.status_code, r.json()["error"]["fields"]) == (400, ["teacher_id"])
    r = await client.post(
        url, json={"option": "replace", "teacher_id": "u-teacher2", "version": v}, headers=auth("u-head")
    )
    assert (r.status_code, r.json()["error"]["fields"]) == (400, ["teacher_id"])  # phải chọn người khác
    r = await client.post(
        url, json={"option": "replace", "teacher_id": "u-principal", "version": v}, headers=auth("u-head")
    )
    assert r.status_code == 400
    assert (await flow.get(case))["state"] == "exemption_requested"
    grant("u-bgh-a", "campus-a")
    await flow.resolve(case, "u-bgh-a", "keep", expect=403)  # tổ còn tổ trưởng: BGH chỉ dự phòng
    assert (await flow.resolve(case, "u-head", "keep"))["state"] == "substitute_assigned"


async def test_resolve_requires_the_case_to_be_waiting_for_it(flow):
    case = await flow.to_substitute_assigned()
    await flow.resolve(case, "u-head", "keep", expect=409)


async def test_requester_dept_head_cannot_resolve_exemption_of_own_leave(flow):
    case = await flow.to_substitute_assigned(owner="u-head", coordinator="u-principal")
    case = await flow.exempt(case, "u-teacher2")
    await flow.resolve(case, "u-head", "keep", expect=403)
    assert (await flow.resolve(case, "u-principal", "keep"))["state"] == "substitute_assigned"


# ---------- dạy bù ----------


async def test_makeup_only_from_awaiting_substitute_and_only_coordinators(flow):
    case = await flow.to_awaiting_substitute()
    await flow.makeup(case, "u-head-van", expect=404)  # khác tổ: không thấy ca
    await flow.makeup(case, "u-teacher", expect=403)
    await flow.makeup(case, "u-admin", expect=403)
    assigned = await flow.assign(case)
    await flow.makeup(assigned, "u-head", expect=409)  # đã có người thay: muốn dạy bù phải qua xin miễn
    other = await flow.to_awaiting_substitute()
    await flow.makeup(other, "u-principal", expect=403)  # tổ còn tổ trưởng
    own = await flow.to_awaiting_substitute(owner="u-head")
    assert (await flow.makeup(own, "u-principal"))["state"] == "makeup_pending"


async def test_makeup_pending_can_be_cancelled_never_and_has_no_substitute(flow):
    case = await flow.makeup(await flow.to_awaiting_substitute(), "u-head")
    await flow.cancel(case, expect=409)
    await flow.assign(case, expect=409)
    assert (await flow.get(case))["substitutes"] == []


# ---------- danh sách bố trí ----------


async def test_substitutes_endpoint_roles_and_content(client, auth, flow, grant):
    case = await flow.to_awaiting_substitute()
    url = f"{API}/{case['id']}/substitutes"
    assert (await client.get(url, headers=auth("u-head"))).json() == []
    assigned = await flow.assign(case)
    rows = (await client.get(url, headers=auth("u-principal"))).json()
    assert [(p["teacher_id"], p["status"], p["violations"], p["exemption_reason"]) for p in rows] == [
        ("u-teacher2", "assigned", [], None)
    ]
    for uid in ("u-teacher", "u-teacher2", "u-admin"):
        assert (await client.get(url, headers=auth(uid))).status_code == 403
    assert (await client.get(url)).status_code == 401
    assert (await client.get(url, headers=auth("u-head-van"))).status_code == 404  # khác tổ: không thấy ca
    assert (await client.get(url, headers=auth("u-principal-t2"))).status_code == 404
    assert assigned["state"] == "substitute_assigned"


async def test_version_conflicts_on_post_approval_actions_change_nothing(flow):
    case = await flow.to_substitute_assigned()
    await flow.exempt(case, "u-teacher2", expect=409, version=1)
    await flow.done(case, "u-teacher2", expect=409, version=1)
    detail = await flow.get(case)
    assert (detail["state"], detail["version"]) == ("substitute_assigned", case["version"])
    assert [a["action"] for a in await flow.audit(case)] == [
        "case.create",
        "case.submit",
        "case.approve",
        "case.assign",
    ]


@pytest.mark.parametrize("who", ["u-teacher-t2", "u-head-t2", "u-bgh-t2", "u-principal-t2"])
async def test_other_tenant_gets_404_on_every_post_approval_endpoint(client, auth, flow, who):
    case = await flow.to_substitute_assigned()
    v = case["version"]
    for path, body in (
        ("/assignment", {"teacher_id": "u-teacher2"}),
        ("/report-done", {}),
        ("/exemption", {"reason": "x"}),
        ("/exemption/resolve", {"option": "keep"}),
        ("/makeup", {}),
    ):
        r = await client.post(f"{API}/{case['id']}{path}", json={**body, "version": v}, headers=auth(who))
        assert r.status_code in (403, 404), (who, path, r.status_code)  # 403 do route chặn vai trò, 404 do khác tenant
    assert (await flow.get(case))["version"] == v
