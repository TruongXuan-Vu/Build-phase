"""Engine chuyển trạng thái (Quy trình v2): mọi chuyển hợp lệ và không hợp lệ."""

import inspect
import itertools

import pytest

from src.core import fsm
from src.core.approval_config import ApprovalConfig, from_pack, get_approval_config
from src.core.errors import Forbidden, InvalidTransition
from src.core.fsm import ALL_STATES, Action, Actor, CaseFacts, Transition, apply_action
from tests.pack_util import pack_dict

CFG = get_approval_config()

REQUESTER = "u-req"
TEACHER = Actor(REQUESTER, "teacher", "Toán")
SUBSTITUTE = Actor("u-sub", "teacher", "Toán")
PRINCIPAL = Actor("u-principal", "principal")
HEAD_TOAN = Actor("u-head", "dept_head", "Toán")
HEAD_VAN = Actor("u-head-van", "dept_head", "Văn")
BGH_A = Actor("u-bgh-a", "bgh", None, {"campus-a": "u-principal"})  # có ủy quyền hiệu lực cho campus-a
BGH_NO_DELEGATION = Actor("u-bgh-b", "bgh", None, {})
BGH_OTHER_CAMPUS = Actor("u-bgh-c", "bgh", None, {"campus-b": "u-principal"})
ADMIN = Actor("u-admin", "admin")


def facts(state, *, requester_role="teacher", department="Toán", campus="campus-a", substitute=None):
    return CaseFacts(
        state=state,
        requester_id=REQUESTER,
        requester_role=requester_role,
        requester_department=department,
        campus_id=campus,
        substitute_id=substitute,
    )


def step(state, action, actor, *, option=None, cfg=CFG, **kw):
    return apply_action(facts(state, **kw), action, actor, cfg, option=option)


# ---------- cấu hình ----------


def test_default_config_is_one_step_by_campus():
    assert CFG.approver_role == "principal" and CFG.delegate_role == "bgh" and CFG.allow_delegation
    assert CFG.route_by == "campus"
    assert CFG.requester_roles == ("teacher", "dept_head", "bgh")
    assert CFG.coordinator_roles == ("dept_head", "principal", "bgh")
    pack = pack_dict()
    assert CFG.pack_version == pack["version"]
    assert "levels" not in pack["approval"]  # không còn ngưỡng số ngày, cấp 2, skip_levels
    assert "required_if_days_over" not in str(pack) and "skip_levels" not in str(pack)


def test_coordinator_scope_comes_from_roles_in_config():
    assert CFG.coordinator_scope("principal") == "tenant"
    assert CFG.coordinator_scope("bgh") == "delegation"
    assert CFG.coordinator_scope("dept_head") == "department"
    assert CFG.coordinator_scope("teacher") is None
    no_delegation = from_pack(pack_dict(allow_delegation=False))
    assert no_delegation.coordinator_scope("bgh") == "department"


@pytest.mark.parametrize(
    "approval, match",
    [
        ({}, "approver_role"),
        ({"approver_role": ""}, "approver_role"),
        ({"approver_role": "p", "allow_delegation": "yes"}, "allow_delegation"),
        ({"approver_role": "p", "delegate_role": ""}, "delegate_role"),
        ({"approver_role": "p", "requester_roles": None}, "requester_roles"),
        ({"approver_role": "p", "coordinator_roles": ["c"], "substitute_roles": []}, "substitute_roles"),
        ({"approver_role": "p", "delegate_role": "p"}, "khác approver_role"),
        ({"approver_role": "p", "route_by": "days"}, "route_by"),
        ({"approver_role": "p", "coordinator_roles": []}, "coordinator_roles"),
        ({"approver_role": "p", "requester_roles": [""]}, "requester_roles"),
        ({"approver_role": "p", "levels": [{"level": 1, "role": "x"}]}, "levels"),
        ({"approver_role": "p", "substitute_role": "teacher"}, "substitute_role"),
    ],
)
def test_invalid_or_legacy_config_is_rejected(approval, match):
    with pytest.raises(ValueError, match=match):
        # nền hợp lệ tối thiểu + khối substitute (rỗng) để kiểm tra từng khóa; mỗi mục ghi đè khóa cần thử
        from_pack({"approval": {"requester_roles": ["x"], "delegate_role": "d", **approval}, "substitute": {}})


