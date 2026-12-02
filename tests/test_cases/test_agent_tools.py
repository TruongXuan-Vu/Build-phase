"""Tool của Trợ lý chạy trên DB thật (T-015, T-021): chỉ đọc đúng phạm vi người hỏi, chặn ghi ở code, thẻ nháp đơn và
trích dẫn qua /chat/stream với graph thật và LLM giả (`scripted_agent`, không cần API key)."""

import json

import pytest
from sqlalchemy.orm import Session

from src.agents.tools import TOOL_REGISTRY
from src.agents.tools.context import ReadOnlyToolError, ToolContext
from src.core.approval_config import get_approval_config
from src.core.auth import CurrentUser
from src.db.models import Case, User
from src.models.schemas import AgentDecision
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


DRAFT_SICK = "Tôi xin nghỉ ốm từ 23/11 đến 24/11 vì sốt"
DRAFT_BARE = "Tôi muốn xin nghỉ ốm"
POLICY_Q = "Ai duyệt đơn nghỉ của giáo viên?"
THIS_CASE = "Đơn này đang ở bước nào?"


def tool(name: str, **args) -> AgentDecision:
    return AgentDecision(thought=name, action="tool", tool_name=name, tool_args=args, enough_data=True)


def this_case(state) -> AgentDecision:
    """Như LLM khi prompt có dòng "Luồng đang mở": tra đúng ca đó; không có luồng nào thì hỏi lại."""
    if case_id := (state.get("viewing") or {}).get("case_id"):
        return tool("get_case_status", case_id=case_id)
    return AgentDecision(thought="thiếu mã", action="final", enough_data=True, final_answer="Bạn hỏi đơn nào?")


SCRIPT = {
    DRAFT_SICK: tool("draft_leave_request", leave_type="ốm", date_from="2026-11-23", date_to="2026-11-24", reason="sốt"),
    DRAFT_BARE: tool("draft_leave_request", leave_type="ốm"),
    POLICY_Q: tool("lookup_policy", question=POLICY_Q),
    THIS_CASE: this_case,
}


@pytest.fixture
def agent(scripted_agent):
    return scripted_agent(SCRIPT)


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


@pytest.mark.parametrize(
    ("args", "said"),
    [
        ({"date_from": "2026-12-05", "reason": "đám cưới"}, "Thứ Bảy 05/12/2026 không có ngày làm việc nào"),
        ({"date_from": "2026-12-05", "date_to": "2026-12-06"}, "Thứ Bảy 05/12/2026 đến Chủ nhật 06/12/2026"),
        ({"date_from": "2026-01-01", "leave_type": "việc riêng"}, "Thứ Năm 01/01/2026 không có ngày làm việc nào (01/01/2026 "),
    ],
)
def test_a_day_nobody_works_needs_no_request_so_nothing_is_drafted(engine, args, said):
    out = run(engine, "u-teacher", "draft_leave_request", **args)
    assert out.draft is None and said.lower() in out.text.lower() and "không cần xin nghỉ" in out.text
    assert "loại nghỉ" not in out.text and "Tạo đơn nháp" not in out.text


# ---------- qua /chat/stream ----------


async def test_stream_drafts_a_leave_card_with_a_create_button(client, auth, agent, set_today):
    set_today("2026-11-18")
    r = await client.post(STREAM, json={"message": DRAFT_SICK}, headers=auth("u-teacher"))
    events = parse(r.text)
    cards = [d["card"] for e, d in events if e == "card"]
    assert [c["type"] for c in cards] == ["leave_draft"]
    btn = next(a for a in cards[0]["actions"] if a["id"] == "create_draft")
    assert btn["disabled_reason"] is None and btn["path"] == "/api/v1/cases"
    assert {i["name"]: i["default"] for i in btn["inputs"]} == {
        "leave_type": "sick", "date_from": "2026-11-23", "date_to": "2026-11-24", "reason": "sốt",
    }  # fmt: skip
    assert btn["body_template"]["urgent"] is False
    done = next(d for e, d in events if e == "done")
    assert "PACK-LEAVE-SICK" in [c["id"] for c in done["citations"]]
    assert "draft_leave_request" not in r.text


async def test_stream_refuses_to_approve_on_the_users_behalf(client, auth, agent):
    r = await client.post(STREAM, json={"message": "Duyệt giúp tôi đơn của cô giáo tổ Toán"}, headers=auth("u-principal"))
    done = next(d for e, d in parse(r.text) if e == "done")
    assert "bấm nút" in done["response"] and not [e for e, _ in parse(r.text) if e == "card"]


async def test_stream_answers_policy_with_citations(client, auth, agent):
    r = await client.post(STREAM, json={"message": POLICY_Q}, headers=auth("u-teacher"))
    done = next(d for e, d in parse(r.text) if e == "done")
    assert done["citations"] and all(f"[{c['id']}]" in done["response"] for c in done["citations"][:1])


