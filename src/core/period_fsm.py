from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from src.core.approval_config import ApprovalConfig
from src.core.errors import Forbidden, InvalidTransition
from src.core.fsm import (
    AWAITING_SUBSTITUTE,
    COMPLETED,
    EXEMPTION_OPTIONS,
    EXEMPTION_REQUESTED,
    MAKEUP_PENDING,
    SUBSTITUTE_ASSIGNED,
    TERMINAL_STATES,
    Action,
    Actor,
    CaseFacts,
    coordinator_authority,
)

OPEN = "open"
ASSIGNED = "assigned"
EXEMPTION_REQUESTED_PERIOD = "exemption_requested"
MAKEUP = "makeup"
DONE = "done"

ALL_PERIOD_STATUSES = frozenset({OPEN, ASSIGNED, EXEMPTION_REQUESTED_PERIOD, MAKEUP, DONE})

POST_APPROVAL_STATES = frozenset({AWAITING_SUBSTITUTE, SUBSTITUTE_ASSIGNED, EXEMPTION_REQUESTED, MAKEUP_PENDING})

PERIOD_ACTIONS = frozenset(
    {Action.ASSIGN, Action.SCHEDULE_MAKEUP, Action.REPORT_DONE, Action.REQUEST_EXEMPTION, Action.RESOLVE_EXEMPTION}
)

APPLICABLE_STATUSES: dict[Action, frozenset[str]] = {
    Action.ASSIGN: frozenset({OPEN}),
    Action.SCHEDULE_MAKEUP: frozenset({OPEN}),
    Action.REPORT_DONE: frozenset({ASSIGNED, MAKEUP}),
    Action.REQUEST_EXEMPTION: frozenset({ASSIGNED}),
    Action.RESOLVE_EXEMPTION: frozenset({EXEMPTION_REQUESTED_PERIOD}),
}


@dataclass(frozen=True)
class PeriodFacts:
    status: str
    substitute_id: str | None = None
    date: date | None = None
    label: str = "tiết"


@dataclass(frozen=True)
class PeriodTransition:
    action: Action
    from_status: str
    to_status: str
    actor_id: str
    option: str | None = None


def apply_period_action(
    case: CaseFacts,
    period: PeriodFacts,
    action: Action | str,
    actor: Actor | None,
    config: ApprovalConfig,
    *,
    option: str | None = None,
    today: date | None = None,
) -> PeriodTransition:
    if actor is None or not actor.id or not actor.role:
        raise InvalidTransition("Mọi chuyển trạng thái phải do một người thực hiện (HITL)")
    try:
        act = Action(action)
    except ValueError:
        raise InvalidTransition(f"Hành động không hợp lệ: {action!r}") from None
    if act not in PERIOD_ACTIONS:
        raise InvalidTransition(f"Hành động '{act}' không áp dụng cho từng tiết")
    check_case_state(case, act)

    if act is Action.ASSIGN:
        return _coordinate(case, period, act, actor, config, OPEN, ASSIGNED, "bố trí người dạy thay")
    if act is Action.SCHEDULE_MAKEUP:
        return _coordinate(case, period, act, actor, config, OPEN, MAKEUP, "xếp dạy bù")
    if act is Action.REQUEST_EXEMPTION:
        return _request_exemption(period, actor)
    if act is Action.RESOLVE_EXEMPTION:
        return _resolve_exemption(case, period, actor, config, option)
    return _report_done(case, period, actor, config, today)


def check_case_state(case: CaseFacts, action: Action | str = "thao tác theo tiết") -> None:
    if case.state in TERMINAL_STATES:
        raise InvalidTransition(f"Ca đã ở trạng thái cuối '{case.state}', không thể '{action}'")
    if case.state not in POST_APPROVAL_STATES:
        raise InvalidTransition(f"Chỉ thao tác theo tiết sau khi ca được duyệt, ca đang ở '{case.state}'")


def _need(period: PeriodFacts, status: str, what: str) -> None:
    if period.status != status:
        raise InvalidTransition(f"Chỉ {what} khi tiết ở '{status}', tiết đang ở '{period.status}'")


def _coordinate(
    case: CaseFacts,
    period: PeriodFacts,
    act: Action,
    actor: Actor,
    config: ApprovalConfig,
    need: str,
    to_status: str,
    what: str,
) -> PeriodTransition:
    _need(period, need, what)
    coordinator_authority(case, actor, config)
    return PeriodTransition(act, period.status, to_status, actor.id)


def _require_substitute(period: PeriodFacts, actor: Actor) -> None:
    if period.substitute_id is None:
        raise InvalidTransition("Chưa có người dạy thay nào được bố trí cho tiết này")
    if actor.id != period.substitute_id:
        raise Forbidden("Chỉ người được bố trí dạy thay tiết này mới thực hiện được thao tác này")


def _request_exemption(period: PeriodFacts, actor: Actor) -> PeriodTransition:
    _need(period, ASSIGNED, "xin miễn")
    _require_substitute(period, actor)
    return PeriodTransition(Action.REQUEST_EXEMPTION, period.status, EXEMPTION_REQUESTED_PERIOD, actor.id)


def _resolve_exemption(
    case: CaseFacts, period: PeriodFacts, actor: Actor, config: ApprovalConfig, option: str | None
) -> PeriodTransition:
    _need(period, EXEMPTION_REQUESTED_PERIOD, "xử lý xin miễn")
    coordinator_authority(case, actor, config)
    if option not in EXEMPTION_OPTIONS:
        raise InvalidTransition(f"Cách xử lý xin miễn phải là một trong {list(EXEMPTION_OPTIONS)}, nhận {option!r}")
    to_status = MAKEUP if option == "makeup" else ASSIGNED
    return PeriodTransition(
        Action.RESOLVE_EXEMPTION, period.status, to_status, actor.id, option=option
    )


def _report_done(
    case: CaseFacts, period: PeriodFacts, actor: Actor, config: ApprovalConfig, today: date | None
) -> PeriodTransition:
    if period.status == ASSIGNED:
        _require_substitute(period, actor)
        if today is not None and period.date is not None and period.date > today:
            raise InvalidTransition(
                f"Chưa báo hoàn thành được {period.label}: tiết dạy vào ngày {period.date.isoformat()}, "
                f"hôm nay mới là {today.isoformat()}"
            )
        return PeriodTransition(Action.REPORT_DONE, period.status, DONE, actor.id)
    if period.status == MAKEUP:
        coordinator_authority(case, actor, config)
        return PeriodTransition(Action.REPORT_DONE, period.status, DONE, actor.id)
    raise InvalidTransition(
        f"Chỉ báo hoàn thành khi tiết ở '{ASSIGNED}' hoặc '{MAKEUP}', tiết đang ở '{period.status}'"
    )


def derive_case_state(statuses: Iterable[str]) -> str:
    found = set(statuses)
    if not found:
        raise ValueError("Ca sau duyệt phải có ít nhất một tiết")
    unknown = found - ALL_PERIOD_STATUSES
    if unknown:
        raise ValueError(f"Trạng thái tiết không hợp lệ: {sorted(unknown)}")
    if OPEN in found:
        return AWAITING_SUBSTITUTE
    if EXEMPTION_REQUESTED_PERIOD in found:
        return EXEMPTION_REQUESTED
    if ASSIGNED in found:
        return SUBSTITUTE_ASSIGNED
    if MAKEUP in found:
        return MAKEUP_PENDING
    return COMPLETED
