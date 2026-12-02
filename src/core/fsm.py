from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from src.core.approval_config import ApprovalConfig
from src.core.errors import Forbidden, InvalidTransition

DRAFT = "draft"
SUBMITTED = "submitted"
CHANGES_REQUESTED = "changes_requested"
AWAITING_APPROVAL = "awaiting_approval"
RETURNED = "returned"
AWAITING_SUBSTITUTE = "awaiting_substitute"
SUBSTITUTE_ASSIGNED = "substitute_assigned"
EXEMPTION_REQUESTED = "exemption_requested"
MAKEUP_PENDING = "makeup_pending"
COMPLETED = "completed"
REJECTED = "rejected"
CANCELLED = "cancelled"

TERMINAL_STATES = frozenset({COMPLETED, REJECTED, CANCELLED})
EDITABLE_STATES = frozenset({DRAFT, CHANGES_REQUESTED})
CANCELLABLE_STATES = frozenset({DRAFT, SUBMITTED, CHANGES_REQUESTED, AWAITING_APPROVAL, RETURNED})
CANCEL_REQUESTABLE_STATES = frozenset({AWAITING_SUBSTITUTE, SUBSTITUTE_ASSIGNED, EXEMPTION_REQUESTED, MAKEUP_PENDING})
ALL_STATES = frozenset(
    {
        DRAFT,
        SUBMITTED,
        CHANGES_REQUESTED,
        AWAITING_APPROVAL,
        RETURNED,
        AWAITING_SUBSTITUTE,
        SUBSTITUTE_ASSIGNED,
        EXEMPTION_REQUESTED,
        MAKEUP_PENDING,
        COMPLETED,
        REJECTED,
        CANCELLED,
    }
)

APPROVAL_LEVEL = 1


class Action(StrEnum):
    SUBMIT = "submit"
    APPROVE = "approve"
    REJECT = "reject"
    REQUEST_CHANGES = "request_changes"
    RETURN = "return"
    RESUBMIT = "resubmit"
    CANCEL = "cancel"
    REQUEST_CANCEL = "request_cancel"
    APPROVE_CANCEL = "approve_cancel"
    DENY_CANCEL = "deny_cancel"
    ASSIGN = "assign"
    REPORT_DONE = "report_done"
    REQUEST_EXEMPTION = "request_exemption"
    RESOLVE_EXEMPTION = "resolve_exemption"
    SCHEDULE_MAKEUP = "schedule_makeup"


DECISION_ACTIONS = frozenset({Action.APPROVE, Action.REJECT, Action.REQUEST_CHANGES, Action.RETURN})
CANCEL_DECISION_ACTIONS = frozenset({Action.APPROVE_CANCEL, Action.DENY_CANCEL})

EXEMPTION_OPTIONS = ("keep", "replace", "makeup")


@dataclass(frozen=True)
class Actor:
    id: str
    role: str
    department: str | None = None


@dataclass(frozen=True)
class CaseFacts:
    state: str
    requester_id: str
    requester_role: str
    requester_department: str | None = None
    substitute_id: str | None = None
    department_head_available: bool = False
    requester_roles: tuple[str, ...] = ()
    cancel_requested: bool = False
    any_period_done: bool = False

    def requester_has_role(self, role: str) -> bool:
        return role in (self.requester_roles or (self.requester_role,))


@dataclass(frozen=True)
class Transition:
    action: Action
    from_state: str
    to_state: str
    actor_id: str
    option: str | None = None
    via: tuple[str, ...] = ()


def apply_action(
    facts: CaseFacts, action: Action | str, actor: Actor | None, config: ApprovalConfig, *, option: str | None = None
) -> Transition:
    if actor is None or not actor.id or not actor.role:
        raise InvalidTransition("Mọi chuyển trạng thái phải do một người thực hiện (HITL)")
    try:
        act = Action(action)
    except ValueError:
        raise InvalidTransition(f"Hành động không hợp lệ: {action!r}") from None
    if facts.state in TERMINAL_STATES:
        raise InvalidTransition(f"Ca đã ở trạng thái cuối '{facts.state}', không thể '{act}'")

    if act is Action.SUBMIT:
        return _submit(facts, actor, config)
    if act is Action.CANCEL:
        return _cancel(facts, actor)
    if act in DECISION_ACTIONS:
        return _decide(facts, act, actor, config)
    if act is Action.RESUBMIT:
        return _resubmit(facts, actor, config)
    if act is Action.REQUEST_CANCEL:
        return _request_cancel(facts, actor)
    if act in CANCEL_DECISION_ACTIONS:
        return _decide_cancel(facts, act, actor, config)
    if act is Action.ASSIGN:
        return _coordinate(facts, act, actor, config, AWAITING_SUBSTITUTE, SUBSTITUTE_ASSIGNED, "bố trí người dạy thay")
    if act is Action.SCHEDULE_MAKEUP:
        return _coordinate(facts, act, actor, config, AWAITING_SUBSTITUTE, MAKEUP_PENDING, "chuyển ca sang chờ dạy bù")
    if act is Action.RESOLVE_EXEMPTION:
        return _resolve_exemption(facts, actor, config, option)
    if act is Action.REQUEST_EXEMPTION:
        return _request_exemption(facts, actor)
    return _report_done(facts, actor, config)