def test_role_names_are_free_strings_from_config():
    cfg = from_pack(
        {
            "approval": {
                "approver_role": "hieu_truong",
                "delegate_role": "pho_hieu_truong",
                "requester_roles": ["giao_vien"],
                "coordinator_roles": ["to_truong", "hieu_truong"],
                "substitute_roles": ["giao_vien"],
            },
            "substitute": {},
        }
    )
    assert isinstance(cfg, ApprovalConfig) and cfg.approver_role == "hieu_truong"
    ok = apply_action(facts("awaiting_approval"), "approve", Actor("h", "hieu_truong"), cfg)
    assert ok.to_state == "awaiting_substitute"
    with pytest.raises(Forbidden):
        step("awaiting_approval", "approve", PRINCIPAL, cfg=cfg)  # tên vai trò mặc định không còn quyền


# ---------- gửi, sửa, hủy ----------


@pytest.mark.parametrize("role", ["teacher", "dept_head", "bgh"])
def test_teacher_dept_head_and_bgh_submit_the_same_way(role):
    t = step("draft", "submit", Actor(REQUESTER, role))
    assert (t.from_state, t.to_state, t.actor_id, t.via) == ("draft", "awaiting_approval", REQUESTER, ("submitted",))


def test_principal_cannot_submit_even_for_own_draft():
    with pytest.raises(Forbidden, match="không gửi đơn"):
        step("draft", "submit", Actor(REQUESTER, "principal"))


def test_only_requester_submits_and_cancels():
    other = Actor("someone", "teacher")
    for action in ("submit", "cancel"):
        with pytest.raises(Forbidden):
            step("draft", action, other)
    with pytest.raises(Forbidden):
        step("awaiting_approval", "cancel", PRINCIPAL)


def test_resubmit_after_changes_requested_goes_back_to_awaiting_approval():
    t = step("changes_requested", "submit", TEACHER)
    assert (t.from_state, t.to_state) == ("changes_requested", "awaiting_approval")


@pytest.mark.parametrize("state", ["draft", "submitted", "changes_requested", "awaiting_approval"])
def test_requester_can_cancel_until_approved(state):
    t = step(state, "cancel", TEACHER)
    assert (t.to_state, t.actor_id) == ("cancelled", REQUESTER)


@pytest.mark.parametrize(
    "state", ["awaiting_substitute", "substitute_assigned", "exemption_requested", "makeup_pending"]
)
def test_cancel_after_approval_is_unsupported(state):
    with pytest.raises(InvalidTransition, match="chưa hỗ trợ"):
        step(state, "cancel", TEACHER, substitute="u-sub")


# ---------- duyệt: một bước ----------


def test_principal_approves_any_campus_directly():
    for campus in ("campus-a", "campus-b", None):
        t = step("awaiting_approval", "approve", PRINCIPAL, campus=campus)
        assert (t.to_state, t.acting_for) == ("awaiting_substitute", None)


def test_one_approval_is_enough_no_second_level_and_no_day_threshold():
    t = step("awaiting_approval", "approve", PRINCIPAL)
    assert t.to_state == "awaiting_substitute"
    # không có L1/L2/urgent_review trong tập trạng thái
    assert not any(s.endswith("_review") for s in ALL_STATES)


def test_delegated_bgh_approves_for_the_campus_and_records_acting_for():
    t = step("awaiting_approval", "approve", BGH_A, campus="campus-a")
    assert (t.to_state, t.actor_id, t.acting_for) == ("awaiting_substitute", "u-bgh-a", "u-principal")


@pytest.mark.parametrize("action, to_state", [("reject", "rejected"), ("request_changes", "changes_requested")])
def test_reject_and_request_changes_by_principal_or_delegate(action, to_state):
    assert step("awaiting_approval", action, PRINCIPAL).to_state == to_state
    t = step("awaiting_approval", action, BGH_A)
    assert (t.to_state, t.acting_for) == (to_state, "u-principal")


@pytest.mark.parametrize("actor", [BGH_NO_DELEGATION, BGH_OTHER_CAMPUS])
def test_bgh_without_effective_delegation_for_the_campus_is_forbidden(actor):
    with pytest.raises(Forbidden, match="ủy quyền"):
        step("awaiting_approval", "approve", actor, campus="campus-a")


