"""Test từng endpoint /api/v1/cases (Quy trình v2): vai trò, validate, tenant, version, If-Match, audit."""

import pytest

from tests.test_cases.conftest import FRI, MON, TUE

API = "/api/v1/cases"


def code(r):
    return r.json()["error"]["code"]


# ---------- tạo ----------


async def test_create_returns_draft_v1_with_requester_campus_and_tenant_from_token(client, auth):
    r = await client.post(
        API,
        json={"leave_type": "annual", "date_from": MON, "date_to": TUE, "reason": "Việc nhà", "tenant_id": "t2"},
        headers=auth("u-teacher"),
    )
    assert r.status_code == 201
    body = r.json()
    assert (body["state"], body["version"], body["working_days"]) == ("draft", 1, 2)
    assert (body["requester_id"], body["tenant_id"]) == ("u-teacher", "t1")  # tenant_id từ client bị bỏ qua
    assert body["campus_id"] == "campus-a"  # cơ sở của người tạo, dùng để định tuyến duyệt


@pytest.mark.parametrize("who, campus", [("u-teacher", "campus-a"), ("u-head", "campus-a"), ("u-bgh-b", "campus-b")])
async def test_teacher_dept_head_and_bgh_can_create(client, auth, who, campus):
    r = await client.post(
        API, json={"leave_type": "annual", "date_from": MON, "date_to": TUE, "reason": "x"}, headers=auth(who)
    )
    assert (r.status_code, r.json()["campus_id"], r.json()["requester_id"]) == (201, campus, who)


async def test_principal_cannot_create_with_a_clear_reason_and_others_get_generic_403(client, auth):
    body = {"leave_type": "annual", "date_from": MON, "date_to": TUE, "reason": "x"}
    r = await client.post(API, json=body, headers=auth("u-principal"))
    assert (r.status_code, code(r)) == (403, "forbidden")
    assert "ngoài hệ thống" in r.json()["error"]["message"]
    r = await client.post(API, json=body, headers=auth("u-admin"))
    assert r.status_code == 403 and "ngoài hệ thống" not in r.json()["error"]["message"]
    assert (await client.post(API, json=body)).status_code == 401


async def test_create_validation_errors_are_400_with_fields(client, auth):
    r = await client.post(API, json={"leave_type": "annual", "date_from": MON}, headers=auth("u-teacher"))
    assert (r.status_code, code(r)) == (400, "validation_failed")
    assert set(r.json()["error"]["fields"]) == {"date_to", "reason"}
    r = await client.post(
        API, json={"leave_type": "annual", "date_from": TUE, "date_to": MON, "reason": "x"}, headers=auth("u-teacher")
    )
    assert (r.status_code, r.json()["error"]["fields"]) == (400, ["date_to"])
    r = await client.post(
        API,
        json={"leave_type": "annual", "date_from": "2026-11-28", "date_to": "2026-11-29", "reason": "x"},
        headers=auth("u-teacher"),
    )
    assert (r.status_code, code(r)) == (400, "validation_failed")  # chỉ có cuối tuần


# ---------- xem ----------


async def test_get_detail_shape_and_hidden_from_others(client, auth, new_case):
    c = await new_case()
    r = await client.get(f"{API}/{c['id']}", headers=auth("u-teacher"))
    assert r.status_code == 200
    d = r.json()
    assert (d["approval_steps"], d["substitutes"], d["impact"], d["citations"]) == ([], [], None, [])
    for board in ("u-principal", "u-bgh-a"):  # Ban Giám hiệu xem cả trường (một cơ sở, không ủy quyền)
        assert (await client.get(f"{API}/{c['id']}", headers=auth(board))).status_code == 200
    for uid in ("u-teacher2", "u-teacher-van", "u-head-van", "u-teacher-t2", "u-principal-t2"):
        r = await client.get(f"{API}/{c['id']}", headers=auth(uid))
        assert (r.status_code, code(r)) == (404, "not_found"), uid
    assert (await client.get(f"{API}/khong-co", headers=auth("u-principal"))).status_code == 404
    assert (await client.get(f"{API}/{c['id']}")).status_code == 401


