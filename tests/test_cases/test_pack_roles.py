"""Vai trò của các route đọc từ pack (PACK_PATH): đổi tên vai trò chỉ cần sửa YAML; pack doanh nghiệp chạy được."""

from datetime import timedelta

import pytest
import yaml
from sqlalchemy.orm import Session

from src.config import get_settings
from src.core import clock
from src.core.security import create_access_token, hash_password
from src.db.models import User
from src.packs import reload_pack
from tests.pack_util import pack_dict

CASES = "/api/v1/cases"
DELEGATIONS = "/api/v1/delegations"
MON, TUE = "2026-11-23", "2026-11-24"

# Tên vai trò mới của pack thử: mọi tên cũ của pack Trường đều đổi
RENAMES = {
    "teacher": "giao_vien",
    "dept_head": "to_truong",
    "principal": "hieu_truong",
    "bgh": "pho_hieu_truong",
    "admin": "quan_tri",
}


@pytest.fixture(autouse=True)
def _fresh_pack_cache():
    get_settings.cache_clear()
    reload_pack()
    yield
    get_settings.cache_clear()
    reload_pack()


@pytest.fixture
def use_pack(monkeypatch):
    def _use(path):
        monkeypatch.setenv("PACK_PATH", str(path))
        get_settings.cache_clear()
        reload_pack()

    return _use


@pytest.fixture
def add_users(engine):
    """add_users({id: (role, department, campus_id)}) vào tenant t1; trả hàm tạo header đăng nhập."""

    def _add(users):
        with Session(engine) as s:
            s.add_all(
                User(
                    id=uid,
                    tenant_id="t1",
                    email=f"{uid}@x.vn",
                    name=uid,
                    role=role,
                    department=dept,
                    campus_id=campus,
                    password_hash=hash_password("mat-khau-test"),
                )
                for uid, (role, dept, campus) in users.items()
            )
            s.commit()

    return _add


def span():
    today = clock.today()
    return {"valid_from": str(today - timedelta(days=1)), "valid_to": str(today + timedelta(days=30))}


def login(uid, role):
    return {"Authorization": f"Bearer {create_access_token(user_id=uid, tenant_id='t1', role=role)}"}


def new_body():
    return {"leave_type": "annual", "date_from": MON, "date_to": TUE, "reason": "Việc gia đình", "urgent": False}


async def create(client, headers, expect=201):
    r = await client.post(CASES, json=new_body(), headers=headers)
    assert r.status_code == expect, r.text
    return r.json()


def message(r):
    return r.json()["error"]["message"]


# ---------- đổi tên vai trò trong pack thử ----------


@pytest.fixture
def renamed(tmp_path, use_pack, add_users):
    """Pack Trường với toàn bộ vai trò đổi tên + người dùng mang tên mới. Người dùng cũ của fixture (teacher...) còn nguyên."""
    text = yaml.safe_dump(pack_dict(), allow_unicode=True)
    data = yaml.safe_load(text)
    for old, new in RENAMES.items():
        data["roles"][new] = data["roles"].pop(old)
    a = data["approval"]
    a["approver_role"] = RENAMES["principal"]
    a["delegate_role"] = RENAMES["bgh"]
    a["requester_roles"] = [RENAMES[r] for r in ("teacher", "dept_head", "bgh")]
    a["coordinator_roles"] = [RENAMES[r] for r in ("dept_head", "principal", "bgh")]
    a["substitute_roles"] = [RENAMES[r] for r in ("teacher", "dept_head")]
    path = tmp_path / "doi-ten.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    use_pack(path)
    add_users(
        {
            "n-gv": (RENAMES["teacher"], "Toán", "campus-a"),
            "n-gv2": (RENAMES["teacher"], "Toán", "campus-a"),
            "n-tt": (RENAMES["dept_head"], "Toán", "campus-a"),
            "n-ht": (RENAMES["principal"], None, None),
            "n-pht": (RENAMES["bgh"], None, "campus-a"),
        }
    )
    return {uid: login(uid, role) for uid, role in {
        "n-gv": RENAMES["teacher"], "n-gv2": RENAMES["teacher"], "n-tt": RENAMES["dept_head"],
        "n-ht": RENAMES["principal"], "n-pht": RENAMES["bgh"],
    }.items()}  # fmt: skip


async def test_renamed_requester_role_creates_and_old_name_is_rejected(client, auth, renamed):
    await create(client, renamed["n-gv"])
    r = await client.post(CASES, json=new_body(), headers=auth("u-teacher"))  # vai trò cũ "teacher"
    assert (r.status_code, r.json()["error"]["code"]) == (403, "forbidden")


async def test_renamed_approver_is_denied_as_requester_with_its_display_name(client, renamed):
    r = await client.post(CASES, json=new_body(), headers=renamed["n-ht"])
    assert r.status_code == 403
    assert "Hiệu trưởng xin nghỉ ngoài hệ thống" in message(r)  # tên hiển thị lấy từ khối roles của pack


