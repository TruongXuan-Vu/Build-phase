"""Vai trò phụ (User.extra_roles) và cơ sở dự phòng khi đơn không có cơ sở: quyền duyệt, chọn người dạy thay."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.approval_config import get_approval_config
from src.db.models import Case, CasePeriod, User
from src.services import suggestions


def _set(engine, user_id, **values):
    with Session(engine) as s:
        u = s.get(User, user_id)
        for k, v in values.items():
            setattr(u, k, v)
        s.commit()


def _clear_case_campus(engine, case_id):
    with Session(engine) as s:
        s.get(Case, case_id).campus_id = None
        s.commit()


async def test_delegated_bgh_cannot_approve_a_request_whose_secondary_role_is_bgh(flow, grant, engine):
    # Người xin nghỉ có vai trò chính giáo viên, vai trò phụ BGH: đơn của BGH chỉ hiệu trưởng duyệt
    _set(engine, "u-teacher", extra_roles=["bgh"])
    grant("u-bgh-a", "campus-a")
    case = await flow.submit(await flow._create("u-teacher"), "u-teacher")
    r = await flow.decide(case, "u-bgh-a", expect=403)
    assert "chỉ do" in r["error"]["message"]
    assert (await flow.decide(case, "u-principal"))["state"] == "awaiting_substitute"


async def test_secondary_teacher_role_can_be_assigned_as_substitute(flow, engine):
    # BGH có vai trò phụ giáo viên vẫn dạy thay được (server xét mọi vai trò, như ô chọn người trên thẻ)
    _set(engine, "u-bgh-a2", extra_roles=["teacher"], department="Toán")
    case = await flow.to_awaiting_substitute()
    assert (await flow.assign(case, "u-bgh-a2"))["state"] == "substitute_assigned"


async def test_primary_bgh_without_teacher_role_is_still_refused(flow):
    case = await flow.to_awaiting_substitute()
    await flow.assign(case, "u-bgh-a2", expect=400)


async def test_suggestion_pool_counts_secondary_roles(flow, engine):
    _set(engine, "u-bgh-a2", extra_roles=["teacher"])
    case = await flow.to_awaiting_substitute()
    with Session(engine) as s:
        row = s.get(Case, case["id"])
        needs = list(s.scalars(select(CasePeriod).where(CasePeriod.case_id == row.id)))
        world = suggestions.build_world(s, row, needs, get_approval_config(), exclude={})
    ids = {t.id for t in world.teachers}
    assert "u-bgh-a2" in ids and "u-bgh-a" not in ids and "u-teacher-b" not in ids


async def test_case_without_campus_falls_back_to_the_requester_campus(flow, engine):
    case = await flow.to_awaiting_substitute()  # đơn của u-teacher (cơ sở A)
    _clear_case_campus(engine, case["id"])
    r = await flow.assign(case, "u-teacher-b", expect=400)  # cơ sở B
    assert "cùng cơ sở" in r["error"]["message"]
    assert (await flow.assign(case, "u-teacher3"))["state"] == "substitute_assigned"


async def test_no_campus_anywhere_is_not_filtered_but_warned(flow, engine):
    case = await flow.to_awaiting_substitute()
    _clear_case_campus(engine, case["id"])
    _set(engine, "u-teacher", campus_id=None)
    with Session(engine) as s:
        row = s.get(Case, case["id"])
        needs = list(s.scalars(select(CasePeriod).where(CasePeriod.case_id == row.id)))
        cfg = get_approval_config()
        world = suggestions.build_world(s, row, needs, cfg, exclude={})
        from src.packs import get_pack

        plan = suggestions.suggest_for_periods(s, row, needs, cfg, get_pack())
    assert "u-teacher-b" in {t.id for t in world.teachers}
    assert plan.impact and plan.impact[0].text == suggestions.CAMPUS_UNKNOWN
    assert (await flow.assign(case, "u-teacher-b"))["state"] == "substitute_assigned"
