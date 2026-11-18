"""Ủy quyền duyệt đơn: POST/GET/DELETE /api/v1/delegations và quy tắc hiệu lực."""

from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core import clock
from src.db.models import AuditLog, Delegation
from src.services import delegations as svc

API = "/api/v1/delegations"


def span(start=-1, end=30):
    today = clock.today()
    return {"valid_from": str(today + timedelta(days=start)), "valid_to": str(today + timedelta(days=end))}


def body(delegate="u-bgh-a", campus="campus-a", **kw):
    return {"delegate_id": delegate, "campus_id": campus, **span(), **kw}


def code(r):
    return r.json()["error"]["code"]


def audit_rows(engine, action):
    with Session(engine) as s:
        return list(s.scalars(select(AuditLog).where(AuditLog.action == action).order_by(AuditLog.id)))


async def test_principal_creates_delegation_and_it_is_audited(client, auth, engine):
    r = await client.post(API, json=body(), headers=auth("u-principal"))
    assert r.status_code == 201
    d = r.json()
    assert (d["principal_id"], d["delegate_id"], d["campus_id"], d["tenant_id"]) == (
        "u-principal",
        "u-bgh-a",
        "campus-a",
        "t1",
    )
    assert d["active"] is True and d["revoked_at"] is None
    [a] = audit_rows(engine, "delegation.create")
    assert (a.actor_id, a.tenant_id, a.case_id) == ("u-principal", "t1", None)
    assert a.tool_result["delegation_id"] == d["id"] and a.tool_result["campus_id"] == "campus-a"


@pytest.mark.parametrize("who", ["u-teacher", "u-head", "u-bgh-a", "u-admin"])
async def test_only_principal_can_create_or_revoke(client, auth, who):
    assert (await client.post(API, json=body(), headers=auth(who))).status_code == 403
    assert (await client.delete(f"{API}/x", headers=auth(who))).status_code == 403
    assert (await client.post(API, json=body())).status_code == 401


@pytest.mark.parametrize(
    "change, field",
    [
        ({"delegate_id": "u-teacher"}, "delegate_id"),  # không phải bgh
        ({"delegate_id": "u-principal"}, "delegate_id"),
        ({"delegate_id": "u-bgh-t2"}, "delegate_id"),  # khác tenant
        ({"delegate_id": "u-nobody"}, "delegate_id"),
        ({"campus_id": "campus-t2"}, "campus_id"),  # cơ sở của tenant khác
        ({"campus_id": "campus-zzz"}, "campus_id"),
    ],
)
async def test_create_validates_delegate_and_campus(client, auth, change, field):
    r = await client.post(API, json=body(**change), headers=auth("u-principal"))
    assert (r.status_code, code(r), r.json()["error"]["fields"]) == (400, "validation_failed", [field])


async def test_create_validates_dates_and_required_fields(client, auth):
    r = await client.post(API, json={**body(), **span(5, 1)}, headers=auth("u-principal"))
    assert (r.status_code, r.json()["error"]["fields"]) == (400, ["valid_to"])
    r = await client.post(API, json={"delegate_id": "u-bgh-a"}, headers=auth("u-principal"))
    assert (r.status_code, code(r)) == (400, "validation_failed")
    assert set(r.json()["error"]["fields"]) == {"campus_id", "valid_from", "valid_to"}


async def test_principal_lists_all_of_tenant_bgh_lists_only_own(client, auth):
    mine = (await client.post(API, json=body("u-bgh-a", "campus-a"), headers=auth("u-principal"))).json()
    other = (await client.post(API, json=body("u-bgh-b", "campus-b"), headers=auth("u-principal"))).json()
    foreign = (await client.post(API, json=body("u-bgh-t2", "campus-t2"), headers=auth("u-principal-t2"))).json()

    def ids(r):
        return {d["id"] for d in r.json()}

    assert ids(await client.get(API, headers=auth("u-principal"))) == {mine["id"], other["id"]}
    assert ids(await client.get(API, headers=auth("u-bgh-a"))) == {mine["id"]}
    assert ids(await client.get(API, headers=auth("u-bgh-b"))) == {other["id"]}
    assert ids(await client.get(API, headers=auth("u-principal-t2"))) == {foreign["id"]}
    for who in ("u-teacher", "u-head", "u-admin"):
        assert (await client.get(API, headers=auth(who))).status_code == 403
    assert (await client.get(API)).status_code == 401


