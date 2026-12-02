"""Giải trình công bằng dạy thay (hướng A): chọn lệch gợi ý phải có lý do; tool `my_substitute_summary` và
`explain_assignment` chỉ đọc, đúng phạm vi người hỏi, số do code tính; luật offline trả lời "vì sao tôi bị phân công" và
"tôi đã dạy thay bao nhiêu tiết"."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.agents.guards import other_person
from src.agents.offline import decide
from src.agents.tools import TOOL_REGISTRY
from src.agents.tools.context import ToolContext
from src.core.approval_config import get_approval_config
from src.core.auth import CurrentUser
from src.db.models import AuditLog, SubstituteProposal, User
from src.packs.loader import get_pack
from tests.test_cards import scenarios as sc
from tests.test_cards.test_suggestions import EXTRA_SLOTS

C = "/api/v1/cases"


@pytest.fixture
def world(flow, timetable):
    timetable([*sc.SLOTS, *EXTRA_SLOTS])
    return flow


def ctx_for(engine, uid: str) -> ToolContext:
    with Session(engine) as s:
        u = s.get(User, uid)
        user = CurrentUser(
            id=u.id, tenant_id=u.tenant_id, email=u.email, name=u.name, role=u.role, teacher_id=u.teacher_id,
            department=u.department, campus_id=u.campus_id,
        )  # fmt: skip
    return ToolContext(user=user, cfg=get_approval_config(), pack=get_pack(), session_factory=lambda: Session(bind=engine))


def run(engine, uid, tool, **args):
    return TOOL_REGISTRY[tool].run(ctx_for(engine, uid), args)


async def top_of(client, auth, case, index=0):
    """Người đứng đầu gợi ý của tiết thứ `index` theo thẻ phương án (cùng engine với nút bố trí)."""
    r = await client.get(f"{C}/{case['id']}/cards", headers=auth("u-head"))
    plan = next(c for c in r.json() if c["type"] == "period_plan")
    rows = next(b for b in plan["blocks"] if b["type"] == "period_rows")["rows"]
    return rows[index]["period_id"], rows[index]["proposal"]["teacher"]["id"]


# ---------- chọn lệch gợi ý phải có lý do ----------


async def test_off_top_pick_without_a_reason_is_refused_in_vietnamese_and_writes_nothing(world, client, auth, engine):
    case = await sc.awaiting_substitute(world)
    period_id, top = await top_of(client, auth, case)
    other = next(u for u in ("u-teacher2", "u-teacher-van", "u-head-van") if u != top)
    r = await world.assign_periods(case, [{"period_id": period_id, "teacher_id": other, "note": None}], expect=400)
    assert r["error"]["code"] == "validation_failed" and r["error"]["fields"] == ["assignments"]
    assert "lý do" in r["error"]["message"] and "gợi ý đứng đầu" in r["error"]["message"]
    assert "2026-11-23" not in r["error"]["message"]  # ngày dd/mm/yyyy
    assert "23/11/2026" in r["error"]["message"]
    r = await world.assign(case, other, note="  ", expect=400)  # chỉ có khoảng trắng cũng là thiếu
    assert r["error"]["fields"] == ["note"]
    with Session(engine) as s:
        assert s.scalars(select(SubstituteProposal)).all() == []
    assert (await world.get(case))["version"] == case["version"]  # chưa ghi gì


async def test_off_top_pick_with_a_reason_is_saved_on_the_proposal_and_in_the_audit_log(world, client, auth, engine):
    case = await sc.awaiting_substitute(world)
    period_id, top = await top_of(client, auth, case)
    other = next(u for u in ("u-teacher2", "u-teacher-van", "u-head-van") if u != top)
    reason = "Thầy này xin dạy thêm để đủ định mức"
    await world.assign_periods(case, [{"period_id": period_id, "teacher_id": other, "note": reason}])
    with Session(engine) as s:
        [prop] = s.scalars(select(SubstituteProposal)).all()
        assert (prop.teacher_id, prop.reason) == (other, reason)
        entry = s.scalars(select(AuditLog).where(AuditLog.action == "case.assign")).one()
        [item] = entry.tool_result["periods"]
        assert (item["reason"], item["suggested_teacher_id"], item["teacher_id"]) == (reason, top, other)


async def test_picking_the_top_suggestion_needs_no_reason_and_assign_plan_still_works(world, client, auth, engine):
    case = await sc.awaiting_substitute(world)
    period_id, top = await top_of(client, auth, case)
    case = await world.assign_periods(case, [{"period_id": period_id, "teacher_id": top, "note": None}])
    with Session(engine) as s:
        assert s.scalars(select(SubstituteProposal)).one().reason is None
    cards = (await client.get(f"{C}/{case['id']}/cards", headers=auth("u-head"))).json()
    plan = next(c for c in cards if c["type"] == "period_plan")
    button = next(a for a in plan["actions"] if a["id"] == "assign_plan")
    r = await client.post(button["path"], json=button["body_template"], headers=auth("u-head"))
    assert r.status_code == 200, r.text  # phương án đề xuất của chính hệ thống không cần lý do


async def test_replace_after_exemption_needs_a_reason_when_not_the_top_suggestion(world, client, auth):
    case = await sc.exemption(world)
    r = await client.get(f"{C}/{case['id']}/cards", headers=auth("u-head"))
    replan = next(c for c in r.json() if c["type"] == "replan")
    row = next(b for b in replan["blocks"] if b["type"] == "period_rows")["rows"][0]
    top = row["proposal"]["teacher"]["id"]
    other = next(u for u in ("u-teacher-van", "u-head-van", "u-head") if u != top)
    bad = await world.resolve(case, "u-head", "replace", teacher=other, note=" ", period_ids=[row["period_id"]], expect=400)
    assert bad["error"]["fields"] == ["note"]
    await world.resolve(case, "u-head", "replace", teacher=top, note=None, period_ids=[row["period_id"]])  # đúng gợi ý


async def test_assign_one_button_asks_for_the_reason_with_a_clear_label(world, client, auth):
    case = await sc.awaiting_substitute(world)
    r = await client.get(f"{C}/{case['id']}/cards", headers=auth("u-head"))
    plan = next(c for c in r.json() if c["type"] == "period_plan")
    button = next(a for a in plan["actions"] if a["id"] == "assign_one")
    note = next(i for i in button["inputs"] if i["name"] == "note")
    assert note["kind"] == "note" and "bắt buộc nếu khác gợi ý" in note["label"]
    assert button["body_template"]["note"] == "{{note}}"


# ---------- my_substitute_summary ----------


async def test_summary_counts_come_from_the_database_and_compare_with_the_department(world, engine):
    case = await sc.awaiting_substitute(world)
    ids = [p["id"] for p in (await world.get(case))["periods"]]
    case = await world.assign_periods(
        case, [{"period_id": ids[0], "teacher_id": "u-teacher2"}, {"period_id": ids[1], "teacher_id": "u-teacher2"}]
    )
    case = await world.done(case, "u-teacher2", period_ids=[ids[0]])
    out = run(engine, "u-teacher2", "my_substitute_summary")
    assert out.ok
    assert "2 tiết dạy thay: 1 tiết đã báo xong, 1 tiết đang được bố trí" in out.text
    assert "tháng 11/2026 2 tiết" in out.text and "tổ Toán" in out.text
    assert "19 tiết mỗi tuần, 665 tiết mỗi năm học" in out.text and "0,3% định mức năm" in out.text
    assert "PACK-SUBSTITUTE-RANKING" in [c["id"] for c in out.citations]
    assert "trung bình" in out.text and "trung vị" in out.text  # tổ Toán có từ 3 người trở lên


async def test_summary_hides_group_numbers_when_the_group_is_too_small(world, engine):
    out = run(engine, "u-teacher-van", "my_substitute_summary")  # tổ Văn chỉ có hai người
    assert out.ok and "0 tiết dạy thay" in out.text
    assert "): trung bình" not in out.text and "ít hơn 3 người" in out.text


async def test_summary_refuses_numbers_of_colleagues_and_of_non_substitute_roles(world, engine):
    out = run(engine, "u-teacher", "my_substitute_summary", teacher_name="u-teacher2")
    assert not out.ok and "chính mình" in out.text and out.citations == []
    assert not run(engine, "u-head", "my_substitute_summary", teacher_name="đồng nghiệp").ok  # tổ trưởng cũng không
    assert run(engine, "u-teacher", "my_substitute_summary", teacher_name="u-teacher").ok  # tên của chính mình thì được
    out = run(engine, "u-principal", "my_substitute_summary")
    assert not out.ok and "không được bố trí dạy thay" in out.text


# ---------- explain_assignment ----------


async def assigned_off_top(world, client, auth):
    case = await sc.awaiting_substitute(world)
    period_id, top = await top_of(client, auth, case)
    other = next(u for u in ("u-teacher2", "u-teacher-van") if u != top)
    reason = "Giáo viên này vừa dạy lớp 7A tuần trước"
    await world.assign_periods(case, [{"period_id": period_id, "teacher_id": other, "note": reason}])
    return case, period_id, top, other, reason


async def test_assignee_gets_criteria_exclusions_reason_and_audit_evidence(world, client, auth, engine, timetable):
    timetable([("u-teacher3", "9B", "Toán", 1, 1)])  # bận T2 tiết 1: bị loại khỏi tiết đầu tiên
    _, _, top, other, reason = await assigned_off_top(world, client, auth)
    out = run(engine, other, "explain_assignment")
    assert out.ok, out.text
    assert "xoay vòng" in out.text and "Tiêu chí phù hợp với bạn" in out.text and "Tiết này đang trống" in out.text
    assert "đứng thứ" in out.text and "người đủ điều kiện" in out.text
    assert "gợi ý đứng đầu" in out.text and reason in out.text
    # ai bị loại và vì sao (chỉ số đếm, ẩn danh); một cơ sở: u-teacher-b cũng trong nhóm xét và bận tiết 1
    assert "2 người đã có tiết khác cùng lúc" in out.text
    assert "u-teacher3" not in out.text
    assert "gợi ý đứng đầu của hệ thống là một người khác trong tổ" in out.text  # giáo viên không thấy tên người đứng đầu
    assert f"là {top}" not in out.text
    assert "2026-11-23" not in out.text and "23/11/2026" in out.text
    ids = [c["id"] for c in out.citations]
    assert "PACK-SUBSTITUTE-RANKING" in ids and any(i.startswith("NHATKY-") for i in ids)
    audit = next(c for c in out.citations if c["id"].startswith("NHATKY-"))
    assert reason in audit["text"]


async def test_coordinator_sees_who_was_top_and_can_explain_a_named_substitute(world, client, auth, engine):
    _, _, top, other, reason = await assigned_off_top(world, client, auth)
    out = run(engine, "u-head", "explain_assignment", teacher_name=other)
    assert out.ok, out.text
    assert f"Tiêu chí phù hợp với {other}" in out.text
    assert f"gợi ý đứng đầu của hệ thống là {top}" in out.text and reason in out.text


async def test_explain_scope_teacher_cannot_explain_others_and_outsiders_see_nothing(world, client, auth, engine):
    _, _, top, other, _ = await assigned_off_top(world, client, auth)
    out = run(engine, "u-teacher3", "explain_assignment", teacher_name=other)  # đồng nghiệp hỏi phân công của người khác
    assert not out.ok and "chính mình" in out.text and other not in out.text
    out = run(engine, "u-teacher3", "explain_assignment")  # không có phân công nào của chính mình
    assert not out.ok and "Không tìm thấy" in out.text
    out = run(engine, "u-head-van", "explain_assignment", teacher_name=other)  # tổ trưởng tổ khác: không thấy ca này
    assert not out.ok


async def test_explain_without_an_audit_row_says_so_and_the_tools_never_write(world, client, auth, engine):
    case = await sc.awaiting_substitute(world)
    period_id, top = await top_of(client, auth, case)
    await world.assign_periods(case, [{"period_id": period_id, "teacher_id": top, "note": None}])
    before = len(await world.audit(case))
    out = run(engine, top, "explain_assignment")
    assert out.ok and "đứng đầu gợi ý nên không cần lý do riêng" in out.text
    assert len(await world.audit(case)) == before


# ---------- luật offline ----------


@pytest.mark.parametrize(
    ("query", "tool", "args"),
    [
        ("Tôi đã dạy thay bao nhiêu tiết rồi?", "my_substitute_summary", {}),
        ("So với tổ thì tôi dạy thay nhiều hơn không?", "my_substitute_summary", {}),
        ("Cô Văn đã dạy thay bao nhiêu tiết?", "my_substitute_summary", {"teacher_name": "van"}),
        ("Đồng nghiệp trong tổ dạy thay bao nhiêu tiết?", "my_substitute_summary", {"teacher_name": "đồng nghiệp"}),
        ("Vì sao tôi bị phân công dạy thay?", "explain_assignment", {}),
        ("Sao tôi bị phân công nhiều thế?", "explain_assignment", {}),
        ("Vì sao tôi bị phân công tiết 3 ngày 23/11/2026?", "explain_assignment", {"day": "2026-11-23", "period": 3}),
        ("Tại sao thầy Hùng được bố trí tiết 2?", "explain_assignment", {"teacher_name": "hung", "period": 2}),
    ],
)
def test_offline_rules_route_fairness_questions(query, tool, args):
    d = decide(query)
    assert (d.tool_name, d.tool_args) == (tool, args)


@pytest.mark.parametrize(
    "query",
    [
        "Xem lịch dạy thay của tôi",
        "Tôi có được từ chối tiết dạy thay không?",
        "Tại sao người dạy thay không được từ chối tùy ý?",
        "Ai bố trí dạy thay?",
    ],
)
def test_offline_rules_keep_the_old_routes(query):
    assert decide(query).tool_name in {"list_my_substitute_periods", "lookup_policy"}


def test_other_person_ignores_the_verb_day_thay_and_first_person():
    assert other_person("Tôi dạy thay bao nhiêu tiết") is None
    assert other_person("Dạy thay bao nhiêu tiết") is None
    assert other_person("thầy Hùng dạy thay mấy tiết") == "hung"
