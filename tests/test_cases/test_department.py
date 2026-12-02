"""Phạm vi xem ca (Quy trình v2): ai thấy đơn nào, qua HTTP."""

API = "/api/v1/cases"


def ids(r):
    return {c["id"] for c in r.json()}


async def test_teacher_sees_only_own_cases(client, auth, new_case):
    mine = await new_case()
    await new_case(owner="u-teacher2")
    assert ids(await client.get(API, headers=auth("u-teacher"))) == {mine["id"]}


async def test_dept_head_sees_own_and_same_department_cases_not_other_departments(client, auth, new_case):
    toan = await new_case(owner="u-teacher")
    toan_b = await new_case(owner="u-teacher-b")  # cùng tổ Toán dù khác cơ sở
    own = await new_case(owner="u-head")
    van = await new_case(owner="u-teacher-van")
    assert ids(await client.get(API, headers=auth("u-head"))) == {toan["id"], toan_b["id"], own["id"]}
    assert ids(await client.get(API, headers=auth("u-head-van"))) == {van["id"]}
    assert (await client.get(f"{API}/{van['id']}", headers=auth("u-head"))).status_code == 404
    assert (await client.get(f"{API}/{van['id']}/audit", headers=auth("u-head"))).status_code == 404


async def test_dept_head_without_a_department_sees_only_own_cases(client, auth, new_case):
    await new_case(owner="u-teacher")
    own = await new_case(owner="u-head-nodept")
    assert ids(await client.get(API, headers=auth("u-head-nodept"))) == {own["id"]}


async def test_principal_and_admin_see_the_whole_tenant_but_not_other_tenants(client, auth, new_case):
    a = await new_case(owner="u-teacher")
    b = await new_case(owner="u-teacher-b")
    van = await new_case(owner="u-teacher-van")
    t2 = await new_case(owner="u-teacher-t2")
    for viewer in ("u-principal", "u-admin"):
        assert ids(await client.get(API, headers=auth(viewer))) == {a["id"], b["id"], van["id"]}
    assert ids(await client.get(API, headers=auth("u-principal-t2"))) == {t2["id"]}


async def test_every_vice_principal_sees_all_cases_of_the_school_single_campus(client, auth, new_case):
    a = await new_case(owner="u-teacher")
    b = await new_case(owner="u-teacher-b")  # người ở cơ sở khác trong dữ liệu cũ: vẫn một trường, không lọc
    own = await new_case(owner="u-bgh-a")
    for viewer in ("u-bgh-a", "u-bgh-a2", "u-bgh-b"):
        assert ids(await client.get(API, headers=auth(viewer))) == {a["id"], b["id"], own["id"]}, viewer


async def test_assigned_substitute_sees_the_case_others_do_not(client, auth, flow):
    case = await flow.to_awaiting_substitute()
    assert (await client.get(API, headers=auth("u-teacher2"))).json() == []
    await flow.assign(case, "u-teacher2", "u-head")
    assert ids(await client.get(API, headers=auth("u-teacher2"))) == {case["id"]}
    assert (await client.get(f"{API}/{case['id']}", headers=auth("u-teacher2"))).status_code == 200
    assert (await client.get(API, headers=auth("u-teacher-van"))).json() == []


async def test_me_returns_department_and_campus(client, auth):
    r = await client.get("/api/v1/me", headers=auth("u-head"))
    assert (r.json()["role"], r.json()["department"], r.json()["campus_id"]) == ("dept_head", "Toán", "campus-a")
    r = await client.get("/api/v1/me", headers=auth("u-principal"))
    assert (r.json()["department"], r.json()["campus_id"]) == (None, None)