async def test_list_scoping_and_filters(client, auth, new_case, flow):
    mine = await new_case()
    other_dept = await new_case(owner="u-teacher-van")
    other_tenant = await new_case(owner="u-teacher-t2")
    await flow.submit(mine)

    def ids(r):
        return {c["id"] for c in r.json()}

    assert ids(await client.get(API, headers=auth("u-teacher"))) == {mine["id"]}
    assert ids(await client.get(API, headers=auth("u-principal"))) == {mine["id"], other_dept["id"]}
    assert ids(await client.get(API, headers=auth("u-principal-t2"))) == {other_tenant["id"]}
    assert ids(await client.get(API, params={"state": "awaiting_approval"}, headers=auth("u-principal"))) == {
        mine["id"]
    }
    assert ids(await client.get(API, params={"state": "draft"}, headers=auth("u-principal"))) == {other_dept["id"]}
    assert ids(await client.get(API, params={"from": "2026-12-01"}, headers=auth("u-principal"))) == set()
    assert (await client.get(API)).status_code == 401


# ---------- sửa, gửi ----------


async def test_patch_updates_and_bumps_version(client, auth, new_case):
    c = await new_case()
    r = await client.patch(
        f"{API}/{c['id']}", json={"version": 1, "reason": "Đổi lý do", "date_to": FRI}, headers=auth("u-teacher")
    )
    assert r.status_code == 200
    assert (r.json()["version"], r.json()["reason"], r.json()["working_days"]) == (2, "Đổi lý do", 5)


async def test_patch_errors(client, auth, new_case):
    c = await new_case()
    url = f"{API}/{c['id']}"
    r = await client.patch(url, json={"version": 1}, headers=auth("u-teacher"))
    assert (r.status_code, code(r)) == (400, "validation_failed")  # không có gì để sửa
    r = await client.patch(url, json={"reason": "x"}, headers=auth("u-teacher"))
    assert (r.status_code, r.json()["error"]["fields"]) == (400, ["version"])
    r = await client.patch(url, json={"version": 5, "reason": "x"}, headers=auth("u-teacher"))
    assert (r.status_code, code(r)) == (409, "version_conflict")
    r = await client.patch(url, json={"version": 1, "reason": "x"}, headers=auth("u-principal"))
    assert (r.status_code, code(r)) == (403, "forbidden")  # route chặn vai trò hiệu trưởng
    r = await client.patch(url, json={"version": 1, "reason": "x"}, headers=auth("u-teacher2"))
    assert (r.status_code, code(r)) == (404, "not_found")
    await client.post(f"{url}/submit", json={"version": 1}, headers=auth("u-teacher"))
    r = await client.patch(url, json={"version": 2, "reason": "x"}, headers=auth("u-teacher"))
    assert (r.status_code, code(r)) == (409, "invalid_transition")


async def test_submit_goes_to_awaiting_approval_for_every_requester_role(flow, new_case):
    for owner in ("u-teacher", "u-head", "u-bgh-a"):
        c = await new_case(owner=owner)
        c = await flow.submit(c, owner)
        assert (c["state"], c["version"]) == ("awaiting_approval", 2), owner


async def test_submit_errors(client, auth, new_case):
    c = await new_case()
    url = f"{API}/{c['id']}/submit"
    assert (await client.post(url, json={}, headers=auth("u-teacher"))).status_code == 400
    assert (await client.post(url, json={"version": 1}, headers=auth("u-principal"))).status_code == 403
    assert (await client.post(url, json={"version": 1}, headers=auth("u-teacher2"))).status_code == 404
    assert (await client.post(url, json={"version": 9}, headers=auth("u-teacher"))).status_code == 409
    assert (await client.post(url, json={"version": 1}, headers=auth("u-teacher"))).status_code == 200
    r = await client.post(url, json={"version": 2}, headers=auth("u-teacher"))
    assert (r.status_code, code(r)) == (409, "invalid_transition")


# ---------- quyết định (route) ----------


async def test_decision_route_roles_dept_head_gets_a_clear_403(client, auth, new_case, flow):
    c = await flow.submit(await new_case())
    url = f"{API}/{c['id']}/decision"
    body = {"action": "approve", "version": 2}
    r = await client.post(url, json=body, headers=auth("u-head"))
    assert (r.status_code, code(r)) == (403, "forbidden")
    assert "Tổ trưởng chuyên môn không duyệt" in r.json()["error"]["message"]
    for uid in ("u-teacher", "u-admin"):
        assert (await client.post(url, json=body, headers=auth(uid))).status_code == 403
    assert (await client.post(url, json=body)).status_code == 401
    assert (await client.get(f"{API}/{c['id']}", headers=auth("u-principal"))).json()["state"] == "awaiting_approval"


