"""Engine theo tiết (src/core/period_fsm.py): hàm thuần, kiểm bảng chuyển trạng thái, quyền và tổng hợp trạng thái ca."""

from datetime import date

import pytest

from src.core import period_fsm as pf
from src.core.approval_config import ApprovalConfig
from src.core.errors import Forbidden, InvalidTransition
from src.core.fsm import (
    AWAITING_APPROVAL,
    AWAITING_SUBSTITUTE,
    COMPLETED,
    DRAFT,
    EXEMPTION_REQUESTED,
    MAKEUP_PENDING,
    SUBSTITUTE_ASSIGNED,
    Action,
    Actor,
    CaseFacts,
)

CFG = ApprovalConfig()

HEAD = Actor("u-head", "dept_head", "Toán")
HEAD_VAN = Actor("u-head-van", "dept_head", "Văn")
PRINCIPAL = Actor("u-principal", "principal")
BGH_A = Actor("u-bgh-a", "bgh", delegated={"campus-a": "u-principal"})
BGH_NO_DELEGATION = Actor("u-bgh-b", "bgh")
SUB = Actor("u-sub", "teacher", "Toán")
OTHER = Actor("u-other", "teacher", "Toán")
REQUESTER = Actor("u-teacher", "teacher", "Toán")
ADMIN = Actor("u-admin", "admin")


def case(state=AWAITING_SUBSTITUTE):
    return CaseFacts(
        state=state,
        requester_id="u-teacher",
        requester_role="teacher",
        requester_department="Toán",
        campus_id="campus-a",
    )


def apply(status, action, actor, *, sub=None, state=AWAITING_SUBSTITUTE, option=None):
    return pf.apply_period_action(case(state), pf.PeriodFacts(status, sub), action, actor, CFG, option=option)


# ---------- bảng chuyển trạng thái ----------


@pytest.mark.parametrize(
    ("status", "action", "actor", "sub", "option", "expected"),
    [
        (pf.OPEN, Action.ASSIGN, HEAD, None, None, pf.ASSIGNED),
        (pf.OPEN, Action.SCHEDULE_MAKEUP, HEAD, None, None, pf.MAKEUP),
        (pf.ASSIGNED, Action.REPORT_DONE, SUB, "u-sub", None, pf.DONE),
        (pf.ASSIGNED, Action.REQUEST_EXEMPTION, SUB, "u-sub", None, pf.EXEMPTION_REQUESTED_PERIOD),
        (pf.EXEMPTION_REQUESTED_PERIOD, Action.RESOLVE_EXEMPTION, HEAD, "u-sub", "keep", pf.ASSIGNED),
        (pf.EXEMPTION_REQUESTED_PERIOD, Action.RESOLVE_EXEMPTION, HEAD, "u-sub", "replace", pf.ASSIGNED),
        (pf.EXEMPTION_REQUESTED_PERIOD, Action.RESOLVE_EXEMPTION, HEAD, "u-sub", "makeup", pf.MAKEUP),
        (pf.MAKEUP, Action.REPORT_DONE, HEAD, None, None, pf.DONE),
    ],
)
def test_every_allowed_transition(status, action, actor, sub, option, expected):
    t = apply(status, action, actor, sub=sub, option=option)
    assert (t.from_status, t.to_status, t.actor_id, t.action) == (status, expected, actor.id, action)


ALL_ACTIONS = [
    Action.ASSIGN,
    Action.SCHEDULE_MAKEUP,
    Action.REPORT_DONE,
    Action.REQUEST_EXEMPTION,
    Action.RESOLVE_EXEMPTION,
]
ALLOWED_FROM = {
    (pf.OPEN, Action.ASSIGN),
    (pf.OPEN, Action.SCHEDULE_MAKEUP),
    (pf.ASSIGNED, Action.REPORT_DONE),
    (pf.ASSIGNED, Action.REQUEST_EXEMPTION),
    (pf.EXEMPTION_REQUESTED_PERIOD, Action.RESOLVE_EXEMPTION),
    (pf.MAKEUP, Action.REPORT_DONE),
}


INVALID_PAIRS = [
    (status, action)
    for status in sorted(pf.ALL_PERIOD_STATUSES)
    for action in ALL_ACTIONS
    if (status, action) not in ALLOWED_FROM
]


@pytest.mark.parametrize(("status", "action"), INVALID_PAIRS)
def test_every_other_status_action_pair_is_invalid_transition(status, action):
    # dùng người có quyền ở mọi cặp (hiệu trưởng cho điều phối, người thay cho tiết đã bố trí) để chỉ còn lỗi trạng thái
    with pytest.raises(InvalidTransition):
        apply(status, action, PRINCIPAL, sub="u-sub", option="keep")
    with pytest.raises(InvalidTransition):
        apply(status, action, SUB, sub="u-sub", option="keep")