def test_case_without_campus_can_only_be_approved_by_principal():
    assert step("awaiting_approval", "approve", PRINCIPAL, campus=None).to_state == "awaiting_substitute"
    with pytest.raises(Forbidden):
        step("awaiting_approval", "approve", BGH_A, campus=None)


def test_bgh_requests_are_approved_by_principal_only_even_with_delegation():
    assert step("awaiting_approval", "approve", PRINCIPAL, requester_role="bgh").to_state == "awaiting_substitute"
    with pytest.raises(Forbidden, match="chỉ do 'principal' duyệt"):
        step("awaiting_approval", "approve", BGH_A, requester_role="bgh")  # không có duyệt chéo giữa các bgh


def test_secondary_bgh_role_of_the_requester_also_blocks_delegated_approval():
    base = facts("awaiting_approval")
    secondary = CaseFacts(**{**base.__dict__, "requester_roles": ("teacher", "bgh")})
    with pytest.raises(Forbidden, match="chỉ do 'principal' duyệt"):
        apply_action(secondary, "approve", BGH_A, CFG)
    assert apply_action(secondary, "approve", PRINCIPAL, CFG).to_state == "awaiting_substitute"


@pytest.mark.parametrize("actor", [HEAD_TOAN, HEAD_VAN, TEACHER, SUBSTITUTE, ADMIN])
def test_others_including_dept_head_cannot_approve(actor):
    with pytest.raises(Forbidden):
        step("awaiting_approval", "approve", actor)


def test_nobody_approves_their_own_case():
    me_principal = Actor(REQUESTER, "principal")
    me_bgh = Actor(REQUESTER, "bgh", None, {"campus-a": "u-principal"})
    for actor in (me_principal, me_bgh):
        with pytest.raises(Forbidden, match="tự duyệt"):
            step("awaiting_approval", "approve", actor, requester_role=actor.role)


def test_delegation_can_be_switched_off_by_config():
    cfg = from_pack(pack_dict(allow_delegation=False))
    with pytest.raises(Forbidden):
        step("awaiting_approval", "approve", BGH_A, cfg=cfg)
    assert step("awaiting_approval", "approve", PRINCIPAL, cfg=cfg).to_state == "awaiting_substitute"


def test_urgent_flag_does_not_exist_in_the_engine_and_changes_nothing():
    assert not hasattr(CaseFacts("x", "r", "teacher"), "urgent")
    assert [f for f in inspect.signature(apply_action).parameters] == ["facts", "action", "actor", "config", "option"]


def test_two_approvers_the_second_one_gets_invalid_transition():
    first = step("awaiting_approval", "approve", PRINCIPAL)
    with pytest.raises(InvalidTransition):  # người đến sau: ca đã sang awaiting_substitute
        step(first.to_state, "approve", BGH_A)


# ---------- bố trí người thay ----------


def test_principal_assigns_for_any_case():
    t = step("awaiting_substitute", "assign", PRINCIPAL, campus=None, department=None)
    assert (t.from_state, t.to_state, t.acting_for) == ("awaiting_substitute", "substitute_assigned", None)


def test_dept_head_assigns_only_for_own_department():
    assert step("awaiting_substitute", "assign", HEAD_TOAN).to_state == "substitute_assigned"
    for actor, dept in ((HEAD_VAN, "Toán"), (Actor("h", "dept_head", None), "Toán"), (HEAD_TOAN, None)):
        with pytest.raises(Forbidden, match="cùng tổ"):
            step("awaiting_substitute", "assign", actor, department=dept)


def test_delegated_bgh_assigns_for_own_campus_only():
    t = step("awaiting_substitute", "assign", BGH_A, campus="campus-a")
    assert t.acting_for == "u-principal"
    for actor in (BGH_NO_DELEGATION, BGH_OTHER_CAMPUS):
        with pytest.raises(Forbidden):
            step("awaiting_substitute", "assign", actor, campus="campus-a")


def test_requester_and_non_coordinators_cannot_assign():
    for actor in (TEACHER, SUBSTITUTE, ADMIN):
        with pytest.raises(Forbidden):
            step("awaiting_substitute", "assign", actor)
    me_head = Actor(REQUESTER, "dept_head", "Toán")  # tổ trưởng xin nghỉ không tự bố trí cho mình
    with pytest.raises(Forbidden, match="không tự"):
        step("awaiting_substitute", "assign", me_head, requester_role="dept_head")


