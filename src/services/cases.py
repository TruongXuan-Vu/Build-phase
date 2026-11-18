"""Nghiệp vụ ca nghỉ (Quy trình v2): tạo, sửa, gửi duyệt, duyệt, bố trí người thay, xin miễn, dạy bù, hủy.

Mỗi hàm ghi: tìm ca trong phạm vi được xem (lọc tenant) -> kiểm tra `version` -> gọi engine (src/core/fsm.py)
-> cập nhật có điều kiện theo version -> ghi ApprovalStep/SubstituteProposal (nếu có) và AuditLog.
Tất cả trong MỘT giao dịch do tầng gọi commit (hàm ở đây chỉ flush), nên lỗi giữa chừng
rollback cả ca lẫn audit. Khi một hành động được thực hiện theo ủy quyền, audit ghi `acting_for` (hiệu trưởng).
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from sqlalchemy import Select, or_, select, update
from sqlalchemy.orm import Session

from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser, tenant_select
from src.core.errors import Forbidden, InvalidTransition, NotFound, ValidationFailed, VersionConflict
from src.core.fsm import (
    APPROVAL_LEVEL,
    DECISION_ACTIONS,
    DRAFT,
    EDITABLE_STATES,
    EXEMPTION_OPTIONS,
    EXEMPTION_REQUESTED,
    SUBSTITUTE_ASSIGNED,
    Action,
    Actor,
    CaseFacts,
    Transition,
    apply_action,
)
from src.core.versioning import check_version
from src.core.workdays import working_days
from src.db.models import ApprovalStep, AuditLog, Case, SubstituteProposal, User
from src.services import delegations, substitutes
from src.services.audit import list_audit, record_audit

# Vai trò xem được mọi ca của trường ngoài approver_role (admin: dashboard). TẠM THỜI viết ở đây vì vai trò
# chưa chốt; chuyển vào pack khi chốt.
EXTRA_VIEW_ALL_ROLES = frozenset({"admin"})

EDITABLE_FIELDS = ("leave_type", "date_from", "date_to", "reason", "urgent")


def _cfg(config: ApprovalConfig | None) -> ApprovalConfig:
    return config or get_approval_config()


def case_working_days(case: Case) -> int:
    """Số ngày làm việc của đơn (chỉ để hiển thị; Quy trình v2 không định tuyến theo số ngày)."""
    return working_days(case.date_from, case.date_to)


# ---------- phạm vi xem ----------


def _scoped_cases(session: Session, user: CurrentUser, cfg: ApprovalConfig) -> Select:
    """Truy vấn ca mà người dùng được xem: luôn lọc tenant, rồi theo vai trò.

    - hiệu trưởng (approver_role) và admin: cả trường.
    - mọi người: đơn của mình, và ca có mình là người được bố trí dạy thay.
    - bgh (vai trò ủy quyền): thêm ca của các cơ sở đang được ủy quyền hiệu lực.
    - tổ trưởng (vai trò điều phối còn lại): thêm ca của người tạo cùng tổ (department).
    """
    q = tenant_select(Case, user)
    if user.role == cfg.approver_role or user.role in EXTRA_VIEW_ALL_ROLES:
        return q
    assigned_to_me = select(SubstituteProposal.case_id).where(
        SubstituteProposal.teacher_id == user.id, SubstituteProposal.tenant_id == user.tenant_id
    )
    conds = [Case.requester_id == user.id, Case.id.in_(assigned_to_me)]
    scope = cfg.coordinator_scope(user.role)
    if scope == "delegation":
        campuses = list(delegations.delegated_campuses(session, user.id, user.tenant_id))
        if campuses:
            conds.append(Case.campus_id.in_(campuses))
    elif scope == "department" and user.department is not None:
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
    """Như get_case, nhưng thành viên BGH từng được ủy quyền cho cơ sở của ca (nay hết hạn hoặc bị thu hồi)
    nhận 403 nêu rõ lý do thay vì 404."""
    try:
        return get_case(session, user, case_id, cfg)
    except NotFound:
        if cfg.allow_delegation and user.role == cfg.delegate_role:
            campus_id = session.scalars(
                tenant_select(Case, user).where(Case.id == case_id).with_only_columns(Case.campus_id)
            ).first()
            if campus_id and delegations.has_any_delegation(session, user.id, user.tenant_id, campus_id):
                raise Forbidden("Ủy quyền cho cơ sở của đơn này đã hết hạn hoặc bị thu hồi") from None
        raise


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
    if working_days(date_from, date_to) == 0:
        raise ValidationFailed("Khoảng ngày không có ngày làm việc nào", fields=["date_from", "date_to"])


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
            raise Forbidden("Hiệu trưởng xin nghỉ ngoài hệ thống, không tạo hay gửi đơn trong hệ thống")
        raise Forbidden("Vai trò này không tạo hay gửi đơn xin nghỉ")


def _require_owner(user: CurrentUser, case: Case, what: str) -> None:
    if case.requester_id != user.id:
        raise Forbidden(f"Chỉ người tạo đơn mới được {what}")


def _actor(session: Session, user: CurrentUser, cfg: ApprovalConfig) -> Actor:
    delegated: dict[str, str] = {}
    if cfg.allow_delegation and user.role == cfg.delegate_role:
        delegated = delegations.delegated_campuses(session, user.id, user.tenant_id)
    return Actor(user.id, user.role, user.department, delegated)


def _facts(session: Session, case: Case) -> tuple[CaseFacts, SubstituteProposal | None]:
    requester = session.get(User, case.requester_id)
    active = None
    if case.state in (SUBSTITUTE_ASSIGNED, EXEMPTION_REQUESTED):
        active = substitutes.active_proposal(session, case)
    facts = CaseFacts(
        state=case.state,
        requester_id=case.requester_id,
        requester_role=requester.role if requester else "",
        requester_department=requester.department if requester else None,
        campus_id=case.campus_id,
        substitute_id=active.teacher_id if active else None,
    )
    return facts, active


def _validate_substitute(
    session: Session, user: CurrentUser, case: Case, teacher_id: str, cfg: ApprovalConfig, current: str | None = None
) -> None:
    """Người dạy thay phải cùng tenant, đúng vai trò, không phải người xin nghỉ (và khác người hiện tại khi đổi)."""
    teacher = session.scalars(select(User).where(User.id == teacher_id, User.tenant_id == user.tenant_id)).first()
    if teacher is None or teacher.role not in cfg.substitute_roles or teacher.id == case.requester_id:
        raise ValidationFailed("Giáo viên không hợp lệ để dạy thay", fields=["teacher_id"])
    if current is not None and teacher.id == current:
        raise ValidationFailed("Phải chọn một giáo viên khác với người hiện được bố trí", fields=["teacher_id"])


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
        campus_id=user.campus_id,  # định tuyến duyệt theo cơ sở của người tạo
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
    teacher_id: str | None = None,
    reason: str | None = None,
    option: str | None = None,
    makeup_date: date | None = None,
) -> Case:
    cfg = _cfg(config)
    case = get_case_for_action(session, user, case_id, cfg)
    check_version(case.version, version)
    if action is Action.SUBMIT:
        _require_requester_role(user, cfg)
    facts, active = _facts(session, case)
    t: Transition = apply_action(facts, action, _actor(session, user, cfg), cfg, option=option)

    replacing = action is Action.ASSIGN or (action is Action.RESOLVE_EXEMPTION and option == "replace")
    if replacing:  # kiểm tra sau engine để người sai quyền nhận 403 trước
        _validate_substitute(session, user, case, teacher_id or "", cfg, current=active.teacher_id if active else None)

    _cas_update(session, case, version, state=t.to_state)
    detail: dict[str, Any] = {"from": t.from_state, "to": t.to_state, "version": case.version}
    if t.via:
        detail["via"] = list(t.via)
    if t.acting_for:
        detail["acting_for"] = t.acting_for
    if note:
        detail["note"] = note

    if action in DECISION_ACTIONS:
        session.add(
            ApprovalStep(case_id=case.id, level=APPROVAL_LEVEL, approver_id=user.id, decision=action.value, note=note)
        )
    elif replacing:
        proposal, released = substitutes.create_proposal(session, case, teacher_id=teacher_id)
        detail.update(proposal_id=proposal.id, teacher_id=teacher_id, rank=proposal.rank)
        if released:
            detail["released"] = released
        if option:
            detail["option"] = option
    elif action is Action.REQUEST_EXEMPTION and active is not None:
        active.status = substitutes.EXEMPTION_REQUESTED
        active.exemption_reason = reason
        detail.update(proposal_id=active.id, teacher_id=active.teacher_id, reason=reason)
    elif action is Action.RESOLVE_EXEMPTION and active is not None:  # keep hoặc makeup (replace ở nhánh trên)
        active.status = substitutes.ASSIGNED if option == "keep" else substitutes.RELEASED
        if option == "keep":
            active.exemption_reason = None  # lý do cũ còn trong audit; bản ghi trở lại trạng thái bình thường
        detail.update(proposal_id=active.id, teacher_id=active.teacher_id, option=option)
    elif action is Action.REPORT_DONE:
        if active is not None:
            active.status = substitutes.DONE
            detail.update(proposal_id=active.id, teacher_id=active.teacher_id)
    elif action is Action.SCHEDULE_MAKEUP and makeup_date:
        detail["makeup_date"] = makeup_date.isoformat()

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


def decide(
    session: Session,
    user: CurrentUser,
    case_id: str,
    *,
    action: str,
    version: int,
    note: str | None = None,
    config: ApprovalConfig | None = None,
) -> Case:
    """Duyệt (một bước): approve, reject hoặc request_changes bởi hiệu trưởng hoặc BGH được ủy quyền."""
    try:
        act = Action(action)
    except ValueError:
        act = None
    if act not in DECISION_ACTIONS:
        raise ValidationFailed("action phải là approve, reject hoặc request_changes", fields=["action"])
    note = (note or "").strip() or None
    if act is Action.REQUEST_CHANGES and not note:
        raise ValidationFailed("Yêu cầu sửa phải kèm ghi chú cho giáo viên", fields=["note"])
    return _transition(session, user, case_id, version, act, config, note=note)


def cancel(
    session: Session, user: CurrentUser, case_id: str, version: int, config: ApprovalConfig | None = None
) -> Case:
    return _transition(session, user, case_id, version, Action.CANCEL, config)


# ---------- sau duyệt: bố trí, xin miễn, dạy bù ----------


def assign_substitute(
    session: Session,
    user: CurrentUser,
    case_id: str,
    *,
    teacher_id: str,
    version: int,
    config: ApprovalConfig | None = None,
) -> Case:
    """Bố trí người dạy thay (awaiting_substitute -> substitute_assigned)."""
    return _transition(session, user, case_id, version, Action.ASSIGN, config, teacher_id=teacher_id)


def report_done(
    session: Session, user: CurrentUser, case_id: str, *, version: int, config: ApprovalConfig | None = None
) -> Case:
    """Người thay báo hoàn thành (substitute_assigned -> completed), hoặc người điều phối xác nhận đã dạy bù
    (makeup_pending -> completed)."""
    return _transition(session, user, case_id, version, Action.REPORT_DONE, config)


def request_exemption(
    session: Session,
    user: CurrentUser,
    case_id: str,
    *,
    reason: str,
    version: int,
    config: ApprovalConfig | None = None,
) -> Case:
    """Người thay gửi lý do chính đáng để xin miễn hoặc đổi (substitute_assigned -> exemption_requested)."""
    reason = (reason or "").strip()
    if not reason:
        raise ValidationFailed("Xin miễn phải kèm lý do", fields=["reason"])
    return _transition(session, user, case_id, version, Action.REQUEST_EXEMPTION, config, reason=reason)


def resolve_exemption(
    session: Session,
    user: CurrentUser,
    case_id: str,
    *,
    option: str,
    version: int,
    teacher_id: str | None = None,
    note: str | None = None,
    config: ApprovalConfig | None = None,
) -> Case:
    """Xử lý xin miễn: keep (giữ phân công), replace (chọn giáo viên khác) hoặc makeup (xếp dạy bù)."""
    if option not in EXEMPTION_OPTIONS:
        raise ValidationFailed(f"option phải là một trong {list(EXEMPTION_OPTIONS)}", fields=["option"])
    if option == "replace" and not teacher_id:
        raise ValidationFailed("Đổi người phải nêu teacher_id của giáo viên thay thế", fields=["teacher_id"])
    note = (note or "").strip() or None
    return _transition(
        session,
        user,
        case_id,
        version,
        Action.RESOLVE_EXEMPTION,
        config,
        option=option,
        teacher_id=teacher_id,
        note=note,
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
    """Không tìm được người thay: chuyển ca sang chờ dạy bù (awaiting_substitute -> makeup_pending)."""
    note = (note or "").strip() or None
    return _transition(
        session, user, case_id, version, Action.SCHEDULE_MAKEUP, config, note=note, makeup_date=makeup_date
    )