async def test_renamed_roles_flow_submit_decide_assign(client, auth, renamed):
    case = await create(client, renamed["n-gv"])
    r = await client.post(f"{CASES}/{case['id']}/submit", json={"version": case["version"]}, headers=renamed["n-gv"])
    assert r.status_code == 200, r.text
    case = r.json()
    decision = {"action": "approve", "version": case["version"]}
    url = f"{CASES}/{case['id']}/decision"

    assert (await client.post(url, json=decision, headers=auth("u-principal"))).status_code == 403  # tên cũ
    tt = await client.post(url, json=decision, headers=renamed["n-tt"])
    assert tt.status_code == 403
    assert "Tổ trưởng chuyên môn không duyệt" in message(tt)  # tên hiển thị của vai trò điều phối không duyệt
    ok = await client.post(url, json=decision, headers=renamed["n-ht"])
    assert ok.status_code == 200, ok.text
    case = ok.json()

    assign = {"teacher_id": "n-gv2", "version": case["version"]}
    url = f"{CASES}/{case['id']}/assignment"
    assert (await client.post(url, json=assign, headers=auth("u-head"))).status_code == 403  # "dept_head" cũ
    done = await client.post(url, json=assign, headers=renamed["n-tt"])
    assert done.status_code == 200, done.text


async def test_renamed_delegation_roles(client, auth, renamed):
    body = {"delegate_id": "n-pht", "campus_id": "campus-a", **span()}
    assert (await client.post(DELEGATIONS, json=body, headers=auth("u-principal"))).status_code == 403  # tên cũ
    created = await client.post(DELEGATIONS, json=body, headers=renamed["n-ht"])
    assert created.status_code == 201, created.text

    seen = await client.get(DELEGATIONS, headers=renamed["n-pht"])  # vai trò ủy quyền (tên mới) xem được
    assert seen.status_code == 200 and [d["id"] for d in seen.json()] == [created.json()["id"]]
    assert (await client.get(DELEGATIONS, headers=auth("u-bgh-a"))).status_code == 403  # tên cũ "bgh"
    assert (await client.delete(f"{DELEGATIONS}/{created.json()['id']}", headers=renamed["n-pht"])).status_code == 403
    assert (await client.delete(f"{DELEGATIONS}/{created.json()['id']}", headers=renamed["n-ht"])).status_code == 200


# ---------- pack doanh nghiệp (packs/bo07.yaml) ----------


@pytest.fixture
def bo07(use_pack, add_users):
    use_pack("packs/bo07.yaml")
    add_users(
        {
            "b-emp": ("employee", None, "campus-a"),
            "b-emp2": ("employee", None, "campus-a"),
            "b-mgr": ("manager", None, None),
            "b-dep": ("deputy", None, "campus-a"),
        }
    )
    return {uid: login(uid, role) for uid, role in
            {"b-emp": "employee", "b-emp2": "employee", "b-mgr": "manager", "b-dep": "deputy"}.items()}  # fmt: skip


async def test_bo07_employee_creates_and_manager_approves(client, auth, bo07):
    case = await create(client, bo07["b-emp"])  # không còn 403 do vai trò "teacher" viết cứng
    r = await client.post(f"{CASES}/{case['id']}/submit", json={"version": case["version"]}, headers=bo07["b-emp"])
    assert r.status_code == 200, r.text
    case = r.json()
    decision = {"action": "approve", "version": case["version"]}
    url = f"{CASES}/{case['id']}/decision"

    assert (await client.post(url, json=decision, headers=bo07["b-emp2"])).status_code == 403  # employee không duyệt
    assert (
        await client.post(url, json=decision, headers=auth("u-principal"))
    ).status_code == 403  # vai trò của pack Trường
    ok = await client.post(url, json=decision, headers=bo07["b-mgr"])
    assert ok.status_code == 200, ok.text


async def test_bo07_manager_delegates_and_deputy_decides(client, bo07):
    body = {"delegate_id": "b-dep", "campus_id": "campus-a", **span()}
    assert (await client.post(DELEGATIONS, json=body, headers=bo07["b-emp"])).status_code == 403
    assert (await client.post(DELEGATIONS, json=body, headers=bo07["b-mgr"])).status_code == 201

    case = await create(client, bo07["b-emp"])
    r = await client.post(f"{CASES}/{case['id']}/submit", json={"version": case["version"]}, headers=bo07["b-emp"])
    decision = {"action": "approve", "version": r.json()["version"]}
    ok = await client.post(f"{CASES}/{case['id']}/decision", json=decision, headers=bo07["b-dep"])
    assert ok.status_code == 200, ok.text
    assert (await client.get(DELEGATIONS, headers=bo07["b-dep"])).status_code == 200


async def test_bo07_manager_cannot_create_a_case_and_nobody_coordinates(client, bo07):
    r = await client.post(CASES, json=new_body(), headers=bo07["b-mgr"])
    assert r.status_code == 403 and "Quản lý xin nghỉ ngoài hệ thống" in message(r)

    case = await create(client, bo07["b-emp"])
    url = f"{CASES}/{case['id']}/assignment"
    for uid in ("b-mgr", "b-dep", "b-emp2"):  # pack không có khối substitute: coordinator_roles rỗng
        r = await client.post(url, json={"teacher_id": "b-emp2", "version": case["version"]}, headers=bo07[uid])
        assert r.status_code == 403, uid