def _require_requester(facts: CaseFacts, actor: Actor, what: str) -> None:
    if actor.id != facts.requester_id:
        raise Forbidden(f"Chỉ người tạo đơn mới được {what}")


def _submit(facts: CaseFacts, actor: Actor, config: ApprovalConfig) -> Transition:
    if facts.state not in EDITABLE_STATES:
        raise InvalidTransition(f"Không thể gửi duyệt khi ca ở '{facts.state}' (chỉ draft hoặc changes_requested)")
    _require_requester(facts, actor, "gửi duyệt")
    if actor.role not in config.requester_roles:
        raise Forbidden("Vai trò này không gửi đơn xin nghỉ trong hệ thống")
    return Transition(Action.SUBMIT, facts.state, AWAITING_APPROVAL, actor.id, via=(SUBMITTED,))


def _cancel(facts: CaseFacts, actor: Actor) -> Transition:
    if facts.state not in CANCELLABLE_STATES:
        if facts.state == AWAITING_SUBSTITUTE or facts.state in {
            SUBSTITUTE_ASSIGNED,
            EXEMPTION_REQUESTED,
            MAKEUP_PENDING,
        }:
            raise InvalidTransition("Đơn đã duyệt không rút được; hãy gửi yêu cầu xin hủy nghỉ để Ban Giám hiệu đồng ý")
        raise InvalidTransition(f"Không thể hủy ca ở '{facts.state}'")
    _require_requester(facts, actor, "rút đơn")
    return Transition(Action.CANCEL, facts.state, CANCELLED, actor.id)


def _request_cancel(facts: CaseFacts, actor: Actor) -> Transition:
    if facts.state not in CANCEL_REQUESTABLE_STATES:
        raise InvalidTransition(f"Chỉ xin hủy nghỉ khi đơn đã duyệt và chưa kết thúc, đơn đang ở '{facts.state}'")
    _require_requester(facts, actor, "xin hủy nghỉ")
    if facts.cancel_requested:
        raise InvalidTransition("Đơn đã có yêu cầu xin hủy nghỉ đang chờ Ban Giám hiệu")
    if facts.any_period_done:
        raise InvalidTransition("Đã có tiết được dạy thay hoặc dạy bù xong, không xin hủy nghỉ được nữa")
    return Transition(Action.REQUEST_CANCEL, facts.state, facts.state, actor.id)


def _decide_cancel(facts: CaseFacts, act: Action, actor: Actor, config: ApprovalConfig) -> Transition:
    if not facts.cancel_requested or facts.state not in CANCEL_REQUESTABLE_STATES:
        raise InvalidTransition("Đơn không có yêu cầu xin hủy nghỉ nào đang chờ (có thể người khác đã xử lý)")
    _approval_authority(facts, actor, config)
    if act is Action.APPROVE_CANCEL and facts.any_period_done:
        raise InvalidTransition(
            "Đã có tiết được dạy thay hoặc dạy bù xong trong lúc chờ, không đồng ý hủy nghỉ được nữa; hãy chọn "
            "không đồng ý"
        )
    to_state = CANCELLED if act is Action.APPROVE_CANCEL else facts.state
    return Transition(act, facts.state, to_state, actor.id)


def _approval_authority(facts: CaseFacts, actor: Actor, config: ApprovalConfig) -> None:
    if actor.id == facts.requester_id:
        raise Forbidden("Không được tự duyệt đơn của chính mình")
    if actor.role == config.approver_role:
        return
    if config.co_approver_role and actor.role == config.co_approver_role:
        if facts.requester_has_role(config.co_approver_role):
            raise Forbidden(f"Đơn của vai trò '{config.co_approver_role}' chỉ do '{config.approver_role}' duyệt")
        return
    raise Forbidden(f"Chỉ {' hoặc '.join(repr(r) for r in config.deciding_roles)} mới duyệt được đơn")