def test_bgh_requests_can_still_be_assigned_by_delegate_or_principal():
    assert step("awaiting_substitute", "assign", BGH_A, requester_role="bgh").to_state == "substitute_assigned"


# ---------- người thay: hoàn thành hoặc xin miễn ----------


def test_substitute_reports_done():
    t = step("substitute_assigned", "report_done", SUBSTITUTE, substitute="u-sub")
    assert (t.to_state, t.actor_id) == ("completed", "u-sub")


def test_substitute_requests_exemption():
    t = step("substitute_assigned", "request_exemption", SUBSTITUTE, substitute="u-sub")
    assert t.to_state == "exemption_requested"


@pytest.mark.parametrize("action", ["report_done", "request_exemption"])
def test_only_the_assigned_substitute_acts(action):
    for who in (TEACHER, HEAD_TOAN, PRINCIPAL, Actor("u-other", "teacher", "Toán")):
        with pytest.raises(Forbidden, match="được bố trí"):
            step("substitute_assigned", action, who, substitute="u-sub")
    with pytest.raises(InvalidTransition, match="Chưa có người dạy thay"):
        step("substitute_assigned", action, SUBSTITUTE, substitute=None)


def test_substitute_has_no_decline_action_at_all():
    assert "decline" not in [a.value for a in Action] and "substitute_decline" not in [a.value for a in Action]
    with pytest.raises(InvalidTransition, match="không hợp lệ"):
        step("substitute_assigned", "substitute_decline", SUBSTITUTE, substitute="u-sub")


# ---------- xử lý xin miễn: giữ, đổi người, dạy bù ----------


@pytest.mark.parametrize(
    "option, to_state",
    [("keep", "substitute_assigned"), ("replace", "substitute_assigned"), ("makeup", "makeup_pending")],
)
def test_resolve_exemption_three_options(option, to_state):
    for actor in (PRINCIPAL, HEAD_TOAN, BGH_A):
        t = step("exemption_requested", "resolve_exemption", actor, option=option, substitute="u-sub")
        assert (t.to_state, t.option) == (to_state, option)


def test_resolve_exemption_needs_coordinator_of_the_case():
    for actor in (HEAD_VAN, BGH_NO_DELEGATION, BGH_OTHER_CAMPUS, SUBSTITUTE, TEACHER, ADMIN):
        with pytest.raises(Forbidden):
            step("exemption_requested", "resolve_exemption", actor, option="keep", substitute="u-sub")


@pytest.mark.parametrize("option", [None, "", "decline", "KEEP"])
def test_resolve_exemption_rejects_unknown_option(option):
    with pytest.raises(InvalidTransition, match="Cách xử lý"):
        step("exemption_requested", "resolve_exemption", PRINCIPAL, option=option, substitute="u-sub")


def test_requester_cannot_resolve_exemption_of_own_case():
    me = Actor(REQUESTER, "principal")  # kể cả vai trò điều phối cao nhất
    with pytest.raises(Forbidden, match="không tự"):
        step("exemption_requested", "resolve_exemption", me, option="keep", substitute="u-sub")


# ---------- không tìm được người thay: chờ dạy bù ----------


def test_coordinator_moves_case_to_makeup_pending_when_no_substitute_found():
    for actor in (PRINCIPAL, HEAD_TOAN, BGH_A):
        assert step("awaiting_substitute", "schedule_makeup", actor).to_state == "makeup_pending"
    with pytest.raises(Forbidden):
        step("awaiting_substitute", "schedule_makeup", HEAD_VAN)


def test_makeup_pending_is_completed_by_a_coordinator_not_the_substitute():
    for actor in (PRINCIPAL, HEAD_TOAN, BGH_A):
        t = step("makeup_pending", "report_done", actor)
        assert t.to_state == "completed"
    for actor in (HEAD_VAN, TEACHER, SUBSTITUTE, BGH_NO_DELEGATION):
        with pytest.raises(Forbidden):
            step("makeup_pending", "report_done", actor)


# ---------- chuyển trạng thái không hợp lệ ----------


