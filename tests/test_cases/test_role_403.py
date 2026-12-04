"""Trang "không có quyền": mỗi endpoint trả 403 đúng theo vai trò (src/core/role_rules.py), vai trò được phép thì đi qua
cổng quyền (nhận 2xx hoặc 404 vì ca không tồn tại, không phải 403). Bảng dưới là đặc tả; test cũng đối chiếu với role_rules
để route và luật không lệch nhau."""

import pytest

from src.core import role_rules as rules
from src.core.approval_config import get_approval_config

WHO = {"teacher": "u-teacher", "dept_head": "u-head", "principal": "u-principal", "bgh": "u-bgh-a", "admin": "u-admin"}
ROLES = tuple(WHO)
LEAVE = {"leave_type": "annual", "date_from": "2026-11-23", "date_to": "2026-11-23", "reason": "x"}

# (method, path, body, vai trò được phép, hàm role_rules tương ứng hoặc None)
MATRIX = [
    ("post", "/cases", LEAVE, {"teacher", "dept_head", "bgh"}, rules.requester_roles),
    ("post", "/cases/nope/decision", {"action": "approve", "version": 1}, {"principal", "bgh"}, rules.deciding_roles),
    ("post", "/cases/nope/assignment", {"version": 1, "teacher_id": "u-teacher2"}, {"dept_head", "principal", "bgh"},
     rules.coordinator_roles),
    ("post", "/cases/nope/makeup", {"version": 1}, {"dept_head", "principal", "bgh"}, rules.coordinator_roles),
    ("post", "/cases/nope/exemption/resolve", {"version": 1, "option": "keep"}, {"dept_head", "principal", "bgh"},
     rules.coordinator_roles),
    ("get", "/audit", None, {"principal", "bgh", "admin"}, rules.audit_roles),
    ("get", "/audit/export", None, {"principal", "bgh", "admin"}, rules.audit_roles),
    ("get", "/users", None, {"dept_head", "principal", "bgh", "admin"}, None),
    ("get", "/stats/substitutes", None, {"dept_head", "principal", "bgh", "admin"}, None),
    ("get", "/data-changes", None, {"principal", "bgh", "admin"}, rules.data_viewer_roles),
    ("post", "/data-changes/nope/apply", None, {"admin"}, rules.data_admin_roles),
    ("post", "/data-changes/nope/revert", None, {"admin"}, rules.data_admin_roles),
    ("get", "/accounts", None, {"admin"}, rules.data_admin_roles),
    ("post", "/users/nope/reset-password", None, {"admin"}, rules.data_admin_roles),
]  # fmt: skip


@pytest.mark.parametrize("method,path,body,allowed,rule", MATRIX, ids=[f"{m} {p}" for m, p, *_ in MATRIX])
@pytest.mark.parametrize("role", ROLES)
async def test_endpoint_answers_403_exactly_for_roles_outside_the_rule(client, auth, method, path, body, allowed, rule, role):
    kwargs = {"headers": auth(WHO[role])}
    if body is not None:
        kwargs["json"] = body
    r = await getattr(client, method)(f"/api/v1{path}", **kwargs)
    if role in allowed:
        assert r.status_code != 403, f"{role} bị chặn ở {path}: {r.text}"
        assert r.status_code < 500
    else:
        assert r.status_code == 403, f"{role} không bị chặn ở {path}: {r.status_code}"
        assert r.json()["error"]["code"] == "forbidden" and r.json()["error"]["message"]


@pytest.mark.parametrize("method,path,body,allowed,rule", [m for m in MATRIX if m[4] is not None])
def test_matrix_matches_role_rules(method, path, body, allowed, rule):
    cfg = get_approval_config()
    assert {r for r in ROLES if rules.role_denial(r, rule(cfg)) is None} == allowed


async def test_unauthenticated_requests_get_401_not_403(client):
    assert (await client.get("/api/v1/audit")).status_code == 401
    assert (await client.get("/api/v1/data-changes")).status_code == 401