def _decide(facts: CaseFacts, act: Action, actor: Actor, config: ApprovalConfig) -> Transition:
    if facts.state != AWAITING_APPROVAL:
        raise InvalidTransition(f"Không thể '{act}' khi ca ở '{facts.state}' (không còn chờ duyệt)")
    _approval_authority(facts, actor, config)
    if act is Action.RETURN and not config.coordinator_roles:
        raise InvalidTransition("Cấu hình không có tổ trưởng điều phối để trả lại; dùng yêu cầu sửa hoặc từ chối")
    to_state = {
        Action.APPROVE: AWAITING_SUBSTITUTE,
        Action.REJECT: REJECTED,
        Action.REQUEST_CHANGES: CHANGES_REQUESTED,
        Action.RETURN: RETURNED,
    }[act]
    return Transition(act, facts.state, to_state, actor.id)


def _resubmit(facts: CaseFacts, actor: Actor, config: ApprovalConfig) -> Transition:
    if facts.state != RETURNED:
        raise InvalidTransition(f"Chỉ gửi lại khi gói đang bị trả lại, ca đang ở '{facts.state}'")
    _coordinator_authority(facts, actor, config)
    return Transition(Action.RESUBMIT, facts.state, AWAITING_APPROVAL, actor.id)


def _coordinator_authority(facts: CaseFacts, actor: Actor, config: ApprovalConfig) -> None:
    if actor.id == facts.requester_id:
        raise Forbidden("Người xin nghỉ không tự bố trí hay xử lý đơn của chính mình")
    scope = config.coordinator_scope(actor.role)
    if scope is None:
        raise Forbidden("Vai trò này không được bố trí người dạy thay hay xử lý xin miễn")
    if scope == "tenant" and config.leadership_backup_only and facts.department_head_available:
        raise Forbidden(
            "Tổ trưởng cùng tổ điều phối ca này; hiệu trưởng/BGH chỉ điều phối khi tổ không có tổ trưởng hoặc tổ trưởng "
            "là người xin nghỉ"
        )
    if scope == "tenant":
        return
    if actor.department is None or actor.department != facts.requester_department:
        raise Forbidden("Chỉ người cùng tổ với người xin nghỉ mới được bố trí hay xử lý đơn này")


def coordinator_authority(facts: CaseFacts, actor: Actor, config: ApprovalConfig) -> None:
    _coordinator_authority(facts, actor, config)


def _coordinate(
    facts: CaseFacts, act: Action, actor: Actor, config: ApprovalConfig, need_state: str, to_state: str, what: str
) -> Transition:
    if facts.state != need_state:
        raise InvalidTransition(f"Chỉ {what} khi ca ở '{need_state}', ca đang ở '{facts.state}'")
    _coordinator_authority(facts, actor, config)
    return Transition(act, facts.state, to_state, actor.id)


def _require_substitute(facts: CaseFacts, actor: Actor) -> None:
    if facts.substitute_id is None:
        raise InvalidTransition("Chưa có người dạy thay nào được bố trí cho ca này")
    if actor.id != facts.substitute_id:
        raise Forbidden("Chỉ người được bố trí dạy thay mới thực hiện được thao tác này")


def _request_exemption(facts: CaseFacts, actor: Actor) -> Transition:
    if facts.state != SUBSTITUTE_ASSIGNED:
        raise InvalidTransition(f"Chỉ xin miễn khi ca ở '{SUBSTITUTE_ASSIGNED}', ca đang ở '{facts.state}'")
    _require_substitute(facts, actor)
    return Transition(Action.REQUEST_EXEMPTION, facts.state, EXEMPTION_REQUESTED, actor.id)


def _resolve_exemption(facts: CaseFacts, actor: Actor, config: ApprovalConfig, option: str | None) -> Transition:
    if facts.state != EXEMPTION_REQUESTED:
        raise InvalidTransition(f"Chỉ xử lý xin miễn khi ca ở '{EXEMPTION_REQUESTED}', ca đang ở '{facts.state}'")
    _coordinator_authority(facts, actor, config)
    if option not in EXEMPTION_OPTIONS:
        raise InvalidTransition(f"Cách xử lý xin miễn phải là một trong {list(EXEMPTION_OPTIONS)}, nhận {option!r}")
    to_state = MAKEUP_PENDING if option == "makeup" else SUBSTITUTE_ASSIGNED
    return Transition(Action.RESOLVE_EXEMPTION, facts.state, to_state, actor.id, option=option)


def _report_done(facts: CaseFacts, actor: Actor, config: ApprovalConfig) -> Transition:
    if facts.state == SUBSTITUTE_ASSIGNED:
        _require_substitute(facts, actor)
        return Transition(Action.REPORT_DONE, facts.state, COMPLETED, actor.id)
    if facts.state == MAKEUP_PENDING:
        _coordinator_authority(facts, actor, config)
        return Transition(Action.REPORT_DONE, facts.state, COMPLETED, actor.id)
    raise InvalidTransition(
        f"Chỉ báo hoàn thành khi ca ở '{SUBSTITUTE_ASSIGNED}' hoặc '{MAKEUP_PENDING}', ca đang ở '{facts.state}'"
    )