@pytest.mark.parametrize(
    "state, action, actor",
    [
        ("draft", "approve", PRINCIPAL),
        ("draft", "assign", PRINCIPAL),
        ("changes_requested", "approve", PRINCIPAL),
        ("awaiting_approval", "submit", TEACHER),
        ("awaiting_approval", "assign", PRINCIPAL),
        ("awaiting_approval", "schedule_makeup", PRINCIPAL),
        ("awaiting_approval", "report_done", PRINCIPAL),
        ("awaiting_substitute", "approve", PRINCIPAL),
        ("awaiting_substitute", "submit", TEACHER),
        ("awaiting_substitute", "report_done", SUBSTITUTE),
        ("awaiting_substitute", "request_exemption", SUBSTITUTE),
        ("awaiting_substitute", "resolve_exemption", PRINCIPAL),
        ("substitute_assigned", "assign", PRINCIPAL),
        ("substitute_assigned", "schedule_makeup", PRINCIPAL),
        ("substitute_assigned", "approve", PRINCIPAL),
        ("substitute_assigned", "resolve_exemption", PRINCIPAL),
        ("exemption_requested", "report_done", SUBSTITUTE),
        ("exemption_requested", "request_exemption", SUBSTITUTE),
        ("exemption_requested", "assign", PRINCIPAL),
        ("makeup_pending", "assign", PRINCIPAL),
        ("makeup_pending", "schedule_makeup", PRINCIPAL),
        ("makeup_pending", "request_exemption", SUBSTITUTE),
    ],
)
def test_invalid_state_action_pairs(state, action, actor):
    with pytest.raises(InvalidTransition):
        step(state, action, actor, option="keep", substitute="u-sub")


@pytest.mark.parametrize("state", ["completed", "rejected", "cancelled"])
@pytest.mark.parametrize("action", [a.value for a in Action])
def test_terminal_states_accept_nothing(state, action):
    for actor in (TEACHER, PRINCIPAL, BGH_A, SUBSTITUTE):
        with pytest.raises(InvalidTransition, match="trạng thái cuối"):
            step(state, action, actor, option="keep", substitute="u-sub")


def test_unknown_action_is_invalid():
    with pytest.raises(InvalidTransition, match="không hợp lệ"):
        step("awaiting_approval", "force_approve", PRINCIPAL)


# ---------- bất biến HITL ----------


@pytest.mark.parametrize("actor", [None, Actor("", "principal"), Actor("x", "")])
@pytest.mark.parametrize("action", [a.value for a in Action])
def test_no_transition_without_a_person(actor, action):
    with pytest.raises(InvalidTransition, match="HITL"):
        apply_action(facts("awaiting_approval"), action, actor, CFG)


def test_exhaustive_matrix_every_result_carries_the_actor_and_valid_states():
    actors = [TEACHER, SUBSTITUTE, PRINCIPAL, HEAD_TOAN, HEAD_VAN, BGH_A, BGH_NO_DELEGATION, ADMIN]
    produced = 0
    for state, action, actor, role, sub, option in itertools.product(
        sorted(ALL_STATES),
        Action,
        actors,
        ("teacher", "bgh"),
        (None, "u-sub"),
        (None, "keep", "replace", "makeup"),
    ):
        try:
            t = apply_action(facts(state, requester_role=role, substitute=sub), action, actor, CFG, option=option)
        except (InvalidTransition, Forbidden):
            continue
        produced += 1
        assert isinstance(t, Transition) and t.action == action
        assert t.actor_id == actor.id  # luôn gắn với người thực hiện
        assert t.from_state == state and t.to_state in ALL_STATES
        if t.acting_for is not None:  # chỉ khi hành động theo ủy quyền, và đúng hiệu trưởng đã ủy quyền
            assert actor.role == "bgh" and t.acting_for == "u-principal"
        assert t.to_state != state or action in (Action.ASSIGN, Action.RESOLVE_EXEMPTION)
    assert produced > 0


def test_engine_is_pure_no_db_imports_and_inputs_are_immutable():
    src = inspect.getsource(fsm)
    assert "sqlalchemy" not in src and "Session" not in src
    f = facts("awaiting_approval")
    apply_action(f, "approve", PRINCIPAL, CFG)
    assert f == facts("awaiting_approval")
    with pytest.raises(AttributeError):
        f.state = "x"  # frozen