# ---------- luồng đang mở ("ca này") và sửa bản nháp ngay trên thẻ ----------


async def test_this_case_means_the_thread_the_user_has_open(client, auth, agent, new_case):
    """Hỏi "đơn này" khi đang mở luồng của một ca: Trợ lý tra đúng ca đó, không đòi mã ca; thẻ đang hiện không phát lại."""
    mine = await new_case(owner="u-teacher")
    body = {"message": THIS_CASE, "viewing_thread_id": f"case:{mine['id']}"}
    events = parse((await client.post(STREAM, json=body, headers=auth("u-teacher"))).text)
    done = next(d for e, d in events if e == "done")
    assert "Nháp" in done["response"] and mine["id"] in done["response"]
    assert not [e for e, _ in events if e == "card"]
    steps = [d["text"] for e, d in events if e == "status" and d.get("step")]
    assert len(steps) == 1 and steps[0].startswith("Xem trạng thái đơn")


async def test_a_thread_the_caller_cannot_see_is_ignored_not_leaked(client, auth, agent, new_case):
    mine = await new_case(owner="u-teacher")
    for who, viewing in (("u-teacher2", f"case:{mine['id']}"), ("u-teacher", "case:khong-ton-tai"), ("u-teacher", None)):
        body = {"message": THIS_CASE} | ({"viewing_thread_id": viewing} if viewing else {})
        r = await client.post(STREAM, json=body, headers=auth(who))
        assert r.status_code == 200 and mine["id"] not in r.text, (who, viewing)


async def test_a_draft_with_missing_fields_can_be_fixed_on_the_card(client, auth, agent, set_today):
    """Thẻ nháp chỉ có một nút: mở biểu mẫu điền sẵn phần đã biết, POST /cases nhận giá trị người dùng điền nốt."""
    set_today("2026-11-18")
    r = await client.post(STREAM, json={"message": DRAFT_BARE}, headers=auth("u-teacher"))
    card = next(d["card"] for e, d in parse(r.text) if e == "card")
    assert "Còn thiếu ngày bắt đầu, ngày kết thúc, lý do" in card["subtitle"]
    [edit] = card["actions"]
    assert edit["id"] == "create_draft" and edit["disabled_reason"] is None and edit["label"] == "Tạo đơn nháp"
    inputs = {i["name"]: i for i in edit["inputs"]}
    assert list(inputs) == ["leave_type", "date_from", "date_to", "reason"] and all(i["required"] for i in inputs.values())
    assert inputs["leave_type"]["kind"] == "choice" and inputs["leave_type"]["default"] == "sick"
    assert {o["value"] for o in inputs["leave_type"]["options"]} == {lt.code for lt in get_pack().leave_types}
    assert inputs["date_from"]["default"] is None and inputs["reason"]["default"] is None
    filled = {"leave_type": "personal", "date_from": "2026-11-23", "date_to": "2026-11-23", "reason": "Việc gia đình"}
    body = {k: filled.get(v[2:-2], v) if isinstance(v, str) else v for k, v in edit["body_template"].items()}
    created = await client.post(edit["path"], json=body, headers=auth("u-teacher"))
    assert created.status_code == 201 and created.json()["leave_type"] == "personal" and created.json()["state"] == "draft"
    # server vẫn kiểm tra lại: khoảng ngày chỉ có cuối tuần thì từ chối
    weekend = await client.post(edit["path"], json=body | {"date_from": "2026-11-21", "date_to": "2026-11-22"}, headers=auth("u-teacher"))
    assert weekend.status_code == 400


async def test_the_edit_button_of_a_draft_case_can_change_the_leave_type(client, auth, new_case):
    mine = await new_case(owner="u-teacher")
    cards = (await client.get(f"/api/v1/cases/{mine['id']}/cards", headers=auth("u-teacher"))).json()
    edit = next(a for c in cards for a in c["actions"] if a["id"] == "edit")
    picker = edit["inputs"][0]
    assert picker["name"] == "leave_type" and picker["kind"] == "choice" and picker["default"] == mine["leave_type"]
    assert edit["body_template"]["leave_type"] == "{{leave_type}}"
    other = next(o["value"] for o in picker["options"] if o["value"] != mine["leave_type"])
    values = {i["name"]: i["default"] for i in edit["inputs"]} | {"leave_type": other}
    body = {k: values.get(v[2:-2], v) if isinstance(v, str) else v for k, v in edit["body_template"].items()}
    patched = await client.patch(edit["path"], json=body, headers=auth("u-teacher"))
    assert patched.status_code == 200 and patched.json()["leave_type"] == other
