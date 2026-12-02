"""Nghiệp vụ ca nghỉ (Quy trình v2): tạo, sửa, gửi duyệt, duyệt (cả gói hoặc một phần), trả lại cho tổ trưởng, rút
đơn, xin hủy nghỉ sau duyệt; sau duyệt: bố trí người thay, xin miễn, dạy bù THEO TỪNG TIẾT.

Mỗi hàm ghi: tìm ca trong phạm vi được xem (lọc tenant) -> kiểm tra `version` -> gọi engine (src/core/fsm.py cho
duyệt, src/core/period_fsm.py cho từng tiết) -> cập nhật có điều kiện theo version -> ghi ApprovalStep/SubstituteProposal
(nếu có) và AuditLog. Khi gửi duyệt, ca sinh các tiết cần dạy thay từ thời khóa biểu của người nghỉ
(src/services/periods.py) để tổ trưởng chuẩn bị gói phương án trước duyệt (`plan`, bản ghi `planned` chưa báo ai); khi
duyệt, phương án của tiết không bị giữ lại thành phân công; sau duyệt, trạng thái của ca tổng hợp từ các tiết.
Tất cả trong MỘT giao dịch do tầng gọi commit (hàm ở đây chỉ flush), nên lỗi giữa chừng
rollback cả ca lẫn audit. Duyệt bởi Ban Giám hiệu (hiệu trưởng hoặc phó hiệu trưởng), không ủy quyền, một cơ sở: ai
quyết định trước thì người kia nhận 409 nêu tên người đã quyết định.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.orm import Session

from src.core import clock
from src.core import period_fsm as pf
from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser, tenant_select
from src.core.errors import Forbidden, InvalidTransition, NotFound, ValidationFailed, VersionConflict
from src.core.fsm import (
    ALL_STATES,
    APPROVAL_LEVEL,
    AWAITING_APPROVAL,
    CANCEL_DECISION_ACTIONS,
    CANCELLED,
    DECISION_ACTIONS,
    DRAFT,
    EDITABLE_STATES,
    EXEMPTION_OPTIONS,
    REJECTED,
    RETURNED,
    Action,
    Actor,
    CaseFacts,
    Transition,
    apply_action,
)
from src.core.fsm import coordinator_authority as fsm_coordinator_authority
from src.core.labels import fmt_date
from src.core.versioning import check_version
from src.db.models import ApprovalStep, AuditLog, Case, CasePeriod, SubstituteProposal, User
from src.services import periods, substitutes
from src.services.audit import list_audit, record_audit
from src.services.calendar import leave_working_days

# Vai trò xem được mọi ca của trường ngoài approver_role (admin: dashboard). TẠM THỜI viết ở đây vì vai trò
# chưa chốt; chuyển vào pack khi chốt.
EXTRA_VIEW_ALL_ROLES = frozenset({"admin"})

EDITABLE_FIELDS = ("leave_type", "date_from", "date_to", "reason", "urgent")


def _cfg(config: ApprovalConfig | None) -> ApprovalConfig:
    return config or get_approval_config()


def case_working_days(case: Case) -> int:
    """Số ngày làm việc của đơn (chỉ để hiển thị; Quy trình v2 không định tuyến theo số ngày)."""
    return leave_working_days(case.date_from, case.date_to)


# ---------- phạm vi xem ----------


def _scoped_cases(session: Session, user: CurrentUser, cfg: ApprovalConfig) -> Select:
    """Truy vấn ca mà người dùng được xem: luôn lọc tenant, rồi theo vai trò.

    - Ban Giám hiệu (hiệu trưởng, phó hiệu trưởng) và admin: cả trường (một cơ sở).
    - mọi người: đơn của mình, và ca có mình ĐANG là người thay của ít nhất một tiết (bản ghi assigned,
      exemption_requested hoặc done); người đã bị released (được miễn hoặc bị thay) không còn thấy ca.
    - tổ trưởng (vai trò điều phối còn lại): thêm ca của người tạo cùng tổ (department).
    """
    q = tenant_select(Case, user)
    if user.role in cfg.deciding_roles or user.role in EXTRA_VIEW_ALL_ROLES:
        return q
    assigned_to_me = select(SubstituteProposal.case_id).where(
        SubstituteProposal.teacher_id == user.id,
        SubstituteProposal.tenant_id == user.tenant_id,
        SubstituteProposal.status.in_(substitutes.VISIBLE_STATUSES),
    )
    conds = [Case.requester_id == user.id, Case.id.in_(assigned_to_me)]
    if cfg.coordinator_scope(user.role) == "department" and user.department is not None:
        same_department = select(User.id).where(User.tenant_id == user.tenant_id, User.department == user.department)
        conds.append(Case.requester_id.in_(same_department))
    return q.where(or_(*conds))


def get_case(session: Session, user: CurrentUser, case_id: str, config: ApprovalConfig | None = None) -> Case:
    """Lấy ca trong phạm vi được xem; không có hoặc không được xem đều là NotFound (không lộ sự tồn tại)."""
    case = session.scalars(_scoped_cases(session, user, _cfg(config)).where(Case.id == case_id)).first()
    if case is None:
        raise NotFound("Không tìm thấy ca nghỉ")
    return case


def get_case_for_action(session: Session, user: CurrentUser, case_id: str, cfg: ApprovalConfig) -> Case:
    """Ca để ghi: như get_case (giữ tên để các nơi gọi không đổi)."""
    return get_case(session, user, case_id, cfg)


def list_cases(
    session: Session,
    user: CurrentUser,
    *,
    state: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    config: ApprovalConfig | None = None,
) -> list[Case]:
    q = _scoped_cases(session, user, _cfg(config))
    if state:
        q = q.where(Case.state == state)
    if date_from:
        q = q.where(Case.date_to >= date_from)  # ca còn chạm vào khoảng [date_from, date_to]
    if date_to:
        q = q.where(Case.date_from <= date_to)
    return list(session.scalars(q.order_by(Case.created_at.desc(), Case.id)))


def list_steps(session: Session, case: Case) -> list[ApprovalStep]:
    return list(session.scalars(select(ApprovalStep).where(ApprovalStep.case_id == case.id).order_by(ApprovalStep.id)))


def audit_trail(
    session: Session, user: CurrentUser, case_id: str, config: ApprovalConfig | None = None
) -> list[AuditLog]:
    case = get_case(session, user, case_id, config)
    return list_audit(session, tenant_id=user.tenant_id, case_id=case.id)


def list_substitutes(
    session: Session, user: CurrentUser, case_id: str, config: ApprovalConfig | None = None
) -> list[SubstituteProposal]:
    return substitutes.list_proposals(session, get_case(session, user, case_id, config))


# ---------- tiện ích ghi ----------


def _validate_range(date_from: date, date_to: date) -> None:
    if date_to < date_from:
        raise ValidationFailed("date_to phải không trước date_from", fields=["date_to"])
    if leave_working_days(date_from, date_to) == 0:
        raise ValidationFailed("Khoảng ngày không có ngày làm việc nào", fields=["date_from", "date_to"])


# C-04: đơn đã gửi đi (chờ duyệt hoặc đã duyệt) mới "giữ" ngày; nháp và đơn bị trả lại để sửa thì chưa. Trùng ngày chỉ
# CẢNH BÁO trên thẻ và bản nháp, không chặn gửi (chưa xác nhận với trường có cấm hai đơn chồng ngày không).
HOLDING_STATES = ALL_STATES - EDITABLE_STATES - {REJECTED, CANCELLED}


def overlapping_cases(
    session: Session, tenant_id: str, requester_id: str, date_from: date, date_to: date, *, exclude_id: str | None = None
) -> list[Case]:
    """C-04: đơn đã gửi của cùng người có khoảng ngày giao với [date_from, date_to] (gồm cả hai đầu)."""
    q = select(Case).where(
        Case.tenant_id == tenant_id,
        Case.requester_id == requester_id,
        Case.state.in_(HOLDING_STATES),
        Case.date_from <= date_to,
        Case.date_to >= date_from,
    )
    if exclude_id:
        q = q.where(Case.id != exclude_id)
    return list(session.scalars(q.order_by(Case.date_from, Case.id)))


def _cas_update(session: Session, case: Case, expected_version: int, **values: Any) -> None:
    """Ghi có điều kiện `version == expected_version` và tăng version; hai người ghi cùng lúc thì một người thua."""
    result = session.execute(
        update(Case)
        .where(Case.id == case.id, Case.tenant_id == case.tenant_id, Case.version == expected_version)
        .values(version=expected_version + 1, **values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise VersionConflict("Ca vừa được người khác thay đổi; tải lại rồi thử lại")
    session.refresh(case)


def _require_requester_role(user: CurrentUser, cfg: ApprovalConfig) -> None:
    if user.role not in cfg.requester_roles:
        if user.role == cfg.approver_role:
            raise Forbidden(
                f"{cfg.role_label(cfg.approver_role)} xin nghỉ ngoài hệ thống, không tạo hay gửi đơn trong hệ thống"
            )
        raise Forbidden("Vai trò này không tạo hay gửi đơn xin nghỉ")


def _require_owner(user: CurrentUser, case: Case, what: str) -> None:
    if case.requester_id != user.id:
        raise Forbidden(f"Chỉ người tạo đơn mới được {what}")


def _actor(session: Session, user: CurrentUser, cfg: ApprovalConfig) -> Actor:
    return Actor(user.id, user.role, user.department)


def _facts(session: Session, case: Case, cfg: ApprovalConfig | None = None) -> CaseFacts:
    requester = session.get(User, case.requester_id)
    return CaseFacts(
        state=case.state,
        requester_id=case.requester_id,
        requester_role=requester.role if requester else "",
        requester_department=requester.department if requester else None,
        department_head_available=department_head_available(session, case, requester, cfg),
        requester_roles=tuple(requester.all_roles) if requester else (),
        cancel_requested=case.cancel_requested_at is not None,
        any_period_done=any(p.status == pf.DONE for p in periods.list_periods(session, case)),
    )


def department_head_available(
    session: Session, case: Case, requester: User | None, config: ApprovalConfig | None = None
) -> bool:
    """Tổ của người xin nghỉ có tổ trưởng (vai trò điều phối phạm vi tổ, chính hoặc phụ) khác người xin nghỉ không."""
    if requester is None or requester.department is None:
        return False
    cfg = _cfg(config)
    if not cfg.leadership_backup_only:
        return False
    dept_roles = {r for r in cfg.coordinator_roles if cfg.coordinator_scope(r) == "department"}
    if not dept_roles:
        return False
    people = session.scalars(
        select(User).where(
            User.tenant_id == case.tenant_id, User.department == requester.department, User.id != requester.id
        )
    )
    return any(dept_roles & set(u.all_roles) for u in people)


# ---------- người tạo đơn ----------


def create_draft(
    session: Session,
    user: CurrentUser,
    *,
    leave_type: str,
    date_from: date,
    date_to: date,
    reason: str,
    urgent: bool = False,
    config: ApprovalConfig | None = None,
) -> Case:
    cfg = _cfg(config)
    _require_requester_role(user, cfg)
    _validate_range(date_from, date_to)
    case = Case(
        id=uuid.uuid4().hex,
        tenant_id=user.tenant_id,
        requester_id=user.id,
        campus_id=user.campus_id,  # chỉ để hiển thị (một cơ sở)
        leave_type=leave_type,
        date_from=date_from,
        date_to=date_to,
        reason=reason,
        urgent=urgent,
        state=DRAFT,
        version=1,
    )
    session.add(case)
    session.flush()
    record_audit(
        session,
        tenant_id=user.tenant_id,
        case_id=case.id,
        actor_id=user.id,
        action="case.create",
        tool_result={"to": DRAFT, "version": 1, "campus_id": case.campus_id},
        pack_version=cfg.pack_version,
    )
    return case


def patch(
    session: Session,
    user: CurrentUser,
    case_id: str,
    version: int,
    changes: dict[str, Any],
    config: ApprovalConfig | None = None,
) -> Case:
    """Sửa đơn; chỉ người tạo, chỉ khi draft hoặc changes_requested. Trạng thái không đổi."""
    cfg = _cfg(config)
    case = get_case(session, user, case_id, cfg)
    _require_owner(user, case, "sửa đơn")
    _require_requester_role(user, cfg)
    check_version(case.version, version)
    if case.state not in EDITABLE_STATES:
        raise InvalidTransition(f"Chỉ sửa được ca ở draft hoặc changes_requested, ca đang ở '{case.state}'")
    values = {k: v for k, v in changes.items() if k in EDITABLE_FIELDS and v is not None}
    if not values:
        raise ValidationFailed("Không có trường nào để sửa", fields=list(EDITABLE_FIELDS))
    _validate_range(values.get("date_from", case.date_from), values.get("date_to", case.date_to))
    _cas_update(session, case, version, **values)
    record_audit(
        session,
        tenant_id=user.tenant_id,
        case_id=case.id,
        actor_id=user.id,
        action="case.update",
        tool_result={"fields": sorted(values), "state": case.state, "version": case.version},
        pack_version=cfg.pack_version,
    )
    return case


# ---------- chuyển trạng thái (một chỗ duy nhất) ----------


def _transition(
    session: Session,
    user: CurrentUser,
    case_id: str,
    version: int,
    action: Action,
    config: ApprovalConfig | None,
    *,
    note: str | None = None,
    hold: list[HoldRef] | None = None,
    hold_period_ids: list[str] | None = None,
) -> Case:
    """Chuyển trạng thái DUYỆT của ca (gửi, duyệt, từ chối, yêu cầu sửa, trả lại, gửi lại, rút đơn, xin hủy nghỉ và
    quyết định xin hủy). Hành động sau duyệt: `_period_action`.

    Gửi/gửi lại sinh các tiết của ca (nếu chưa có) để tổ trưởng chuẩn bị phương án trước duyệt (`plan`). Duyệt chốt gói:
    tiết không bị giữ mà có phương án thì phương án thành phân công thật (người thay được báo); tiết bị giữ (duyệt một
    phần) vẫn open, phương án vẫn chỉ là dự kiến, chờ tổ trưởng chốt. Yêu cầu sửa xóa tiết và phương án (giáo viên có
    thể đổi ngày); từ chối và rút đơn trước duyệt cũng xóa (ca không còn tiết nào cần người)."""
    cfg = _cfg(config)
    case = get_case_for_action(session, user, case_id, cfg)
    if action in DECISION_ACTIONS or action in CANCEL_DECISION_ACTIONS:
        _raise_if_decided_by_other(session, case, action)
    check_version(case.version, version)
    if action is Action.SUBMIT:
        _require_requester_role(user, cfg)
    t: Transition = apply_action(_facts(session, case, cfg), action, _actor(session, user, cfg), cfg)

    values: dict[str, Any] = {"state": t.to_state}
    package: _Package | None = None
    if action is Action.APPROVE:
        values["approver_id"] = user.id
        package = _approval_package(session, case, hold or [], hold_period_ids or [])
        values["state"] = package.case_state
    if action is Action.REQUEST_CANCEL:
        values.update(cancel_requested_at=clock.now(), cancel_reason=note)
    if action in CANCEL_DECISION_ACTIONS:
        values.update(cancel_requested_at=None)
    try:
        _cas_update(session, case, version, **values)
    except VersionConflict:
        if action in DECISION_ACTIONS or action in CANCEL_DECISION_ACTIONS:  # người kia vừa quyết định xong trước
            session.refresh(case)
            _raise_if_decided_by_other(session, case, action)
        raise
    detail: dict[str, Any] = {"from": t.from_state, "to": case.state, "version": case.version}
    if t.via:
        detail["via"] = list(t.via)
    if note:
        detail["note"] = note
    if action in CANCEL_DECISION_ACTIONS and case.cancel_reason:
        detail["cancel_reason"] = case.cancel_reason

    if action in DECISION_ACTIONS or action in CANCEL_DECISION_ACTIONS:
        session.add(
            ApprovalStep(case_id=case.id, level=APPROVAL_LEVEL, approver_id=user.id, decision=action.value, note=note)
        )
    if action in (Action.SUBMIT, Action.RESUBMIT):  # tiết có sẵn để tổ trưởng chuẩn bị phương án trước duyệt
        periods.generate_for_case(session, case)
    if action in (Action.REQUEST_CHANGES, Action.REJECT, Action.CANCEL):  # ca chưa duyệt khép lại hoặc về người tạo
        discarded = periods.discard_for_case(session, case)
        if discarded:
            detail["discarded_periods"] = discarded
    if package is not None:  # cùng giao dịch: chốt gói phương án, tiết bị giữ chờ tổ trưởng
        detail.update(_apply_package(session, package))
    if action is Action.APPROVE_CANCEL:  # ca thành cancelled: giải phóng người thay đang được bố trí
        released = substitutes.release_active(session, case)
        if released:
            detail["released"] = released

    record_audit(
        session,
        tenant_id=user.tenant_id,
        case_id=case.id,
        actor_id=user.id,
        action=f"case.{action.value}",
        tool_result=detail,
        pack_version=cfg.pack_version,
    )
    session.flush()
    return case


def submit(
    session: Session, user: CurrentUser, case_id: str, version: int, config: ApprovalConfig | None = None
) -> Case:
    return _transition(session, user, case_id, version, Action.SUBMIT, config)


@dataclass(frozen=True)
class HoldRef:
    """Một tiết ngoại lệ được giữ lại khi duyệt một phần, nhận diện theo ngày và số tiết (tiết sinh ra lúc duyệt)."""

    date: date
    period: int


_DECIDED_LABELS = {
    "approve": "duyệt",
    "reject": "từ chối",
    "request_changes": "yêu cầu sửa",
    "return": "trả lại cho tổ trưởng",
    "approve_cancel": "đồng ý hủy nghỉ",
    "deny_cancel": "không đồng ý hủy nghỉ",
}


# Các hành động đưa ca VÀO hoặc RA khỏi chỗ chờ quyết định; bước mới nhất trong nhóm cho biết vì sao ca không còn chờ
_DECISION_FLOW = {f"case.{a}" for a in ("submit", "resubmit", "approve", "reject", "request_changes", "return", "cancel")}
_CANCEL_FLOW = {f"case.{a}" for a in ("request_cancel", "approve_cancel", "deny_cancel", "cancel")}


def _local_day(at: datetime) -> date:
    return (at if at.tzinfo else at.replace(tzinfo=UTC)).astimezone(clock.VN_TZ).date()


def _raise_if_decided_by_other(session: Session, case: Case, action: Action) -> None:
    """Ban Giám hiệu: ai quyết định trước thì người kia bị khóa. Ca không còn chờ quyết định (chờ duyệt, hoặc có yêu
    cầu xin hủy đang chờ) thì trả 409 nêu lý do THẬT: tìm bước mới nhất đưa ca vào/ra khỏi chỗ chờ (nhật ký); chỉ khi bước
    đó là một quyết định của Ban Giám hiệu mới nêu tên người quyết định, còn giáo viên rút đơn thì nói rút đơn. Quyết định
    của vòng trước (trước lần gửi lại) không bao giờ bị nêu."""
    decision = action in DECISION_ACTIONS
    pending = case.state == AWAITING_APPROVAL if decision else case.cancel_requested_at is not None
    if pending:
        return
    last = session.scalars(
        select(AuditLog)
        .where(
            AuditLog.tenant_id == case.tenant_id,
            AuditLog.case_id == case.id,
            AuditLog.action.in_(_DECISION_FLOW if decision else _CANCEL_FLOW),
        )
        .order_by(AuditLog.id.desc())
    ).first()
    if last is None:
        return
    kind = last.action.removeprefix("case.")
    if kind == "cancel":
        raise InvalidTransition("Giáo viên đã rút đơn này; bạn không cần xử lý nữa")
    if kind not in _DECIDED_LABELS:
        return  # bước cuối không phải quyết định (vd vừa gửi): để engine báo lỗi trạng thái
    who = session.get(User, last.actor_id) if last.actor_id else None
    name = who.name if who else (last.actor_id or "Một người")
    raise InvalidTransition(
        f"{name} đã {_DECIDED_LABELS[kind]} đơn này lúc {fmt_date(_local_day(last.at))}; "
        "bạn không cần xử lý nữa"
    )


def _held_periods(rows: list[CasePeriod], hold: list[HoldRef], hold_ids: list[str]) -> set[str]:
    """Id các tiết ngoại lệ giữ lại (theo ngày + số tiết, hoặc theo id tiết). Tiết không thuộc ca hoặc bị lặp thì 400."""
    keys = [(h.date, h.period) for h in hold]
    by_key = {(p.date, p.period): p for p in rows if p.period is not None}
    if len(set(keys)) != len(keys) or not set(keys) <= set(by_key):
        raise ValidationFailed("Có tiết giữ lại không thuộc đơn này hoặc bị lặp", fields=["hold"])
    by_id = {p.id: p for p in rows}
    if len(set(hold_ids)) != len(hold_ids) or not set(hold_ids) <= set(by_id):
        raise ValidationFailed("Có tiết giữ lại không thuộc đơn này hoặc bị lặp", fields=["hold_period_ids"])
    held = {by_key[k].id for k in keys} | set(hold_ids)
    if held and held == set(by_id):
        raise ValidationFailed(
            "Giữ lại mọi tiết thì không còn gì để duyệt; hãy trả lại cho tổ trưởng", fields=["hold", "hold_period_ids"]
        )
    return held


@dataclass
class _Package:
    """Gói phương án chốt lúc duyệt (tính TRƯỚC khi ghi trạng thái ca, để trạng thái ca tổng hợp đúng từ các tiết)."""

    rows: list[CasePeriod]
    held: set[str]
    activate: list[tuple[CasePeriod, SubstituteProposal]]  # tiết không bị giữ, có phương án hợp lệ: thành assigned
    skipped: list[dict[str, Any]]  # phương án không còn dùng được (trùng lịch phát sinh sau): tiết để open cho tổ trưởng
    case_state: str


def _approval_package(session: Session, case: Case, hold: list[HoldRef], hold_ids: list[str]) -> _Package:
    rows = periods.generate_for_case(session, case)  # đơn gửi trước khi có bước sinh tiết lúc gửi
    held = _held_periods(rows, hold, hold_ids)
    plan = substitutes.planned_proposals(session, case)
    activate: list[tuple[CasePeriod, SubstituteProposal]] = []
    skipped: list[dict[str, Any]] = []
    booked: set[tuple[str, date, int]] = set()
    for p in rows:
        prop = plan.get(p.id)
        if p.id in held or prop is None:
            continue
        clash = periods.find_conflict(session, p, prop.teacher_id)
        key = (prop.teacher_id, p.date, p.period) if p.period is not None else None
        if clash is None and key is not None and key in booked:
            clash = "được bố trí hai tiết cùng lúc"
        if clash:
            skipped.append({"period_id": p.id, "teacher_id": prop.teacher_id, "conflict": clash})
            continue
        if key is not None:
            booked.add(key)
        activate.append((p, prop))
    chosen = {p.id for p, _ in activate}
    state = pf.derive_case_state(pf.ASSIGNED if p.id in chosen else p.status for p in rows)
    return _Package(rows, held, activate, skipped, state)


def _apply_package(session: Session, pkg: _Package) -> dict[str, Any]:
    """Ghi gói đã chốt: phương án của tiết không bị giữ thành phân công (`assigned`, người thay thấy việc); tiết bị giữ
    đánh dấu `held`, phương án của nó vẫn `planned` (người được dự kiến KHÔNG được báo). Phương án không còn dùng được
    (trùng lịch phát sinh sau khi chuẩn bị) bị bỏ: tiết open, chưa có ai, là việc của tổ trưởng; lý do ở `plan_conflicts`."""
    teacher = {p.id: prop.teacher_id for p, prop in pkg.activate}
    for p, prop in pkg.activate:
        prop.status = substitutes.ASSIGNED
        prop.respond_by = substitutes.respond_deadline(p)  # phương án chuẩn bị trước duyệt: hạn từ chối tính từ lúc duyệt
        periods.set_status(session, p, pf.OPEN, pf.ASSIGNED)
    for p in pkg.rows:
        if p.id in pkg.held:
            p.held = True
    for item in pkg.skipped:  # phương án không dùng được: bỏ, để thẻ tổ trưởng không còn "Dự kiến" (tiết cần người)
        substitutes.release_planned(session, next(p for p in pkg.rows if p.id == item["period_id"]))
    session.flush()
    entries = []
    for p in pkg.rows:
        entry: dict[str, Any] = {"period_id": p.id, "from": pf.OPEN, "to": p.status}
        if p.id in teacher:
            entry["teacher_id"] = teacher[p.id]
        if p.id in pkg.held:
            entry["held"] = True
        entries.append(entry)
    out: dict[str, Any] = {"periods": entries}
    if pkg.held:
        out["partial"] = True
    if pkg.skipped:
        out["plan_conflicts"] = pkg.skipped
    return out


def decide(
    session: Session,
    user: CurrentUser,
    case_id: str,
    *,
    action: str,
    version: int,
    note: str | None = None,
    hold: list[HoldRef] | None = None,
    hold_period_ids: list[str] | None = None,
    partial: bool = False,
    config: ApprovalConfig | None = None,
) -> Case:
    """Duyệt (một bước, Ban Giám hiệu): approve (cả gói, hoặc một phần khi có `hold`/`hold_period_ids`: tiết ngoại lệ
    giữ lại cho tổ trưởng), reject, request_changes, hoặc return (trả gói cho tổ trưởng, bắt buộc lý do). `partial`:
    yêu cầu từ nút duyệt một phần, phải có tiết giữ lại. Người đến sau người đã quyết định nhận 409 kèm tên người đó."""
    try:
        act = Action(action)
    except ValueError:
        act = None
    if act not in DECISION_ACTIONS:
        raise ValidationFailed("action phải là approve, reject, request_changes hoặc return", fields=["action"])
    note = (note or "").strip() or None
    if act is Action.REQUEST_CHANGES and not note:
        raise ValidationFailed("Yêu cầu sửa phải kèm ghi chú cho giáo viên", fields=["note"])
    if act is Action.RETURN and not note:
        raise ValidationFailed("Trả lại phải kèm lý do cho tổ trưởng", fields=["note"])
    if (hold or hold_period_ids or partial) and act is not Action.APPROVE:
        raise ValidationFailed("Chỉ giữ lại tiết khi duyệt (duyệt một phần)", fields=["hold"])
    if partial and not (hold or hold_period_ids):  # nút "duyệt một phần" mà không chọn tiết: không ngầm duyệt cả gói
        raise ValidationFailed("Duyệt một phần phải chọn ít nhất một tiết giữ lại", fields=["hold_period_ids"])
    return _transition(
        session, user, case_id, version, act, config, note=note, hold=hold, hold_period_ids=hold_period_ids
    )


def resubmit(
    session: Session,
    user: CurrentUser,
    case_id: str,
    version: int,
    note: str | None = None,
    config: ApprovalConfig | None = None,
) -> Case:
    """Tổ trưởng gửi lại gói đã bị Ban Giám hiệu trả lại; ca về chờ duyệt."""
    return _transition(session, user, case_id, version, Action.RESUBMIT, config, note=(note or "").strip() or None)


def cancel(
    session: Session, user: CurrentUser, case_id: str, version: int, config: ApprovalConfig | None = None
) -> Case:
    """Rút đơn (chưa duyệt): người tạo, khi đơn còn nháp, chờ duyệt, bị yêu cầu sửa hoặc đang bị trả lại."""
    return _transition(session, user, case_id, version, Action.CANCEL, config)


def request_cancel(
    session: Session,
    user: CurrentUser,
    case_id: str,
    version: int,
    reason: str,
    config: ApprovalConfig | None = None,
) -> Case:
    """Xin hủy nghỉ khi đơn đã duyệt (bắt buộc lý do); chờ Ban Giám hiệu đồng ý."""
    reason = (reason or "").strip()
    if not reason:
        raise ValidationFailed("Xin hủy nghỉ phải kèm lý do", fields=["reason"])
    return _transition(session, user, case_id, version, Action.REQUEST_CANCEL, config, note=reason)


def decide_cancel(
    session: Session,
    user: CurrentUser,
    case_id: str,
    *,
    action: str,
    version: int,
    note: str | None = None,
    config: ApprovalConfig | None = None,
) -> Case:
    """Ban Giám hiệu đồng ý (`approve`: ca -> cancelled, giải phóng người thay) hoặc không đồng ý (`reject`) xin hủy."""
    act = {"approve": Action.APPROVE_CANCEL, "reject": Action.DENY_CANCEL}.get(action)
    if act is None:
        raise ValidationFailed("action phải là approve hoặc reject", fields=["action"])
    return _transition(session, user, case_id, version, act, config, note=(note or "").strip() or None)


# ---------- sau duyệt: bố trí, xin miễn, dạy bù THEO TỪNG TIẾT ----------


@dataclass(frozen=True)
class Assignment:
    """Một mục của yêu cầu bố trí: có `teacher_id` thì bố trí người thay cho tiết, không có thì xếp tiết đó dạy bù."""

    period_id: str
    teacher_id: str | None = None
    makeup_date: date | None = None
    note: str | None = None


@dataclass
class _Step:
    period: CasePeriod
    transition: pf.PeriodTransition
    teacher_id: str | None = None  # người thay mới (bố trí hoặc đổi người)
    makeup_date: date | None = None
    note: str | None = None


def list_period_views(
    session: Session, user: CurrentUser, case_id: str, config: ApprovalConfig | None = None
) -> list[tuple[CasePeriod, SubstituteProposal | None]]:
    """Các tiết của ca (người xem được ca thì xem được) kèm bản ghi bố trí hiện tại của từng tiết."""
    case = get_case(session, user, case_id, config)
    return period_views(session, case)


def period_views(session: Session, case: Case) -> list[tuple[CasePeriod, SubstituteProposal | None]]:
    current = periods.current_proposals(session, case)
    return [(p, current.get(p.id)) for p in periods.list_periods(session, case)]


def is_substitute(user: User, cfg: ApprovalConfig) -> bool:
    """Có ít nhất một vai trò (chính hoặc phụ) thuộc `substitute_roles`."""
    return bool(set(user.all_roles) & set(cfg.substitute_roles))


def substitute_campus(session: Session, case: Case, cfg: ApprovalConfig) -> str | None:
    """Cơ sở dùng để lọc người dạy thay khi pack bật same_campus: cơ sở của đơn, đơn không có thì cơ sở hiện tại của
    người xin nghỉ. Cả hai đều trống thì None: không lọc, và thẻ phương án ghi cảnh báo (suggestions.CAMPUS_UNKNOWN)."""
    if not cfg.substitute_same_campus:
        return None
    if case.campus_id:
        return case.campus_id
    requester = session.get(User, case.requester_id)
    return requester.campus_id if requester else None


def _validate_teacher(
    session: Session,
    user: CurrentUser,
    case: Case,
    teacher_id: str,
    cfg: ApprovalConfig,
    *,
    field: str,
    current_ids: frozenset[str] = frozenset(),
) -> None:
    """Người dạy thay phải cùng tenant, đúng vai trò, không phải người xin nghỉ (và khác người hiện được bố trí)."""
    teacher = session.scalars(select(User).where(User.id == teacher_id, User.tenant_id == user.tenant_id)).first()
    if teacher is None or not is_substitute(teacher, cfg) or teacher.id == case.requester_id:
        raise ValidationFailed("Giáo viên không hợp lệ để dạy thay", fields=[field])
    campus = substitute_campus(session, case, cfg)
    if campus and teacher.campus_id != campus:
        raise ValidationFailed("Người dạy thay phải cùng cơ sở với đơn nghỉ", fields=[field])
    if teacher.id in current_ids:
        raise ValidationFailed("Phải chọn một giáo viên khác với người hiện được bố trí", fields=[field])


def _off_top_picks(
    session: Session, case: Case, cfg: ApprovalConfig, steps: list[_Step], all_periods: list[CasePeriod]
) -> dict[str, str | None]:
    """{period_id: id người đứng đầu gợi ý} cho các tiết người điều phối chọn NGƯỜI KHÁC với gợi ý đứng đầu; giá trị None
    khi hệ thống đề xuất DẠY BÙ (không ai đủ điều kiện) mà người điều phối vẫn chọn một người.

    Gợi ý tính lại bằng đúng engine của thẻ phương án (src/services/suggestions.py) cho cùng nhóm tiết (cùng trạng thái
    cũ). Tiết chưa gợi ý được (vd tiết đại diện không có thời khóa biểu) hoặc pack không có khối `substitute` thì không bị
    coi là chọn lệch."""
    chosen = [st for st in steps if st.teacher_id]
    if not chosen:
        return {}
    from src.packs import get_pack
    from src.services import suggestions

    pack = get_pack()
    if pack.substitute is None:
        return {}
    targets = [p for p in all_periods if p.status == chosen[0].transition.from_status]
    plan = suggestions.suggest_for_periods(session, case, targets, cfg, pack)
    out: dict[str, str | None] = {}
    for st in chosen:
        top = plan.suggestions.get(st.period.id)
        if top is None:
            continue
        if top.teacher is not None and top.teacher.id != st.teacher_id:
            out[st.period.id] = top.teacher.id
        elif top.teacher is None and top.makeup_date is not None:
            out[st.period.id] = None  # hệ thống đề xuất dạy bù, người điều phối chọn người thay
    return out


def exemptions_used(session: Session, case: Case, user_id: str) -> int:
    """Số lần `user_id` đã xin miễn trong ca (mỗi yêu cầu xin miễn tính MỘT lần dù gồm nhiều tiết). Đếm từ audit
    (`case.request_exemption` ghi đúng một dòng mỗi yêu cầu, không sửa không xóa), nên `keep` không làm lượt được hoàn."""
    return (
        session.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(
                AuditLog.tenant_id == case.tenant_id,
                AuditLog.case_id == case.id,
                AuditLog.action == f"case.{Action.REQUEST_EXEMPTION.value}",
                AuditLog.actor_id == user_id,
            )
        )
        or 0
    )


def exemptions_left(session: Session, case: Case, user_id: str, cfg: ApprovalConfig) -> int | None:
    """Số lần xin miễn còn lại của `user_id` trong ca; None nếu cấu hình không giới hạn."""
    if cfg.max_exemption_requests is None:
        return None
    return max(cfg.max_exemption_requests - exemptions_used(session, case, user_id), 0)


def _period_action(
    session: Session,
    user: CurrentUser,
    case_id: str,
    version: int,
    action: Action,
    config: ApprovalConfig | None,
    *,
    period_ids: list[str] | None = None,
    assignments: list[Assignment] | None = None,
    teacher_id: str | None = None,
    option: str | None = None,
    reason: str | None = None,
    note: str | None = None,
    makeup_date: date | None = None,
) -> Case:
    """Chạy một hành động sau duyệt trên một hay nhiều tiết, nguyên tử: một tiết sai là cả yêu cầu thất bại.

    Thứ tự lỗi: version (409) -> ca chưa ở trạng thái sau duyệt (409) -> trạng thái tiết (409) -> sai người (403) ->
    dữ liệu bố trí không hợp lệ (400). Sau đó đổi trạng thái ca (khóa version) rồi trạng thái từng tiết (khóa theo
    trạng thái cũ), ghi bản ghi bố trí và MỘT dòng audit cấp ca có danh sách `periods`.
    """
    cfg = _cfg(config)
    case = get_case_for_action(session, user, case_id, cfg)
    check_version(case.version, version)
    facts = _facts(session, case, cfg)
    pf.check_case_state(facts, action)
    actor = _actor(session, user, cfg)
    all_periods = periods.list_periods(session, case)
    by_id = {p.id: p for p in all_periods}
    current = periods.current_proposals(session, case)

    def holder(p: CasePeriod) -> str | None:
        prop = current.get(p.id)
        return prop.teacher_id if prop and prop.status in substitutes.ACTIVE_STATUSES else None

    today = clock.today()

    def run(p: CasePeriod, act: Action) -> pf.PeriodTransition:
        pfacts = pf.PeriodFacts(p.status, holder(p), p.date, periods.period_label(p))
        return pf.apply_period_action(facts, pfacts, act, actor, cfg, option=option, today=today)

    def explicit(ids: list[str], field: str) -> list[CasePeriod]:
        if len(set(ids)) != len(ids) or not set(ids) <= set(by_id):
            raise ValidationFailed("Có tiết không thuộc ca này hoặc bị lặp", fields=[field])
        return [by_id[i] for i in ids]

    def choose(act: Action) -> list[tuple[CasePeriod, pf.PeriodTransition]]:
        """period_ids rõ ràng: mọi tiết phải hợp lệ. Bỏ trống: mọi tiết hợp lệ của người gọi."""
        if period_ids:
            return [(p, run(p, act)) for p in explicit(period_ids, "period_ids")]
        candidates = [p for p in all_periods if p.status in pf.APPLICABLE_STATUSES[act]]
        if not candidates:
            raise InvalidTransition(
                f"Không có tiết nào ở trạng thái {sorted(pf.APPLICABLE_STATUSES[act])} để '{act.value}'"
            )
        ok: list[tuple[CasePeriod, pf.PeriodTransition]] = []
        denied: Forbidden | None = None
        too_early: InvalidTransition | None = None
        for p in candidates:
            try:
                ok.append((p, run(p, act)))
            except Forbidden as exc:
                denied = denied or exc
            except InvalidTransition as exc:  # tiết đúng trạng thái nhưng chưa tới ngày báo hoàn thành
                too_early = too_early or exc
        if not ok:
            raise denied or too_early  # type: ignore[misc]  # có ứng viên mà không tiết nào qua nên chắc chắn có lỗi
        return ok

    steps: list[_Step] = []
    field = "teacher_id"
    if action is Action.ASSIGN and assignments is not None:
        field = "assignments"
        if not assignments:
            raise ValidationFailed("assignments không được rỗng", fields=["assignments"])
        explicit([a.period_id for a in assignments], "assignments")  # thuộc ca và không lặp
        for a in assignments:
            if a.teacher_id and a.makeup_date:
                raise ValidationFailed(
                    "makeup_date chỉ dùng khi xếp dạy bù (không có teacher_id)", fields=["assignments"]
                )
            p = by_id[a.period_id]
            steps.append(
                _Step(
                    p,
                    run(p, Action.ASSIGN if a.teacher_id else Action.SCHEDULE_MAKEUP),
                    a.teacher_id,
                    a.makeup_date,
                    a.note,
                )
            )
    elif action in (Action.ASSIGN, Action.SCHEDULE_MAKEUP):
        for p, t in choose(action):
            steps.append(_Step(p, t, teacher_id if action is Action.ASSIGN else None, makeup_date, note))
    elif action is Action.RESOLVE_EXEMPTION:
        for p, t in choose(action):
            new_teacher = teacher_id if option == "replace" else None
            steps.append(_Step(p, t, new_teacher, makeup_date if option == "makeup" else None, note))
    else:
        steps = [_Step(p, t) for p, t in choose(action)]

    if action is Action.REQUEST_EXEMPTION:  # còn hạn trả lời phân công: từ chối, không tốn lượt xin miễn
        from src.services import cover

        now = clock.now()
        for st in steps:
            prop = current.get(st.period.id)
            if prop is not None and cover.reply_open(prop, now):
                raise InvalidTransition(
                    f"{periods.period_label(st.period)}: còn trong hạn trả lời phân công, hãy dùng từ chối kèm lý do"
                )
    if action is Action.REQUEST_EXEMPTION and cfg.max_exemption_requests is not None:
        used = exemptions_used(session, case, user.id)
        if used >= cfg.max_exemption_requests:
            raise InvalidTransition(
                f"Bạn đã xin miễn {used}/{cfg.max_exemption_requests} lần trong ca này, không xin thêm được; "
                "liên hệ người điều phối"
            )

    if action is Action.REPORT_DONE:  # xác nhận dạy bù cần ngày dạy bù, không sớm hơn ngày của tiết gốc
        for st in steps:
            if st.transition.from_status != pf.MAKEUP:
                continue
            chosen = makeup_date or st.period.makeup_date
            if chosen is None:
                raise ValidationFailed(
                    f"Xác nhận dạy bù {periods.period_label(st.period)} phải có makeup_date (ngày đã dạy bù)",
                    fields=["makeup_date"],
                )
            if chosen < st.period.date:
                raise ValidationFailed(
                    f"makeup_date {chosen.isoformat()} sớm hơn ngày của {periods.period_label(st.period)} "
                    f"({st.period.date.isoformat()})",
                    fields=["makeup_date"],
                )
            st.makeup_date = chosen

    # Kiểm tra người thay (sau engine để người sai quyền nhận 403 trước): hợp lệ, không trùng lịch, không đang nghỉ
    booked: set[tuple[str, date, int]] = set()
    for st in steps:
        if not st.teacher_id:
            continue
        old = holder(st.period)
        _validate_teacher(
            session, user, case, st.teacher_id, cfg, field=field, current_ids=frozenset([old] if old else [])
        )
        clash = periods.find_conflict(session, st.period, st.teacher_id)
        if st.period.period is not None:
            key = (st.teacher_id, st.period.date, st.period.period)
            if clash is None and key in booked:
                clash = f"được bố trí hai tiết cùng lúc (tiết {key[2]} ngày {key[1].isoformat()})"
            booked.add(key)
        if clash:
            raise ValidationFailed(
                f"Giáo viên {st.teacher_id} không dạy thay được: {clash}",
                fields=["assignments"] if action is Action.ASSIGN else ["teacher_id"],
            )

    for st in steps:
        st.note = (st.note or "").strip() or None  # khoảng trắng coi như thiếu lý do
    off_top: dict[str, str | None] = {}
    if action in (Action.ASSIGN, Action.RESOLVE_EXEMPTION):
        off_top = _off_top_picks(session, case, cfg, steps, all_periods)
        missing = [st for st in steps if st.period.id in off_top and not st.note]
        if missing:
            names = ", ".join(
                (f"tiết {st.period.period} " if st.period.period is not None else "") + f"ngày {fmt_date(st.period.date)}"
                for st in missing[:5]
            )
            raise ValidationFailed(
                f"Bạn chọn người khác với gợi ý đứng đầu cho {names}: hãy ghi lý do chọn lệch để lưu vào nhật ký",
                fields=["assignments"] if assignments is not None else ["note"],
            )

    from_state = case.state
    new_status = {p.id: p.status for p in all_periods}
    for st in steps:
        new_status[st.period.id] = st.transition.to_status
    _cas_update(session, case, version, state=pf.derive_case_state(new_status.values()))

    entries: list[dict[str, Any]] = []
    released_all: list[str] = []
    proposals: list[SubstituteProposal] = []
    for st in steps:
        p, t = st.period, st.transition
        teacher = holder(p)
        if t.to_status == pf.ASSIGNED and st.teacher_id:  # bố trí mới hoặc đổi người
            proposal, released = substitutes.create_proposal(session, case, p, teacher_id=st.teacher_id, reason=st.note)
            proposals.append(proposal)
            released_all += released
            periods.set_status(session, p, t.from_status, t.to_status, held=False)  # tổ trưởng chốt tiết ngoại lệ
            teacher = st.teacher_id
        elif t.to_status == pf.MAKEUP:  # xếp dạy bù: tiết open, hoặc xin miễn được xử lý bằng dạy bù
            active = substitutes.active_proposal(session, p) if t.from_status == pf.EXEMPTION_REQUESTED_PERIOD else None
            if active is not None:
                active.status = substitutes.RELEASED
            if t.from_status == pf.OPEN:  # tiết bị giữ lại chốt bằng dạy bù: bỏ phương án dự kiến
                substitutes.release_planned(session, p)
            periods.set_status(session, p, t.from_status, t.to_status, makeup_date=st.makeup_date, held=False)
            teacher = None
        elif t.action is Action.REQUEST_EXEMPTION:
            active = substitutes.active_proposal(session, p)
            if active is not None:
                active.status = substitutes.EXEMPTION_REQUESTED
                active.exemption_reason = reason
            periods.set_status(session, p, t.from_status, t.to_status)
        elif t.action is Action.RESOLVE_EXEMPTION:  # keep: giữ phân công, bản ghi trở lại trạng thái bình thường
            active = substitutes.active_proposal(session, p)
            if active is not None:
                active.status = substitutes.ASSIGNED
                active.exemption_reason = None  # lý do cũ còn trong audit
                active.respond_by = None  # tổ trưởng đã quyết định giữ: hết hạn từ chối (người thay không tự xác nhận)
            periods.set_status(session, p, t.from_status, t.to_status)
        else:  # REPORT_DONE: người thay báo xong (bản ghi thành done) hoặc người điều phối xác nhận đã dạy bù
            active = substitutes.active_proposal(session, p) if t.from_status == pf.ASSIGNED else None
            if active is not None:
                active.status = substitutes.DONE
            confirmed = {"makeup_date": st.makeup_date} if t.from_status == pf.MAKEUP else {}
            periods.set_status(session, p, t.from_status, t.to_status, **confirmed)
        entry: dict[str, Any] = {"period_id": p.id, "from": t.from_status, "to": t.to_status}
        if teacher:
            entry["teacher_id"] = teacher
        if st.teacher_id and st.note:
            entry["reason"] = st.note  # lý do người điều phối ghi khi chọn người (bắt buộc nếu lệch gợi ý)
        if p.id in off_top:  # gợi ý đứng đầu lúc bố trí (hoặc đề xuất dạy bù), để giải trình về sau
            if off_top[p.id]:
                entry["suggested_teacher_id"] = off_top[p.id]
            else:
                entry["suggested_makeup"] = True
        if p.makeup_date and (p.status == pf.MAKEUP or t.from_status == pf.MAKEUP):
            entry["makeup_date"] = p.makeup_date.isoformat()
        entries.append(entry)

    detail: dict[str, Any] = {"from": from_state, "to": case.state, "version": case.version, "periods": entries}
    if note:
        detail["note"] = note
    if option:
        detail["option"] = option
    if reason:
        detail["reason"] = reason
    teachers = {e["teacher_id"] for e in entries if "teacher_id" in e}
    if len(teachers) == 1:
        detail["teacher_id"] = next(iter(teachers))
    if released_all:
        detail["released"] = released_all
    if len(proposals) == 1:
        detail.update(proposal_id=proposals[0].id, rank=proposals[0].rank)
    makeup_dates = {e["makeup_date"] for e in entries if "makeup_date" in e}
    if len(makeup_dates) == 1:
        detail["makeup_date"] = next(iter(makeup_dates))

    audit_action = action
    if action is Action.ASSIGN and all(st.transition.action is Action.SCHEDULE_MAKEUP for st in steps):
        audit_action = Action.SCHEDULE_MAKEUP  # yêu cầu bố trí chỉ gồm tiết xếp dạy bù
    record_audit(
        session,
        tenant_id=user.tenant_id,
        case_id=case.id,
        actor_id=user.id,
        action=f"case.{audit_action.value}",
        tool_result=detail,
        pack_version=cfg.pack_version,
    )
    session.flush()
    return case


def assign_substitute(
    session: Session,
    user: CurrentUser,
    case_id: str,
    *,
    version: int,
    teacher_id: str | None = None,
    assignments: list[Assignment] | None = None,
    note: str | None = None,
    config: ApprovalConfig | None = None,
) -> Case:
    """Bố trí theo từng tiết (`assignments`: mỗi tiết một người thay hoặc xếp dạy bù; bố trí một phần được) hoặc dạng
    cũ (`teacher_id`: một người cho mọi tiết đang open). Tiết phải đang open.

    Chọn NGƯỜI KHÁC người đứng đầu gợi ý (hoặc chọn người thay khi hệ thống đề xuất dạy bù) thì bắt buộc có lý do: `note` của mục (dạng mới) hoặc `note` chung (dạng cũ);
    thiếu thì 400. Lý do lưu ở `SubstituteProposal.reason` và nhật ký."""
    if assignments is not None and teacher_id:
        raise ValidationFailed("Chỉ dùng một trong teacher_id hoặc assignments", fields=["teacher_id", "assignments"])
    if assignments is None and not teacher_id:
        raise ValidationFailed("Thiếu teacher_id (hoặc assignments)", fields=["teacher_id"])
    return _period_action(
        session, user, case_id, version, Action.ASSIGN, config, teacher_id=teacher_id, assignments=assignments,
        note=(note or "").strip() or None,
    )


def report_done(
    session: Session,
    user: CurrentUser,
    case_id: str,
    *,
    version: int,
    period_ids: list[str] | None = None,
    makeup_date: date | None = None,
    config: ApprovalConfig | None = None,
) -> Case:
    """Người thay báo xong các tiết được bố trí cho mình (chỉ tiết có ngày <= hôm nay giờ Việt Nam), hoặc người điều phối
    xác nhận các tiết đã dạy bù (bắt buộc có `makeup_date`, gửi kèm hoặc có sẵn, không sớm hơn ngày của tiết gốc).
    Bỏ trống `period_ids` = mọi tiết hợp lệ của người gọi. Mọi tiết done thì ca completed."""
    return _period_action(
        session, user, case_id, version, Action.REPORT_DONE, config, period_ids=period_ids, makeup_date=makeup_date
    )


def request_exemption(
    session: Session,
    user: CurrentUser,
    case_id: str,
    *,
    reason: str,
    version: int,
    period_ids: list[str] | None = None,
    config: ApprovalConfig | None = None,
) -> Case:
    """Người thay gửi lý do chính đáng để xin miễn hoặc đổi các tiết được bố trí cho mình."""
    reason = (reason or "").strip()
    if not reason:
        raise ValidationFailed("Xin miễn phải kèm lý do", fields=["reason"])
    return _period_action(
        session, user, case_id, version, Action.REQUEST_EXEMPTION, config, period_ids=period_ids, reason=reason
    )


def resolve_exemption(
    session: Session,
    user: CurrentUser,
    case_id: str,
    *,
    option: str,
    version: int,
    teacher_id: str | None = None,
    note: str | None = None,
    makeup_date: date | None = None,
    period_ids: list[str] | None = None,
    config: ApprovalConfig | None = None,
) -> Case:
    """Xử lý xin miễn các tiết đang chờ: keep (giữ phân công), replace (chọn giáo viên khác) hoặc makeup (dạy bù)."""
    if option not in EXEMPTION_OPTIONS:
        raise ValidationFailed(f"option phải là một trong {list(EXEMPTION_OPTIONS)}", fields=["option"])
    if option == "replace" and not teacher_id:
        raise ValidationFailed("Đổi người phải nêu teacher_id của giáo viên thay thế", fields=["teacher_id"])
    note = (note or "").strip() or None
    return _period_action(
        session,
        user,
        case_id,
        version,
        Action.RESOLVE_EXEMPTION,
        config,
        period_ids=period_ids,
        option=option,
        teacher_id=teacher_id,
        note=note,
        makeup_date=makeup_date,
    )


def schedule_makeup(
    session: Session,
    user: CurrentUser,
    case_id: str,
    *,
    version: int,
    note: str | None = None,
    makeup_date: date | None = None,
    config: ApprovalConfig | None = None,
) -> Case:
    """Chuyển mọi tiết đang open sang dạy bù (không tìm được người thay)."""
    note = (note or "").strip() or None
    return _period_action(
        session, user, case_id, version, Action.SCHEDULE_MAKEUP, config, note=note, makeup_date=makeup_date
    )


# ---------- trước duyệt: tổ trưởng chuẩn bị gói phương án ----------

PLAN_STATES = frozenset({AWAITING_APPROVAL, RETURNED})


def sees_plan(session: Session, user: CurrentUser, case: Case, config: ApprovalConfig | None = None) -> bool:
    """Người xem được phương án dự kiến (`planned`) và tiết bị giữ: Ban Giám hiệu, quản trị, tổ trưởng cùng tổ. Người xin
    nghỉ và người thay KHÔNG thấy (chưa được báo; người xin nghỉ chỉ thấy "đang bố trí")."""
    cfg = _cfg(config)
    if user.id == case.requester_id:
        return False
    if user.role in cfg.deciding_roles or user.role in EXTRA_VIEW_ALL_ROLES:
        return True
    if cfg.coordinator_scope(user.role) == "department" and user.department is not None:
        requester = session.get(User, case.requester_id)
        return requester is not None and requester.department == user.department
    return False


def plan(
    session: Session,
    user: CurrentUser,
    case_id: str,
    *,
    version: int,
    assignments: list[Assignment] | None = None,
    teacher_id: str | None = None,
    period_ids: list[str] | None = None,
    note: str | None = None,
    config: ApprovalConfig | None = None,
) -> Case:
    """Tổ trưởng (người điều phối) chuẩn bị phương án cho từng tiết khi đơn đang chờ duyệt hoặc bị trả lại.

    `assignments`: mỗi mục một tiết, có `teacher_id` thì ghi người dự kiến, không có thì bỏ phương án của tiết đó. Hoặc
    `teacher_id` + `period_ids` (bỏ trống = mọi tiết chưa có phương án): một người cho các tiết đó. Phương án là bản ghi
    `planned`: người được chọn CHƯA được báo, chỉ thành phân công khi Ban Giám hiệu duyệt (tiết bị giữ lại thì không).
    Dạy bù chốt sau duyệt. Quy tắc như bố trí: người hợp lệ, không trùng lịch, chọn lệch gợi ý đứng đầu phải có lý do."""
    cfg = _cfg(config)
    if assignments is not None and teacher_id:
        raise ValidationFailed("Chỉ dùng một trong teacher_id hoặc assignments", fields=["teacher_id", "assignments"])
    if assignments is None and not teacher_id:
        raise ValidationFailed("Thiếu teacher_id (hoặc assignments)", fields=["teacher_id"])
    case = get_case_for_action(session, user, case_id, cfg)
    check_version(case.version, version)
    if case.state not in PLAN_STATES:
        raise InvalidTransition(
            f"Chỉ chuẩn bị phương án khi đơn đang chờ duyệt hoặc bị trả lại, đơn đang ở '{case.state}'; sau duyệt hãy "
            "bố trí người dạy thay"
        )
    fsm_coordinator_authority(_facts(session, case, cfg), _actor(session, user, cfg), cfg)
    rows = periods.generate_for_case(session, case)
    by_id = {p.id: p for p in rows}
    planned_now = substitutes.planned_proposals(session, case)
    note = (note or "").strip() or None

    field = "assignments" if assignments is not None else "period_ids"
    if assignments is not None:
        if not assignments:
            raise ValidationFailed("assignments không được rỗng", fields=["assignments"])
        items = assignments
    else:
        ids = period_ids or [p.id for p in rows if p.id not in planned_now]
        if not ids:
            raise InvalidTransition("Mọi tiết đã có phương án; chọn tiết cụ thể để đổi người")
        items = [Assignment(i, teacher_id, None, note) for i in ids]
    keys = [a.period_id for a in items]
    if len(set(keys)) != len(keys) or not set(keys) <= set(by_id):
        raise ValidationFailed("Có tiết không thuộc ca này hoặc bị lặp", fields=[field])
    if any(a.makeup_date for a in items):
        raise ValidationFailed("Dạy bù được chốt sau khi Ban Giám hiệu duyệt", fields=[field])

    steps = [
        _Step(
            by_id[a.period_id],
            pf.PeriodTransition(Action.ASSIGN, pf.OPEN, pf.ASSIGNED, user.id),
            a.teacher_id,
            note=(a.note or "").strip() or None,
        )
        for a in items
    ]
    booked: set[tuple[str, date, int]] = set()
    for st in steps:
        if not st.teacher_id:
            continue
        _validate_teacher(session, user, case, st.teacher_id, cfg, field=field)
        clash = periods.find_conflict(session, st.period, st.teacher_id)
        if st.period.period is not None:
            key = (st.teacher_id, st.period.date, st.period.period)
            if clash is None and key in booked:
                clash = f"được dự kiến hai tiết cùng lúc (tiết {key[2]} ngày {key[1].isoformat()})"
            booked.add(key)
        if clash:
            raise ValidationFailed(f"Giáo viên {st.teacher_id} không dạy thay được: {clash}", fields=[field])
    off_top = _off_top_picks(session, case, cfg, steps, rows)
    if any(st.period.id in off_top and not st.note for st in steps):
        raise ValidationFailed(
            "Bạn chọn người khác với gợi ý đứng đầu: hãy ghi lý do chọn lệch để lưu vào nhật ký",
            fields=[field] if assignments is not None else ["note"],
        )

    _cas_update(session, case, version)  # trạng thái giữ nguyên; khóa version để hai người không ghi đè nhau
    entries: list[dict[str, Any]] = []
    for st in steps:
        p = st.period
        entry: dict[str, Any] = {"period_id": p.id}
        if st.teacher_id:
            substitutes.create_proposal(
                session, case, p, teacher_id=st.teacher_id, reason=st.note, status=substitutes.PLANNED
            )
            entry["teacher_id"] = st.teacher_id
            if st.note:
                entry["reason"] = st.note
            if off_top.get(p.id):
                entry["suggested_teacher_id"] = off_top[p.id]
        else:
            substitutes.release_planned(session, p)
            entry["cleared"] = True
        entries.append(entry)
    record_audit(
        session,
        tenant_id=user.tenant_id,
        case_id=case.id,
        actor_id=user.id,
        action="case.plan",
        tool_result={"state": case.state, "version": case.version, "periods": entries},
        pack_version=cfg.pack_version,
    )
    session.flush()
    return case
