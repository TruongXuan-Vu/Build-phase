"""Engine chuyển trạng thái duyệt — Quy trình v2: hàm thuần, không đụng DB, không I/O.

Nhận (trạng thái hiện tại, hành động, người thực hiện, cấu hình duyệt) và trả `Transition`,
hoặc ném lỗi chuẩn của API:
- `InvalidTransition` (409): hành động không áp dụng được ở trạng thái này.
- `Forbidden` (403): người thực hiện không có quyền (sai vai trò, khác tổ, tự duyệt/tự xử lý đơn của mình, không phải
  người được bố trí...).

Luồng (docs/ontology.md §2, theo Quy trình v2):

    draft --submit--> awaiting_approval --approve--> awaiting_substitute --assign--> substitute_assigned
        ^                  |   |                          |                              |      |
        |                  |   +--reject--> rejected      +--schedule_makeup--> makeup_pending     |
        +-- changes_requested <-request_changes-+                                         |      |
                   returned <-return (BGH, kèm lý do)-+  (tổ trưởng --resubmit--> awaiting_approval)
                                                              report_done (người thay) -> completed
                          exemption_requested <--request_exemption (người thay, kèm lý do)--+
                          --resolve_exemption: keep/replace -> substitute_assigned, makeup -> makeup_pending
                          makeup_pending --report_done (người điều phối)--> completed
    (cancel = rút đơn: người tạo rút được trước khi duyệt xong, kể cả khi đơn đang bị trả lại cho tổ trưởng)
    (sau duyệt: người tạo xin hủy nghỉ `request_cancel` kèm lý do -> BGH `approve_cancel` (ca -> cancelled) hoặc
     `deny_cancel` (ca giữ nguyên); xin hủy là cờ trên ca, không phải trạng thái; có tiết dạy xong trong lúc chờ thì
     chỉ còn `deny_cancel`)

Duyệt MỘT bước bởi Ban Giám hiệu: hiệu trưởng hoặc phó hiệu trưởng (`co_approver_role`), cùng quyền, KHÔNG có ủy
quyền, một cơ sở. Ai duyệt trước thì người kia nhận 409 (ca không còn chờ duyệt). Đơn của chính phó hiệu trưởng chỉ
hiệu trưởng duyệt; không ai tự duyệt đơn của mình; tổ trưởng không duyệt. "Trả lại" (`return`) đưa gói về tổ trưởng
(không về người xin nghỉ), bắt buộc lý do; tổ trưởng (hoặc người điều phối dự phòng) gửi lại bằng `resubmit`.
Bố trí/xử lý xin miễn/xếp dạy bù: Ban Giám hiệu (dự phòng khi `leadership_backup_only`) hoặc tổ trưởng cùng tổ.
Nghỉ đột xuất không đổi luồng (chỉ là cờ ưu tiên ở tầng khác).

Bố trí THEO TỪNG TIẾT: các hành động sau duyệt (assign, report_done, request_exemption, resolve_exemption,
schedule_makeup) ở service chạy trên từng tiết của ca bằng `src/core/period_fsm.py`, còn trạng thái của ca được tổng
hợp từ các tiết. Các nhánh bố trí ở đây (cấp ca) giữ nguyên làm đặc tả cho trường hợp ca chỉ có một tiết và để test;
service không gọi chúng cho hành động sau duyệt.

Bất biến HITL: mọi chuyển trạng thái đều cần một `Actor` (người). Không có hàm công khai nào
chuyển trạng thái mà không có người; `submitted` chỉ nằm trong `Transition.via` của `submit` và là
trạng thái dành cho đường quay về về sau (chưa làm).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from src.core.approval_config import ApprovalConfig
from src.core.errors import Forbidden, InvalidTransition

# --- Trạng thái (chuỗi, lưu thẳng vào DB) ---
DRAFT = "draft"
SUBMITTED = "submitted"  # giữ cho đường quay về về sau; luồng chính không dừng ở đây
CHANGES_REQUESTED = "changes_requested"
AWAITING_APPROVAL = "awaiting_approval"  # chờ Ban Giám hiệu duyệt (hiệu trưởng hoặc phó hiệu trưởng, một bước)
RETURNED = "returned"  # BGH trả gói cho tổ trưởng (kèm lý do); người xin nghỉ chỉ thấy "đang được bố trí lại"
AWAITING_SUBSTITUTE = "awaiting_substitute"  # đã duyệt, chờ bố trí người thay
SUBSTITUTE_ASSIGNED = "substitute_assigned"  # đã bố trí, chờ người thay báo hoàn thành
EXEMPTION_REQUESTED = "exemption_requested"  # người thay xin miễn/đổi, chờ người điều phối xử lý
MAKEUP_PENDING = "makeup_pending"  # chờ dạy bù (không có người thay, hoặc xin miễn được xử lý bằng dạy bù)
COMPLETED = "completed"
REJECTED = "rejected"
CANCELLED = "cancelled"

TERMINAL_STATES = frozenset({COMPLETED, REJECTED, CANCELLED})
EDITABLE_STATES = frozenset({DRAFT, CHANGES_REQUESTED})
CANCELLABLE_STATES = frozenset({DRAFT, SUBMITTED, CHANGES_REQUESTED, AWAITING_APPROVAL, RETURNED})
# Đã duyệt, chưa kết thúc: người tạo xin hủy nghỉ được (BGH đồng ý thì ca thành cancelled)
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

APPROVAL_LEVEL = 1  # chỉ còn một bước duyệt; ApprovalStep.level luôn là 1


class Action(StrEnum):
    SUBMIT = "submit"
    APPROVE = "approve"
    REJECT = "reject"
    REQUEST_CHANGES = "request_changes"
    RETURN = "return"  # BGH trả gói cho tổ trưởng
    RESUBMIT = "resubmit"  # tổ trưởng gửi lại gói đã bị trả
    CANCEL = "cancel"
    REQUEST_CANCEL = "request_cancel"  # người tạo xin hủy nghỉ sau khi đã duyệt
    APPROVE_CANCEL = "approve_cancel"  # BGH đồng ý hủy nghỉ
    DENY_CANCEL = "deny_cancel"  # BGH không đồng ý hủy nghỉ
    ASSIGN = "assign"
    REPORT_DONE = "report_done"
    REQUEST_EXEMPTION = "request_exemption"
    RESOLVE_EXEMPTION = "resolve_exemption"
    SCHEDULE_MAKEUP = "schedule_makeup"


DECISION_ACTIONS = frozenset({Action.APPROVE, Action.REJECT, Action.REQUEST_CHANGES, Action.RETURN})
CANCEL_DECISION_ACTIONS = frozenset({Action.APPROVE_CANCEL, Action.DENY_CANCEL})

# Cách xử lý một yêu cầu xin miễn/đổi (đối số `option` của resolve_exemption)
EXEMPTION_OPTIONS = ("keep", "replace", "makeup")


@dataclass(frozen=True)
class Actor:
    id: str
    role: str  # chuỗi tự do, không enum
    department: str | None = None


@dataclass(frozen=True)
class CaseFacts:
    """Những gì engine cần biết về ca (service dựng từ DB; engine không biết DB)."""

    state: str
    requester_id: str
    requester_role: str
    requester_department: str | None = None
    substitute_id: str | None = None  # người đang được bố trí dạy thay (nếu có)
    # Tổ của người xin nghỉ có tổ trưởng KHÁC người xin nghỉ không (đã xác nhận với trường 18/11: tổ trưởng cùng tổ
    # điều phối; hiệu trưởng/BGH chỉ dự phòng khi tổ không có tổ trưởng hoặc tổ trưởng là người nghỉ)
    department_head_available: bool = False
    # Mọi vai trò của người xin nghỉ (chính và phụ). Trống thì chỉ xét `requester_role`.
    requester_roles: tuple[str, ...] = ()
    cancel_requested: bool = False  # người tạo đã xin hủy nghỉ, đang chờ BGH
    any_period_done: bool = False  # đã có tiết dạy xong (dạy thay hoặc dạy bù): không xin hủy nghỉ được nữa

    def requester_has_role(self, role: str) -> bool:
        return role in (self.requester_roles or (self.requester_role,))


@dataclass(frozen=True)
class Transition:
    action: Action
    from_state: str
    to_state: str
    actor_id: str
    option: str | None = None  # cách xử lý xin miễn (resolve_exemption)
    via: tuple[str, ...] = ()  # trạng thái trung gian đã đi qua trong cùng hành động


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
    return _report_done(facts, actor, config)  # REPORT_DONE


# ---------- người tạo đơn ----------


def _require_requester(facts: CaseFacts, actor: Actor, what: str) -> None:
    if actor.id != facts.requester_id:
        raise Forbidden(f"Chỉ người tạo đơn mới được {what}")


def _submit(facts: CaseFacts, actor: Actor, config: ApprovalConfig) -> Transition:
    if facts.state not in EDITABLE_STATES:
        raise InvalidTransition(f"Không thể gửi duyệt khi ca ở '{facts.state}' (chỉ draft hoặc changes_requested)")
    _require_requester(facts, actor, "gửi duyệt")
    if actor.role not in config.requester_roles:
        raise Forbidden("Vai trò này không gửi đơn xin nghỉ trong hệ thống")
    # Một bước duyệt duy nhất, định tuyến theo cơ sở của đơn: gửi lại sau changes_requested cũng về đây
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
    """Xin hủy nghỉ sau khi đã duyệt: chỉ người tạo, chưa có tiết nào dạy xong, chưa có yêu cầu nào đang chờ."""
    if facts.state not in CANCEL_REQUESTABLE_STATES:
        raise InvalidTransition(f"Chỉ xin hủy nghỉ khi đơn đã duyệt và chưa kết thúc, đơn đang ở '{facts.state}'")
    _require_requester(facts, actor, "xin hủy nghỉ")
    if facts.cancel_requested:
        raise InvalidTransition("Đơn đã có yêu cầu xin hủy nghỉ đang chờ Ban Giám hiệu")
    if facts.any_period_done:
        raise InvalidTransition("Đã có tiết được dạy thay hoặc dạy bù xong, không xin hủy nghỉ được nữa")
    return Transition(Action.REQUEST_CANCEL, facts.state, facts.state, actor.id)


def _decide_cancel(facts: CaseFacts, act: Action, actor: Actor, config: ApprovalConfig) -> Transition:
    """BGH đồng ý (ca -> cancelled) hoặc không đồng ý (ca giữ nguyên) yêu cầu xin hủy nghỉ."""
    if not facts.cancel_requested or facts.state not in CANCEL_REQUESTABLE_STATES:
        raise InvalidTransition("Đơn không có yêu cầu xin hủy nghỉ nào đang chờ (có thể người khác đã xử lý)")
    _approval_authority(facts, actor, config)
    if act is Action.APPROVE_CANCEL and facts.any_period_done:
        # Tiết vẫn chạy trong lúc yêu cầu chờ: có người đã dạy thay/dạy bù xong thì không hủy ca được nữa, chỉ từ chối
        raise InvalidTransition(
            "Đã có tiết được dạy thay hoặc dạy bù xong trong lúc chờ, không đồng ý hủy nghỉ được nữa; hãy chọn "
            "không đồng ý"
        )
    to_state = CANCELLED if act is Action.APPROVE_CANCEL else facts.state
    return Transition(act, facts.state, to_state, actor.id)


# ---------- duyệt (một bước, Ban Giám hiệu) ----------


def _approval_authority(facts: CaseFacts, actor: Actor, config: ApprovalConfig) -> None:
    """Kiểm tra quyền duyệt: hiệu trưởng hoặc phó hiệu trưởng (không ủy quyền, một cơ sở)."""
    if actor.id == facts.requester_id:
        raise Forbidden("Không được tự duyệt đơn của chính mình")
    if actor.role == config.approver_role:
        return
    if config.co_approver_role and actor.role == config.co_approver_role:
        if facts.requester_has_role(config.co_approver_role):  # cả khi là vai trò phụ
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
    """Tổ trưởng cùng tổ (hoặc người điều phối dự phòng) gửi lại gói đã bị Ban Giám hiệu trả lại."""
    if facts.state != RETURNED:
        raise InvalidTransition(f"Chỉ gửi lại khi gói đang bị trả lại, ca đang ở '{facts.state}'")
    _coordinator_authority(facts, actor, config)
    return Transition(Action.RESUBMIT, facts.state, AWAITING_APPROVAL, actor.id)


# ---------- bố trí, xin miễn, dạy bù ----------


def _coordinator_authority(facts: CaseFacts, actor: Actor, config: ApprovalConfig) -> None:
    """Quyền bố trí/xử lý xin miễn/xếp dạy bù: Ban Giám hiệu (cả trường) hoặc tổ trưởng cùng tổ."""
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
    """Tên công khai của quyền điều phối để `src/core/period_fsm.py` dùng lại (bố trí theo từng tiết)."""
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
    to_state = MAKEUP_PENDING if option == "makeup" else SUBSTITUTE_ASSIGNED  # giữ phân công hoặc đổi người
    return Transition(Action.RESOLVE_EXEMPTION, facts.state, to_state, actor.id, option=option)


def _report_done(facts: CaseFacts, actor: Actor, config: ApprovalConfig) -> Transition:
    """Hoàn thành: người thay báo xong (substitute_assigned), hoặc người điều phối xác nhận đã dạy bù (makeup_pending)."""
    if facts.state == SUBSTITUTE_ASSIGNED:
        _require_substitute(facts, actor)
        return Transition(Action.REPORT_DONE, facts.state, COMPLETED, actor.id)
    if facts.state == MAKEUP_PENDING:
        _coordinator_authority(facts, actor, config)
        return Transition(Action.REPORT_DONE, facts.state, COMPLETED, actor.id)
    raise InvalidTransition(
        f"Chỉ báo hoàn thành khi ca ở '{SUBSTITUTE_ASSIGNED}' hoặc '{MAKEUP_PENDING}', ca đang ở '{facts.state}'"
    )
