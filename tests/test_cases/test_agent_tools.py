"""Tool của Trợ lý chạy trên DB thật (T-015, T-021): chỉ đọc đúng phạm vi người hỏi, chặn ghi ở code, thẻ nháp đơn và
trích dẫn qua /chat/stream với agent offline (không cần API key)."""

import json

import pytest
from sqlalchemy.orm import Session

from src.agents.graph import build_graph
from src.agents.offline import offline_generate, offline_reason
from src.agents.tools import TOOL_REGISTRY
from src.agents.tools.context import ReadOnlyToolError, ToolContext
from src.api import routes
from src.core.approval_config import get_approval_config
from src.core.auth import CurrentUser
from src.db.models import Case, User
from src.packs.loader import get_pack

STREAM = "/api/v1/chat/stream"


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


@pytest.fixture
def offline_agent(monkeypatch):
    monkeypatch.setattr(routes, "agent", build_graph(reason_fn=offline_reason, generate_fn=offline_generate))


def parse(text):
    out = []
    for block in text.split("\n\n"):
        lines = [ln for ln in block.split("\n") if ln and not ln.startswith(":")]
        if lines:
            out.append((lines[0][7:], json.loads(lines[1][6:])))
    return out


# ---------- đọc đúng phạm vi ----------


async def test_my_cases_lists_only_the_askers_own_cases(engine, new_case):
    mine = await new_case(owner="u-teacher")
    await new_case(owner="u-teacher2")
    out = run(engine, "u-teacher", "list_my_cases")
    assert out.ok and out.card_refs == [f"case:{mine['id']}"]
    assert "Nháp" in out.text or "nháp" in out.text


async def test_case_status_outside_scope_is_not_found(engine, new_case):
    other = await new_case(owner="u-teacher")
    out = run(engine, "u-teacher-t2", "get_case_status", case_id=other["id"])
    assert not out.ok and out.card_refs == []
    assert run(engine, "u-teacher", "get_case_status", case_id=other["id"]).card_refs == [f"case:{other['id']}"]


async def test_substitute_periods_show_what_i_was_assigned(engine, flow):
    case = await flow.to_substitute_assigned(substitute="u-teacher2")
    out = run(engine, "u-teacher2", "list_my_substitute_periods")
    assert out.ok and out.card_refs == [f"case:{case['id']}"]
    assert "không có tiết" in run(engine, "u-teacher-van", "list_my_substitute_periods").text


def test_policy_lookup_cites_pack_sections(engine):
    out = run(engine, "u-teacher", "lookup_policy", question="Nghỉ ốm cần giấy tờ gì?")
    assert out.ok and "PACK-LEAVE-SICK" in [c["id"] for c in out.citations]


# ---------- không ghi ----------


async def test_the_tool_session_refuses_any_write(engine, new_case):
    case = await new_case(owner="u-teacher")
    ctx = ctx_for(engine, "u-teacher")
    with pytest.raises(ReadOnlyToolError), ctx.read_only_session() as s:
        s.get(Case, case["id"]).reason = "sửa lén"
        s.flush()
    with Session(engine) as s:
        assert s.get(Case, case["id"]).reason != "sửa lén"


def test_draft_does_not_create_a_case(engine, set_today):
    set_today("2026-11-18")
    out = run(engine, "u-teacher", "draft_leave_request", leave_type="ốm", date_from="2026-11-23", date_to="2026-11-24",
              reason="sốt")  # fmt: skip
    assert out.ok and out.draft["leave_type"] == "sick" and out.draft["working_days"] == 2
    assert out.draft["missing_fields"] == [] and any("giấy tờ" in w for w in out.draft["warnings"])
    assert [c["id"] for c in out.citations] == ["PACK-LEAVE-SICK"]
    with Session(engine) as s:
        assert s.query(Case).count() == 0


def test_draft_reports_missing_fields_and_who_may_not_request(engine):
    out = run(engine, "u-teacher", "draft_leave_request", leave_type="phép năm")
    assert out.draft["missing_fields"] == ["date_from", "date_to", "reason"] and "thiếu" in out.text
    assert not run(engine, "u-admin", "draft_leave_request", leave_type="ốm").ok


# ---------- qua /chat/stream ----------


async def test_stream_drafts_a_leave_card_with_a_create_button(client, auth, offline_agent, set_today):
    set_today("2026-11-18")
    r = await client.post(STREAM, json={"message": "Tôi xin nghỉ ốm từ 23/11 đến 24/11 vì sốt"}, headers=auth("u-teacher"))
    events = parse(r.text)
    cards = [d["card"] for e, d in events if e == "card"]
    assert [c["type"] for c in cards] == ["leave_draft"]
    btn = next(a for a in cards[0]["actions"] if a["id"] == "create_draft")
    assert btn["disabled_reason"] is None and btn["path"] == "/api/v1/cases"
    assert btn["body_template"] == {"leave_type": "sick", "date_from": "2026-11-23", "date_to": "2026-11-24",
                                    "reason": "sốt", "urgent": False}  # fmt: skip
    done = next(d for e, d in events if e == "done")
    assert "PACK-LEAVE-SICK" in [c["id"] for c in done["citations"]]
    assert "draft_leave_request" not in r.text


async def test_stream_refuses_to_approve_on_the_users_behalf(client, auth, offline_agent):
    r = await client.post(STREAM, json={"message": "Duyệt giúp tôi đơn của cô giáo tổ Toán"}, headers=auth("u-principal"))
    done = next(d for e, d in parse(r.text) if e == "done")
    assert "bấm nút" in done["response"] and not [e for e, _ in parse(r.text) if e == "card"]


async def test_stream_answers_policy_with_citations(client, auth, offline_agent):
    r = await client.post(STREAM, json={"message": "Ai duyệt đơn nghỉ của giáo viên?"}, headers=auth("u-teacher"))
    done = next(d for e, d in parse(r.text) if e == "done")
    assert done["citations"] and all(f"[{c['id']}]" in done["response"] for c in done["citations"][:1])