async def test_decision_validation_and_version(client, auth, new_case, flow):
    c = await flow.submit(await new_case())
    url = f"{API}/{c['id']}/decision"
    r = await client.post(url, json={"action": "explode", "version": 2}, headers=auth("u-principal"))
    assert (r.status_code, r.json()["error"]["fields"]) == (400, ["action"])
    r = await client.post(url, json={"action": "request_changes", "version": 2}, headers=auth("u-principal"))
    assert (r.status_code, r.json()["error"]["fields"]) == (400, ["note"])
    r = await client.post(url, json={"action": "approve", "version": 1}, headers=auth("u-principal"))
    assert (r.status_code, code(r)) == (409, "version_conflict")
    r = await client.post(url, json={"action": "approve", "version": 2, "note": "OK"}, headers=auth("u-principal"))
    assert (r.status_code, r.json()["state"], r.json()["version"]) == (200, "awaiting_substitute", 3)


async def test_decision_on_draft_is_invalid_transition(client, auth, new_case):
    c = await new_case()
    r = await client.post(
        f"{API}/{c['id']}/decision", json={"action": "approve", "version": 1}, headers=auth("u-principal")
    )
    assert (r.status_code, code(r)) == (409, "invalid_transition")


# ---------- hủy ----------


async def test_cancel_uses_if_match_header(client, auth, new_case):
    c = await new_case()
    url = f"{API}/{c['id']}"
    r = await client.delete(url, headers=auth("u-teacher"))
    assert (r.status_code, code(r), r.json()["error"]["fields"]) == (400, "validation_failed", ["If-Match"])
    assert (await client.delete(url, headers={**auth("u-teacher"), "If-Match": "abc"})).status_code == 400
    r = await client.delete(url, headers={**auth("u-teacher"), "If-Match": "7"})
    assert (r.status_code, code(r)) == (409, "version_conflict")
    assert (await client.delete(url, headers={**auth("u-principal"), "If-Match": "1"})).status_code == 403
    r = await client.delete(url, headers={**auth("u-teacher"), "If-Match": '"1"'})
    assert (r.status_code, r.json()["state"], r.json()["version"]) == (200, "cancelled", 2)


# ---------- audit ----------


async def test_audit_endpoint_is_read_only_scoped_and_ordered(client, auth, new_case, flow):
    c = await flow.submit(await new_case())
    r = await client.get(f"{API}/{c['id']}/audit", headers=auth("u-principal"))
    assert r.status_code == 200
    rows = r.json()
    assert [a["action"] for a in rows] == ["case.create", "case.submit"]
    assert rows[1]["actor_id"] == "u-teacher" and rows[1]["tool_result"]["to"] == "awaiting_approval"
    assert (await client.get(f"{API}/{c['id']}/audit", headers=auth("u-principal-t2"))).status_code == 404
    assert (await client.get(f"{API}/{c['id']}/audit", headers=auth("u-teacher2"))).status_code == 404
    assert (await client.get(f"{API}/{c['id']}/audit")).status_code == 401
    for method in (client.post, client.put, client.delete):
        assert (await method(f"{API}/{c['id']}/audit", headers=auth("u-principal"))).status_code in (404, 405)


async def test_routes_in_openapi_v2_no_substitute_response(client):
    paths = (await client.get("/openapi.json")).json()["paths"]
    assert {
        "/api/v1/cases",
        "/api/v1/cases/{case_id}",
        "/api/v1/cases/{case_id}/submit",
        "/api/v1/cases/{case_id}/decision",
        "/api/v1/cases/{case_id}/assignment",
        "/api/v1/cases/{case_id}/report-done",
        "/api/v1/cases/{case_id}/exemption",
        "/api/v1/cases/{case_id}/exemption/resolve",
        "/api/v1/cases/{case_id}/makeup",
        "/api/v1/cases/{case_id}/substitutes",
        "/api/v1/cases/{case_id}/audit",
        "/api/v1/cases/{case_id}/resubmit",
        "/api/v1/cases/{case_id}/cancel-request",
        "/api/v1/cases/{case_id}/cancel-request/decision",
    } <= set(paths)
    assert not [p for p in paths if p.startswith("/api/v1/delegations")]  # đã bỏ ủy quyền duyệt
    assert "/api/v1/cases/{case_id}/substitute-response" not in paths  # người thay không từ chối tùy ý
