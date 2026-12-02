"""Đã xác nhận với trường 18/11: BGH duyệt đơn; tổ trưởng cùng tổ điều phối người dạy thay; hiệu trưởng/BGH chỉ điều phối
dự phòng (tổ không có tổ trưởng, hoặc tổ trưởng là người xin nghỉ). Tổ trưởng không duyệt."""

import pytest
from sqlalchemy.orm import Session

from src.core.approval_config import ApprovalConfig
from src.core.errors import Forbidden
from src.core.fsm import Actor, CaseFacts, apply_action
from src.db.models import User
from tests.test_cases.conftest import _HASH, USERS

CFG = ApprovalConfig()
PRINCIPAL = Actor("p", "principal")
HEAD = Actor("h", "dept_head", "Toán")


def facts(**kw):
    base = dict(state="awaiting_substitute", requester_id="t", requester_role="teacher", requester_department="Toán")
    return CaseFacts(**(base | kw))


def test_engine_blocks_leadership_only_while_the_department_has_its_own_head():
    with pytest.raises(Forbidden, match="Tổ trưởng cùng tổ điều phối"):
        apply_action(facts(department_head_available=True), "assign", PRINCIPAL, CFG)
    assert apply_action(facts(department_head_available=False), "assign", PRINCIPAL, CFG).to_state == "substitute_assigned"
    assert apply_action(facts(department_head_available=True), "assign", HEAD, CFG).to_state == "substitute_assigned"
    relaxed = ApprovalConfig(leadership_backup_only=False)
    assert apply_action(facts(department_head_available=True), "assign", PRINCIPAL, relaxed).to_state == "substitute_assigned"


def test_dept_head_still_cannot_approve():
    with pytest.raises(Forbidden):
        apply_action(facts(state="awaiting_approval"), "approve", HEAD, CFG)


@pytest.fixture
def no_head_department(engine, monkeypatch):
    monkeypatch.setitem(USERS, "u-teacher-su", ("t1", "teacher", "Sử", "campus-a"))
    with Session(engine) as s:
        s.add(
            User(
                id="u-teacher-su",
                tenant_id="t1",
                email="su@x.vn",
                name="u-teacher-su",
                role="teacher",
                department="Sử",
                campus_id="campus-a",
                password_hash=_HASH,
            )
        )
        s.commit()


async def test_principal_coordinates_a_department_without_a_head(flow, no_head_department):
    case = await flow.to_awaiting_substitute(owner="u-teacher-su")
    assert (await flow.assign(case, "u-teacher2", "u-principal"))["state"] == "substitute_assigned"


async def test_principal_coordinates_when_the_head_is_the_one_on_leave_and_is_blocked_otherwise(flow, client, auth):
    own = await flow.to_awaiting_substitute(owner="u-head")
    assert (await flow.makeup(own, "u-principal"))["state"] == "makeup_pending"
    teacher = await flow.to_awaiting_substitute()
    r = await client.post(
        f"/api/v1/cases/{teacher['id']}/assignment",
        json={"teacher_id": "u-teacher2", "version": teacher["version"]},
        headers=auth("u-principal"),
    )
    assert r.status_code == 403 and "Tổ trưởng cùng tổ" in r.json()["error"]["message"]
    cards = (await client.get(f"/api/v1/cases/{teacher['id']}/cards", headers=auth("u-principal"))).json()
    plan = next(c for c in cards if c["type"] == "period_plan")
    assert all(a["disabled_reason"] for a in plan["actions"])  # thấy ca nhưng nút khóa, có lý do