def test_the_table_has_exactly_six_valid_pairs_out_of_twenty_five():
    assert len(ALLOWED_FROM) == 6 and len(INVALID_PAIRS) == 5 * len(ALL_ACTIONS) - 6


def test_applicable_statuses_agree_with_the_transition_table():
    for action in ALL_ACTIONS:
        assert pf.APPLICABLE_STATUSES[action] == {s for s, a in ALLOWED_FROM if a is action}


# ---------- HITL, hành động không phải của tiết, trạng thái ca ----------


def test_a_person_is_always_required():
    for bad in (None, Actor("", "teacher"), Actor("u-x", "")):
        with pytest.raises(InvalidTransition, match="HITL"):
            apply(pf.OPEN, Action.ASSIGN, bad)


@pytest.mark.parametrize(
    "action", [Action.SUBMIT, Action.APPROVE, Action.REJECT, Action.REQUEST_CHANGES, Action.CANCEL, "bay"]
)
def test_approval_actions_and_unknown_actions_do_not_apply_to_periods(action):
    with pytest.raises(InvalidTransition):
        apply(pf.OPEN, action, PRINCIPAL)


@pytest.mark.parametrize("state", [DRAFT, AWAITING_APPROVAL, COMPLETED, "rejected", "cancelled"])
def test_periods_can_only_be_touched_after_approval_and_before_the_end(state):
    with pytest.raises(InvalidTransition):
        apply(pf.OPEN, Action.ASSIGN, PRINCIPAL, state=state)
    with pytest.raises(InvalidTransition):
        pf.check_case_state(case(state))


@pytest.mark.parametrize("state", sorted(pf.POST_APPROVAL_STATES))
def test_every_post_approval_case_state_is_accepted(state):
    pf.check_case_state(case(state))
    assert apply(pf.OPEN, Action.ASSIGN, PRINCIPAL, state=state).to_status == pf.ASSIGNED


# ---------- quyền điều phối (dùng lại của fsm) ----------


def test_coordinators_can_assign_and_delegated_bgh_acts_for_the_principal():
    assert apply(pf.OPEN, Action.ASSIGN, HEAD).acting_for is None
    assert apply(pf.OPEN, Action.ASSIGN, PRINCIPAL).acting_for is None
    assert apply(pf.OPEN, Action.ASSIGN, BGH_A).acting_for == "u-principal"


@pytest.mark.parametrize("actor", [HEAD_VAN, BGH_NO_DELEGATION, OTHER, SUB, ADMIN])
def test_non_coordinators_or_out_of_scope_coordinators_are_forbidden(actor):
    for action in (Action.ASSIGN, Action.SCHEDULE_MAKEUP):
        with pytest.raises(Forbidden):
            apply(pf.OPEN, action, actor)
    with pytest.raises(Forbidden):
        apply(pf.EXEMPTION_REQUESTED_PERIOD, Action.RESOLVE_EXEMPTION, actor, sub="u-sub", option="keep")
    with pytest.raises(Forbidden):
        apply(pf.MAKEUP, Action.REPORT_DONE, actor)


def test_the_requester_cannot_handle_their_own_leave():
    requester_head = Actor("u-teacher", "dept_head", "Toán")  # tổ trưởng xin nghỉ, cùng tổ với chính mình
    for status, action in (
        (pf.OPEN, Action.ASSIGN),
        (pf.OPEN, Action.SCHEDULE_MAKEUP),
        (pf.MAKEUP, Action.REPORT_DONE),
    ):
        with pytest.raises(Forbidden, match="không tự"):
            apply(status, action, requester_head)
    with pytest.raises(Forbidden):
        apply(pf.EXEMPTION_REQUESTED_PERIOD, Action.RESOLVE_EXEMPTION, requester_head, sub="u-sub", option="keep")


# ---------- người thay chỉ thao tác trên tiết của mình ----------


def test_only_the_assigned_substitute_reports_done_or_asks_for_exemption():
    for action in (Action.REPORT_DONE, Action.REQUEST_EXEMPTION):
        assert apply(pf.ASSIGNED, action, SUB, sub="u-sub").actor_id == "u-sub"
        for stranger in (OTHER, REQUESTER, HEAD, PRINCIPAL, ADMIN):  # kể cả người điều phối
            with pytest.raises(Forbidden):
                apply(pf.ASSIGNED, action, stranger, sub="u-sub")


def test_an_assigned_period_without_a_holder_is_inconsistent_data_not_a_permission_error():
    for action in (Action.REPORT_DONE, Action.REQUEST_EXEMPTION):
        with pytest.raises(InvalidTransition, match="Chưa có người dạy thay"):
            apply(pf.ASSIGNED, action, SUB, sub=None)