async def test_revoke_sets_revoked_at_keeps_row_and_is_audited(client, auth, engine):
    d = (await client.post(API, json=body(), headers=auth("u-principal"))).json()
    r = await client.delete(f"{API}/{d['id']}", headers=auth("u-principal"))
    assert r.status_code == 200
    assert r.json()["revoked_at"] is not None and r.json()["active"] is False
    with Session(engine) as s:
        assert s.get(Delegation, d["id"]).revoked_at is not None  # không xóa dòng
    [a] = audit_rows(engine, "delegation.revoke")
    assert (a.actor_id, a.tool_result["delegation_id"]) == ("u-principal", d["id"])
    again = await client.delete(f"{API}/{d['id']}", headers=auth("u-principal"))
    assert (again.status_code, code(again)) == (409, "invalid_transition")
    assert len(audit_rows(engine, "delegation.revoke")) == 1


async def test_revoke_unknown_or_other_tenant_is_404(client, auth):
    d = (await client.post(API, json=body(), headers=auth("u-principal"))).json()
    assert (await client.delete(f"{API}/{d['id']}", headers=auth("u-principal-t2"))).status_code == 404
    assert (await client.delete(f"{API}/khong-co", headers=auth("u-principal"))).status_code == 404


async def test_active_filter_and_active_flag_follow_dates_and_revocation(client, auth):
    expired = (await client.post(API, json={**body(), **span(-30, -2)}, headers=auth("u-principal"))).json()
    future = (await client.post(API, json={**body(), **span(3, 9)}, headers=auth("u-principal"))).json()
    live = (await client.post(API, json=body(), headers=auth("u-principal"))).json()
    revoked = (await client.post(API, json=body(), headers=auth("u-principal"))).json()
    await client.delete(f"{API}/{revoked['id']}", headers=auth("u-principal"))

    def ids(r):
        return {d["id"] for d in r.json()}

    assert ids(await client.get(API, params={"active": "true"}, headers=auth("u-principal"))) == {live["id"]}
    assert ids(await client.get(API, params={"active": "false"}, headers=auth("u-principal"))) == {
        expired["id"],
        future["id"],
        revoked["id"],
    }
    assert (expired["active"], future["active"], live["active"]) == (False, False, True)


# ---------- quy tắc hiệu lực ở tầng service ----------


def test_effective_window_is_inclusive_and_revoked_never(engine):
    today = clock.today()
    with Session(engine) as s:
        base = {"tenant_id": "t1", "principal_id": "u-principal", "delegate_id": "u-bgh-a", "campus_id": "campus-a"}
        s.add_all(
            [
                Delegation(id="starts-today", valid_from=today, valid_to=today + timedelta(days=5), **base),
                Delegation(id="ended-yesterday", valid_from=today - timedelta(days=9), valid_to=today - timedelta(days=1), **base),
                Delegation(id="starts-tomorrow", valid_from=today + timedelta(days=1), valid_to=today + timedelta(days=9), **base),
            ]
        )  # fmt: skip
        s.commit()

        def at(offset):
            return svc.delegated_campuses(s, "u-bgh-a", "t1", today=today + timedelta(days=offset))

        assert set(svc.delegated_campuses(s, "u-bgh-a", "t1")) == {"campus-a"}  # hôm nay: ủy quyền bắt đầu hôm nay
        assert at(-1) == {"campus-a": "u-principal"}  # ngày cuối của ủy quyền cũ vẫn còn hiệu lực (tính cả hai đầu)
        assert at(-10) == {}  # trước mọi ủy quyền
        assert at(5) == {"campus-a": "u-principal"}  # ngày cuối của ủy quyền đầu
        assert at(6) == {"campus-a": "u-principal"}  # ủy quyền bắt đầu ngày mai
        assert at(10) == {}  # sau mọi ủy quyền
        assert svc.delegated_campuses(s, "u-bgh-b", "t1") == {}  # người khác
        assert svc.delegated_campuses(s, "u-bgh-a", "t2") == {}  # tenant khác
        assert svc.has_any_delegation(s, "u-bgh-a", "t1", "campus-a") is True  # từng có, kể cả hết hạn
        assert svc.has_any_delegation(s, "u-bgh-a", "t1", "campus-b") is False
