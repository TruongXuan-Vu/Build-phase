"""Engine chuyển trạng thái THEO TỪNG TIẾT (bố trí dạy thay theo tiết) — hàm thuần, không I/O, không đụng DB.

Sau khi ca được duyệt, mỗi tiết cần dạy thay (`CasePeriod`) có trạng thái riêng:

    open --assign--> assigned --report_done (người thay)--> done
      |                  |
      |                  +--request_exemption (người thay, kèm lý do)--> exemption_requested
      |                                   |  --resolve keep / replace--> assigned
      |                                   |  --resolve makeup---------> makeup
      +--schedule_makeup--> makeup --report_done (người điều phối xác nhận đã dạy bù)--> done

Quyền dùng lại `fsm.coordinator_authority`: hiệu trưởng, BGH được ủy quyền cho cơ sở của đơn, hoặc tổ trưởng cùng tổ;
người xin nghỉ không tự xử lý đơn của mình. Người thay chỉ thao tác trên tiết được bố trí cho chính mình. Bất biến HITL:
mọi chuyển trạng thái cần một `Actor` (người). Trạng thái của CA không do engine này đặt trực tiếp mà được tổng hợp từ
các tiết bằng `derive_case_state`.

Lỗi theo cùng quy ước với `src/core/fsm.py`: `InvalidTransition` (409) khi sai trạng thái, `Forbidden` (403) khi sai
người. Thứ tự: kiểm trạng thái trước, kiểm người sau.
"""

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

# --- Trạng thái của một tiết (chuỗi, lưu thẳng vào DB) ---
OPEN = "open"
ASSIGNED = "assigned"
EXEMPTION_REQUESTED_PERIOD = "exemption_requested"
MAKEUP = "makeup"
DONE = "done"

ALL_PERIOD_STATUSES = frozenset({OPEN, ASSIGNED, EXEMPTION_REQUESTED_PERIOD, MAKEUP, DONE})

# Trạng thái ca mà các hành động theo tiết được phép chạy (ca đã duyệt xong, chưa kết thúc)
POST_APPROVAL_STATES = frozenset({AWAITING_SUBSTITUTE, SUBSTITUTE_ASSIGNED, EXEMPTION_REQUESTED, MAKEUP_PENDING})

PERIOD_ACTIONS = frozenset(
    {Action.ASSIGN, Action.SCHEDULE_MAKEUP, Action.REPORT_DONE, Action.REQUEST_EXEMPTION, Action.RESOLVE_EXEMPTION}
)

# Hành động nào áp dụng được ở trạng thái tiết nào (service dùng để chọn các tiết "hợp lệ" khi người gọi bỏ trống period_ids)
APPLICABLE_STATUSES: dict[Action, frozenset[str]] = {
    Action.ASSIGN: frozenset({OPEN}),
    Action.SCHEDULE_MAKEUP: frozenset({OPEN}),
    Action.REPORT_DONE: frozenset({ASSIGNED, MAKEUP}),
    Action.REQUEST_EXEMPTION: frozenset({ASSIGNED}),
    Action.RESOLVE_EXEMPTION: frozenset({EXEMPTION_REQUESTED_PERIOD}),
}


@dataclass(frozen=True)
class PeriodFacts:
    """Những gì engine cần biết về một tiết (service dựng từ DB)."""

    status: str
    substitute_id: str | None = None  # người đang được bố trí dạy tiết này (nếu có)
    date: date | None = None  # ngày của tiết; cùng `today` để chặn báo hoàn thành sớm hơn ngày dạy
    label: str = "tiết"  # tên tiết dùng trong thông báo lỗi, ví dụ "tiết 3 ngày 2026-11-23"


@dataclass(frozen=True)
class PeriodTransition:
    action: Action
    from_status: str
    to_status: str
    actor_id: str
    acting_for: str | None = None  # hiệu trưởng đã ủy quyền, khi người thực hiện hành động theo ủy quyền
    option: str | None = None  # cách xử lý xin miễn (resolve_exemption)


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
    """Ca phải đã được duyệt xong và chưa kết thúc thì mới thao tác theo tiết được."""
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
    acting_for = coordinator_authority(case, actor, config)
    return PeriodTransition(act, period.status, to_status, actor.id, acting_for=acting_for)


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
    acting_for = coordinator_authority(case, actor, config)
    if option not in EXEMPTION_OPTIONS:
        raise InvalidTransition(f"Cách xử lý xin miễn phải là một trong {list(EXEMPTION_OPTIONS)}, nhận {option!r}")
    to_status = MAKEUP if option == "makeup" else ASSIGNED  # giữ phân công hoặc đổi người
    return PeriodTransition(
        Action.RESOLVE_EXEMPTION, period.status, to_status, actor.id, acting_for=acting_for, option=option
    )


def _report_done(
    case: CaseFacts, period: PeriodFacts, actor: Actor, config: ApprovalConfig, today: date | None
) -> PeriodTransition:
    """Hoàn thành: người thay báo xong tiết được bố trí (chỉ khi ngày của tiết <= `today`, nếu service truyền `today`),
    hoặc người điều phối xác nhận tiết đã dạy bù."""
    if period.status == ASSIGNED:
        _require_substitute(period, actor)
        if today is not None and period.date is not None and period.date > today:
            raise InvalidTransition(
                f"Chưa báo hoàn thành được {period.label}: tiết dạy vào ngày {period.date.isoformat()}, "
                f"hôm nay mới là {today.isoformat()}"
            )
        return PeriodTransition(Action.REPORT_DONE, period.status, DONE, actor.id)
    if period.status == MAKEUP:
        acting_for = coordinator_authority(case, actor, config)
        return PeriodTransition(Action.REPORT_DONE, period.status, DONE, actor.id, acting_for=acting_for)
    raise InvalidTransition(
        f"Chỉ báo hoàn thành khi tiết ở '{ASSIGNED}' hoặc '{MAKEUP}', tiết đang ở '{period.status}'"
    )


def derive_case_state(statuses: Iterable[str]) -> str:
    """Trạng thái của ca (sau duyệt) tổng hợp từ trạng thái các tiết, theo thứ tự ưu tiên:

    còn tiết open -> awaiting_substitute; có exemption_requested -> exemption_requested; còn assigned ->
    substitute_assigned; chỉ còn makeup (chưa done) -> makeup_pending; mọi tiết done -> completed.
    """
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