def test_resolve_needs_a_valid_option_and_the_substitute_cannot_resolve_it():
    for option in (None, "decline", ""):
        with pytest.raises(InvalidTransition, match="keep"):
            apply(pf.EXEMPTION_REQUESTED_PERIOD, Action.RESOLVE_EXEMPTION, HEAD, sub="u-sub", option=option)
    with pytest.raises(Forbidden):
        apply(pf.EXEMPTION_REQUESTED_PERIOD, Action.RESOLVE_EXEMPTION, SUB, sub="u-sub", option="keep")


def test_state_is_checked_before_who():
    # tiết đã done: người lạ nhận 409 (sai trạng thái), không lộ chuyện quyền
    with pytest.raises(InvalidTransition):
        apply(pf.DONE, Action.REPORT_DONE, OTHER, sub="u-sub")


# ---------- tổng hợp trạng thái ca ----------


@pytest.mark.parametrize(
    ("statuses", "expected"),
    [
        ([pf.OPEN], AWAITING_SUBSTITUTE),
        ([pf.OPEN, pf.ASSIGNED, pf.DONE], AWAITING_SUBSTITUTE),  # còn tiết open thì ưu tiên nhất
        ([pf.OPEN, pf.EXEMPTION_REQUESTED_PERIOD], AWAITING_SUBSTITUTE),
        ([pf.EXEMPTION_REQUESTED_PERIOD, pf.ASSIGNED, pf.MAKEUP, pf.DONE], EXEMPTION_REQUESTED),
        ([pf.ASSIGNED, pf.MAKEUP, pf.DONE], SUBSTITUTE_ASSIGNED),
        ([pf.ASSIGNED], SUBSTITUTE_ASSIGNED),
        ([pf.MAKEUP, pf.DONE], MAKEUP_PENDING),
        ([pf.MAKEUP], MAKEUP_PENDING),
        ([pf.DONE, pf.DONE], COMPLETED),
        ([pf.DONE], COMPLETED),
    ],
)
def test_case_state_is_derived_from_the_periods_in_priority_order(statuses, expected):
    assert pf.derive_case_state(statuses) == expected
    assert pf.derive_case_state(reversed(statuses)) == expected  # không phụ thuộc thứ tự tiết


def test_derive_rejects_an_empty_case_or_unknown_status():
    with pytest.raises(ValueError, match="ít nhất một tiết"):
        pf.derive_case_state([])
    with pytest.raises(ValueError, match="không hợp lệ"):
        pf.derive_case_state([pf.OPEN, "lung-tung"])


def test_engine_is_pure_no_io_imports():
    import inspect

    source = inspect.getsource(pf)
    for banned in ("sqlalchemy", "import session", "open(", "requests", "datetime.now", "time.time"):
        assert banned not in source


# ---------- báo hoàn thành theo ngày (service truyền `today`) ----------

DAY, BEFORE, AFTER = date(2026, 11, 23), date(2026, 11, 22), date(2026, 11, 24)


def facts_on(status=pf.ASSIGNED, label="tiết 1 ngày 2026-11-23"):
    return pf.PeriodFacts(status, "u-sub", DAY, label)


@pytest.mark.parametrize("today", [DAY, AFTER])
def test_substitute_may_report_on_or_after_the_day(today):
    t = pf.apply_period_action(case(), facts_on(), Action.REPORT_DONE, SUB, CFG, today=today)
    assert t.to_status == pf.DONE


def test_substitute_cannot_report_before_the_day_and_the_message_names_the_period():
    with pytest.raises(InvalidTransition, match=r"tiết 1 ngày 2026-11-23.*hôm nay mới là 2026-11-22"):
        pf.apply_period_action(case(), facts_on(), Action.REPORT_DONE, SUB, CFG, today=BEFORE)


def test_without_today_or_a_date_the_engine_does_not_check_the_clock():
    assert pf.apply_period_action(case(), facts_on(), Action.REPORT_DONE, SUB, CFG).to_status == pf.DONE
    assert apply(pf.ASSIGNED, Action.REPORT_DONE, SUB, sub="u-sub").to_status == pf.DONE  # PeriodFacts không có date


def test_who_is_checked_before_the_clock_and_makeup_confirmation_ignores_it():
    with pytest.raises(Forbidden):
        pf.apply_period_action(case(), facts_on(), Action.REPORT_DONE, OTHER, CFG, today=BEFORE)
    done = pf.apply_period_action(case(), facts_on(pf.MAKEUP), Action.REPORT_DONE, HEAD, CFG, today=BEFORE)
    assert done.to_status == pf.DONE  # người điều phối xác nhận dạy bù không bị chặn theo ngày
