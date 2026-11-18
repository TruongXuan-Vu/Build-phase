"""T-044 nhật ký toàn trường, T-045 danh bạ người dùng/cơ sở, T-046 nhiều vai trò (đăng nhập, đổi vai trò, /me)."""

import pytest
from sqlalchemy.orm import Session

from src.db.models import User

API = "/api/v1"


@pytest.fixture
def two_roles(engine):
    """u-bgh-a có thêm vai trò giáo viên (BGH vẫn đứng lớp)."""
    with Session(engine) as s:
        s.get(User, "u-bgh-a").extra_roles = ["teacher"]
        s.commit()


async def login(client, uid, role=None):
    body = {"email": f"{uid}@x.vn", "password": "mat-khau-test", **({"role": role} if role else {})}
    return await client.post(f"{API}/auth/login", json=body)


# ---------- T-046: nhiều vai trò ----------


async def test_login_lists_every_role_and_uses_the_primary_one_by_default(client, two_roles):
    r = await login(client, "u-bgh-a")
    assert r.status_code == 200, r.text
    user = r.json()["user"]
    assert user["role"] == "bgh"
    assert [x["role"] for x in user["roles"]] == ["bgh", "teacher"]
    assert all(x["label"] for x in user["roles"])


async def test_login_with_a_chosen_role_gives_a_token_for_that_role(client, two_roles):
    r = await login(client, "u-bgh-a", role="teacher")
    token = r.json()["access_token"]
    me = await client.get(f"{API}/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["role"] == "teacher"
    # với vai trò giáo viên thì tạo được đơn (BGH cũng được), nhưng không duyệt được
    created = await client.post(
        f"{API}/cases",
        json={"leave_type": "annual", "date_from": "2026-11-23", "date_to": "2026-11-23", "reason": "x"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert created.status_code == 201
    assert (await client.get(f"{API}/audit", headers={"Authorization": f"Bearer {token}"})).status_code == 403


async def test_a_role_the_user_does_not_have_is_refused(client, two_roles):
    r = await login(client, "u-bgh-a", role="principal")
    assert r.status_code == 403
    r = await login(client, "u-teacher", role="bgh")
    assert r.status_code == 403


async def test_switch_role_issues_a_new_token_without_a_password(client, two_roles):
    token = (await login(client, "u-bgh-a")).json()["access_token"]
    r = await client.post(f"{API}/auth/switch-role", json={"role": "teacher"}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    assert r.json()["user"]["role"] == "teacher"
    bad = await client.post(f"{API}/auth/switch-role", json={"role": "principal"}, headers={"Authorization": f"Bearer {token}"})
    assert bad.status_code == 403


async def test_token_for_a_role_removed_later_stops_working(client, engine, two_roles):
    token = (await login(client, "u-bgh-a", role="teacher")).json()["access_token"]
    with Session(engine) as s:
        s.get(User, "u-bgh-a").extra_roles = None
        s.commit()
    assert (await client.get(f"{API}/me", headers={"Authorization": f"Bearer {token}"})).status_code == 401


# ---------- T-045: danh bạ ----------


async def test_campuses_are_listed_by_name_for_the_own_tenant_only(client, auth):
    r = await client.get(f"{API}/campuses", headers=auth("u-teacher"))
    assert r.status_code == 200
    assert [c["name"] for c in r.json()] == ["Cơ sở A", "Cơ sở B"]


async def test_users_can_be_searched_by_name_and_filtered_by_role(client, auth, engine):
    with Session(engine) as s:
        s.get(User, "u-teacher2").name = "Nguyễn Thị Đào"
        s.commit()
    r = await client.get(f"{API}/users", params={"q": "nguyen thi dao"}, headers=auth("u-principal"))
    assert [u["id"] for u in r.json()] == ["u-teacher2"]
    r = await client.get(f"{API}/users", params={"role": "bgh"}, headers=auth("u-principal"))
    assert {u["id"] for u in r.json()} == {"u-bgh-a", "u-bgh-a2", "u-bgh-b"}  # không lẫn tenant t2
    first = r.json()[0]
    assert set(first) == {"id", "name", "role", "roles", "role_labels", "department", "campus_id", "campus_name"}  # không có email
    r = await client.get(f"{API}/users", params={"campus_id": "campus-b"}, headers=auth("u-head"))
    assert {u["id"] for u in r.json()} == {"u-teacher-b", "u-bgh-b"}


async def test_extra_roles_count_when_filtering_users(client, auth, two_roles):
    r = await client.get(f"{API}/users", params={"role": "teacher", "campus_id": "campus-a"}, headers=auth("u-principal"))
    assert "u-bgh-a" in {u["id"] for u in r.json()}


async def test_teachers_cannot_browse_the_directory(client, auth):
    r = await client.get(f"{API}/users", headers=auth("u-teacher"))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "forbidden"


# ---------- T-044: nhật ký toàn trường ----------


async def test_principal_sees_the_whole_school_newest_first_with_names_and_labels(flow, client, auth):
    case = await flow.to_awaiting_substitute()
    r = await client.get(f"{API}/audit", headers=auth("u-principal"))
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert [i["action"] for i in items] == ["case.approve", "case.submit", "case.create"]
    assert [i["action_label"] for i in items] == ["Duyệt đơn", "Gửi duyệt", "Tạo đơn"]
    assert items[0]["actor_name"] == "u-principal" and items[0]["requester_name"] == "u-teacher"
    assert all(i["case_id"] == case["id"] for i in items)


async def test_filters_search_and_cursor_pagination(flow, client, auth, engine):
    with Session(engine) as s:
        s.get(User, "u-teacher-van").name = "Lê Văn Bình"
        s.commit()
    a = await flow.to_awaiting_substitute()
    b = await flow.to_awaiting_substitute(owner="u-teacher-van")
    h = auth("u-principal")
    assert {i["case_id"] for i in (await client.get(f"{API}/audit", params={"case_id": a["id"]}, headers=h)).json()["items"]} == {a["id"]}
    only = (await client.get(f"{API}/audit", params={"action": "case.submit"}, headers=h)).json()["items"]
    assert [i["action"] for i in only] == ["case.submit", "case.submit"]
    assert len((await client.get(f"{API}/audit", params={"action": "case"}, headers=h)).json()["items"]) == 6
    found = (await client.get(f"{API}/audit", params={"q": "le van binh"}, headers=h)).json()["items"]
    assert {i["case_id"] for i in found} == {b["id"]}  # tìm theo tên người xin nghỉ, không phân biệt dấu
    assert (await client.get(f"{API}/audit", params={"q": "duyet don"}, headers=h)).json()["items"][0]["action"] == "case.approve"
    assert len((await client.get(f"{API}/audit", params={"actor_id": "u-principal"}, headers=h)).json()["items"]) == 2

    page1 = (await client.get(f"{API}/audit", params={"limit": 4}, headers=h)).json()
    assert len(page1["items"]) == 4 and page1["next_before_id"]
    page2 = (await client.get(f"{API}/audit", params={"limit": 4, "before_id": page1["next_before_id"]}, headers=h)).json()
    assert len(page2["items"]) == 2 and page2["next_before_id"] is None
    ids = [i["id"] for i in page1["items"] + page2["items"]]
    assert ids == sorted(ids, reverse=True) and len(set(ids)) == 6


async def test_date_filter_uses_vietnam_days(flow, client, auth):
    await flow.to_awaiting_substitute()
    h = auth("u-principal")
    assert (await client.get(f"{API}/audit", params={"from": "2000-01-01", "to": "2000-01-02"}, headers=h)).json()["items"] == []


async def test_delegated_bgh_sees_only_their_campus_and_their_own_actions(flow, client, auth, grant):
    grant("u-bgh-a", "campus-a")
    a = await flow.to_awaiting_substitute()  # u-teacher ở cơ sở A
    b = await flow.to_awaiting_substitute(owner="u-teacher-b")  # cơ sở B
    seen = {i["case_id"] for i in (await client.get(f"{API}/audit", headers=auth("u-bgh-a"))).json()["items"]}
    assert seen == {a["id"]}
    assert b["id"] not in seen
    # BGH cơ sở B chưa được ủy quyền: không thấy gì của ai (chỉ dòng do chính mình làm, ở đây không có)
    assert (await client.get(f"{API}/audit", headers=auth("u-bgh-b"))).json()["items"] == []


async def test_delegation_events_without_a_case_are_visible_to_the_principal(client, auth):
    r = await client.post(
        f"{API}/delegations",
        json={"delegate_id": "u-bgh-a", "campus_id": "campus-a", "valid_from": "2026-12-01", "valid_to": "2026-12-31"},
        headers=auth("u-principal"),
    )
    assert r.status_code in (200, 201), r.text
    items = (await client.get(f"{API}/audit", headers=auth("u-principal"))).json()["items"]
    assert items[0]["action"] == "delegation.create" and items[0]["case_id"] is None and items[0]["action_label"] == "Ủy quyền duyệt"


@pytest.mark.parametrize("who", ["u-teacher", "u-head"])
async def test_teachers_and_department_heads_cannot_read_the_school_log(client, auth, who):
    r = await client.get(f"{API}/audit", headers=auth(who))
    assert r.status_code == 403


async def test_other_tenant_rows_never_show(flow, client, auth):
    await flow.to_awaiting_substitute()
    assert (await client.get(f"{API}/audit", headers=auth("u-principal-t2"))).json()["items"] == []
