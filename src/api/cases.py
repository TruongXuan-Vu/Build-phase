"""Endpoint ca nghỉ theo docs/api-contract.md (Quy trình v2).

Vai trò đọc từ pack (ApprovalConfig) bằng `require_config_roles(...)` ngay trên từng route; engine (src/core/fsm.py) kiểm tra thêm quyền
chi tiết theo trạng thái (đúng người duyệt trong Ban Giám hiệu, cùng tổ, đúng người thay).
`tenant_id` luôn lấy từ token, client không gửi. Mỗi thao tác ghi commit MỘT lần ở cuối;
lỗi giữa chừng thì rollback cả ca lẫn audit.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.core import role_rules as rules
from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser, get_current_user, require_config_roles
from src.core.versioning import parse_if_match
from src.db.base import get_session
from src.db.models import ApprovalStep, AuditLog, Case, CasePeriod, LessonHandover, SubstituteProposal
from src.models.cards import Card
from src.services import cards as card_svc
from src.services import cases as svc
from src.services import cover as cover_svc
from src.services import handover as handover_svc
from src.services import substitutes

router = APIRouter(prefix="/cases", tags=["cases"])

# Vai trò đọc từ ApprovalConfig (pack, PACK_PATH) tại thời điểm request, không viết cứng ở đây. Luật nằm ở
# src/core/role_rules.py để card builder (src/services/cards.py) dùng chung: nút trên thẻ không lệch với route.
# Ai tạo/gửi/sửa/hủy đơn: requester_roles. Người duyệt (approver_role) xin nghỉ NGOÀI hệ thống.
REQUESTER = require_config_roles(rules.requester_roles, denied=rules.requester_denied)
# Ai bố trí người thay, xử lý xin miễn, xếp dạy bù, gửi lại gói bị trả: coordinator_roles (engine kiểm tra thêm cùng tổ)
COORDINATOR = require_config_roles(rules.coordinator_roles)
# Ai duyệt: Ban Giám hiệu (approver_role và co_approver_role), cùng quyền, không ủy quyền
DECIDER = require_config_roles(rules.deciding_roles, denied=rules.decider_denied)


class CaseCreate(BaseModel):
    leave_type: str = Field(min_length=1, max_length=32)
    date_from: date
    date_to: date
    reason: str = Field(min_length=1, max_length=2000)
    urgent: bool = False


class CasePatch(BaseModel):
    version: int = Field(ge=1)
    leave_type: str | None = Field(default=None, min_length=1, max_length=32)
    date_from: date | None = None
    date_to: date | None = None
    reason: str | None = Field(default=None, min_length=1, max_length=2000)
    urgent: bool | None = None


class VersionBody(BaseModel):
    version: int = Field(ge=1)


class HoldItem(BaseModel):
    """Một tiết ngoại lệ giữ lại khi duyệt một phần (ngày và số tiết trong thời khóa biểu của người nghỉ)."""

    date: date
    period: int = Field(ge=1)


class DecisionBody(BaseModel):
    # approve | reject | request_changes | return (kiểm tra ở service để trả validation_failed có `fields`)
    action: str
    note: str | None = Field(default=None, max_length=2000)  # bắt buộc với request_changes và return
    version: int = Field(ge=1)
    # Duyệt một phần: các tiết ngoại lệ giữ lại chờ tổ trưởng chốt (chỉ dùng với approve), theo ngày + số tiết hoặc id tiết
    hold: list[HoldItem] = Field(default_factory=list, max_length=200)
    hold_period_ids: list[str] = Field(default_factory=list, max_length=500)
    partial: bool = False  # nút "duyệt một phần": bắt buộc có tiết giữ lại (không ngầm duyệt cả gói)


class PlanItem(BaseModel):
    """Một tiết trong phương án chuẩn bị trước duyệt: có `teacher_id` thì ghi người dự kiến, không có thì bỏ phương án."""

    period_id: str = Field(min_length=1, max_length=64)
    teacher_id: str | None = Field(default=None, min_length=1, max_length=64)
    note: str | None = Field(default=None, max_length=2000)


class PlanBody(BaseModel):
    """Phương án theo tiết (`assignments`) hoặc một người (`teacher_id`) cho `period_ids` (trống = tiết chưa có phương án)."""

    version: int = Field(ge=1)
    assignments: list[PlanItem] | None = Field(default=None, max_length=500)
    teacher_id: str | None = Field(default=None, min_length=1, max_length=64)
    period_ids: list[str] | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=2000)


class NoteBody(VersionBody):
    note: str | None = Field(default=None, max_length=2000)


class CancelRequestBody(VersionBody):
    reason: str = Field(min_length=1, max_length=2000)


class CancelDecisionBody(VersionBody):
    action: str  # approve (đồng ý hủy nghỉ) | reject (không đồng ý)
    note: str | None = Field(default=None, max_length=2000)


class AssignmentItem(BaseModel):
    """Một tiết trong yêu cầu bố trí: có `teacher_id` thì bố trí người thay, không có thì xếp dạy bù."""

    period_id: str = Field(min_length=1, max_length=64)
    teacher_id: str | None = Field(default=None, min_length=1, max_length=64)
    makeup_date: date | None = None  # chỉ khi xếp dạy bù
    note: str | None = Field(default=None, max_length=2000)


class AssignBody(BaseModel):
    """Bố trí theo tiết (`assignments`) hoặc dạng cũ (`teacher_id` = một người cho mọi tiết đang open)."""

    version: int = Field(ge=1)
    teacher_id: str | None = Field(default=None, min_length=1, max_length=64)
    assignments: list[AssignmentItem] | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=2000)  # lý do chọn lệch gợi ý (dạng cũ `teacher_id`)


class PeriodsBody(BaseModel):
    version: int = Field(ge=1)
    period_ids: list[str] | None = Field(default=None, max_length=500)  # bỏ trống = mọi tiết hợp lệ của người gọi


class ReportDoneBody(PeriodsBody):
    """Báo hoàn thành. `makeup_date` (ngày đã dạy bù) bắt buộc khi người điều phối xác nhận tiết dạy bù, trừ khi tiết đã có
    `makeup_date`; không được sớm hơn ngày của tiết gốc."""

    makeup_date: date | None = None


class ExemptionBody(PeriodsBody):
    reason: str = Field(min_length=1, max_length=2000)


class ResolveExemptionBody(PeriodsBody):
    option: str  # keep | replace | makeup (kiểm tra ở service)
    teacher_id: str | None = Field(default=None, max_length=64)  # bắt buộc khi option = replace
    note: str | None = Field(default=None, max_length=2000)
    makeup_date: date | None = None  # tùy chọn khi option = makeup


class MakeupBody(BaseModel):
    note: str | None = Field(default=None, max_length=2000)
    makeup_date: date | None = None
    version: int = Field(ge=1)


class SubstituteOut(BaseModel):
    id: str
    case_id: str
    case_period_id: str | None  # tiết được bố trí (trống ở dữ liệu cũ)
    teacher_id: str
    rank: int
    reason: str | None
    violations: list[Any]
    status: str  # assigned | exemption_requested | done | released
    exemption_reason: str | None
    created_at: datetime


class PeriodOut(BaseModel):
    """Một tiết của ca. `teacher_id` là người thay hiện tại (đang dạy hoặc đã báo xong), trống nếu chưa bố trí hoặc dạy bù."""

    id: str
    case_id: str
    date: date
    slot_id: str | None
    class_id: str | None
    subject: str | None
    period: int | None
    status: str  # open | assigned | exemption_requested | makeup | done
    held: bool = False  # tiết ngoại lệ BGH giữ lại khi duyệt một phần, chờ tổ trưởng chốt (chỉ người xem được phương án)
    # Người dự kiến trong phương án chuẩn bị trước duyệt (chưa được báo); chỉ BGH và tổ trưởng cùng tổ thấy
    planned_teacher_id: str | None = None
    makeup_date: date | None
    teacher_id: str | None
    proposal_id: str | None
    exemption_reason: str | None  # ẩn (null) với người xin nghỉ
    # Số lần xin miễn còn lại trong ca của người gọi, chỉ có ở tiết đang do chính người gọi dạy (assigned hoặc
    # exemption_requested) và khi cấu hình có giới hạn; null ở các trường hợp còn lại (UI ẩn nút khi bằng 0).
    exemptions_left: int | None = None
    # Phân công tiết ngày khác (src/services/cover.py): hạn xác nhận / từ chối (null = có hiệu lực ngay) và lúc xác nhận
    respond_by: datetime | None = None
    confirmed_at: datetime | None = None


class StepOut(BaseModel):
    level: int
    approver_id: str
    decision: str
    note: str | None
    decided_at: datetime


class CaseOut(BaseModel):
    id: str
    tenant_id: str
    requester_id: str
    campus_id: str | None
    leave_type: str
    date_from: date
    date_to: date
    working_days: int
    reason: str
    urgent: bool
    state: str
    version: int
    created_at: datetime
    approver_id: str | None = None  # người trong Ban Giám hiệu đã duyệt
    cancel_requested_at: datetime | None = None  # có yêu cầu xin hủy nghỉ đang chờ BGH
    cancel_reason: str | None = None


class CaseDetail(CaseOut):
    approval_steps: list[StepOut]
    substitutes: list[SubstituteOut] = []
    periods: list[PeriodOut] = []
    # Chưa có: impact (tính hệ quả TKB/kiểm tra) và citations (RAG); trả null / rỗng để khớp hình dạng contract
    impact: dict[str, Any] | None = None
    citations: list[Any] = []


class AuditOut(BaseModel):
    id: int
    action: str
    actor_id: str | None
    tool_result: dict[str, Any] | None
    pack_version: int | None
    at: datetime


def _out(case: Case) -> CaseOut:
    return CaseOut(
        id=case.id,
        tenant_id=case.tenant_id,
        requester_id=case.requester_id,
        campus_id=case.campus_id,
        leave_type=case.leave_type,
        date_from=case.date_from,
        date_to=case.date_to,
        working_days=svc.case_working_days(case),
        reason=case.reason,
        urgent=case.urgent,
        state=case.state,
        version=case.version,
        created_at=case.created_at,
        approver_id=case.approver_id,
        cancel_requested_at=case.cancel_requested_at,
        cancel_reason=case.cancel_reason,
    )


def _step(s: ApprovalStep, hide_return_note: bool = False) -> StepOut:
    """`hide_return_note`: người xin nghỉ không thấy lý do BGH trả gói cho tổ trưởng (chỉ thấy "đang bố trí lại")."""
    note = None if hide_return_note and s.decision == "return" else s.note
    return StepOut(level=s.level, approver_id=s.approver_id, decision=s.decision, note=note, decided_at=s.decided_at)


def _substitute(p: SubstituteProposal, hide_reason: bool = False) -> SubstituteOut:
    """`hide_reason`: người xin nghỉ không xem được lý do xin miễn của người thay."""
    return SubstituteOut(
        id=p.id,
        case_id=p.case_id,
        case_period_id=p.case_period_id,
        teacher_id=p.teacher_id,
        rank=p.rank,
        reason=p.reason,
        violations=p.violations or [],
        status=p.status,
        exemption_reason=None if hide_reason else p.exemption_reason,
        created_at=p.created_at,
    )


def _period(
    p: CasePeriod,
    prop: SubstituteProposal | None,
    *,
    hide_reason: bool = False,
    left: int | None = None,
    planned: SubstituteProposal | None = None,
    show_plan: bool = True,
) -> PeriodOut:
    mine = left is not None and prop is not None and prop.status in ("assigned", "exemption_requested")
    return PeriodOut(
        id=p.id,
        case_id=p.case_id,
        date=p.date,
        slot_id=p.slot_id,
        class_id=p.class_id,
        subject=p.subject,
        period=p.period,
        status=p.status,
        held=bool(p.held) and show_plan,
        planned_teacher_id=planned.teacher_id if planned is not None and show_plan else None,
        makeup_date=p.makeup_date,
        teacher_id=prop.teacher_id if prop else None,
        proposal_id=prop.id if prop else None,
        exemption_reason=(
            prop.exemption_reason if prop and p.status == "exemption_requested" and not hide_reason else None
        ),
        exemptions_left=left if mine else None,
        respond_by=(
            cover_svc._aware(prop.respond_by) if prop and prop.status == "assigned" and prop.respond_by else None
        ),
        confirmed_at=(
            cover_svc._aware(prop.confirmed_at) if prop and prop.status == "assigned" and prop.confirmed_at else None
        ),
    )


def _periods_for(session: Session, case: Case, user: CurrentUser, config: ApprovalConfig) -> list[PeriodOut]:
    """Các tiết của ca như `user` được thấy: người xin nghỉ không thấy lý do xin miễn; người thay thấy số lượt còn lại."""
    hide = user.id == case.requester_id
    left = svc.exemptions_left(session, case, user.id, config)
    show_plan = svc.sees_plan(session, user, case, config)
    planned = substitutes.planned_proposals(session, case) if show_plan else {}
    return [
        _period(
            p,
            prop,
            hide_reason=hide,
            left=left if prop is not None and prop.teacher_id == user.id else None,
            planned=planned.get(p.id),
            show_plan=show_plan,
        )
        for p, prop in svc.period_views(session, case)
    ]


def _proposals_for(session: Session, case: Case, user: CurrentUser, config: ApprovalConfig) -> list[SubstituteOut]:
    """Bản ghi bố trí như `user` được thấy: phương án dự kiến (`planned`) chỉ hiện với người xem được phương án."""
    hide = user.id == case.requester_id
    show_plan = svc.sees_plan(session, user, case, config)
    return [
        _substitute(p, hide)
        for p in substitutes.list_proposals(session, case)
        if show_plan or p.status != substitutes.PLANNED
    ]


def _detail(session: Session, case: Case, user: CurrentUser, config: ApprovalConfig) -> CaseDetail:
    hide = user.id == case.requester_id
    return CaseDetail(
        **_out(case).model_dump(),
        approval_steps=[_step(s, hide) for s in svc.list_steps(session, case)],
        substitutes=_proposals_for(session, case, user, config),
        periods=_periods_for(session, case, user, config),
    )


# Phần của nhật ký duyệt chỉ người thấy gói phương án được xem (tiết bị giữ, phương án không dùng được)
_PLAN_ONLY_KEYS = ("partial", "plan_conflicts")


def _audit(a: AuditLog, hide_reason: bool = False, coordinator: bool = False, show_plan: bool = True) -> AuditOut:
    """`hide_reason`: người xin nghỉ. `coordinator`: người thấy được lý do từ chối phân công (cover.sees_decline_reason).
    `show_plan`: người thấy gói phương án (svc.sees_plan); người khác không thấy tiết nào bị giữ khi duyệt một phần."""
    result = a.tool_result
    if not show_plan and result and a.action == "case.approve":
        result = {k: v for k, v in result.items() if k not in _PLAN_ONLY_KEYS}
        if isinstance(result.get("periods"), list):
            result["periods"] = [
                {k: v for k, v in e.items() if k != "held"} if isinstance(e, dict) else e for e in result["periods"]
            ]
    if not coordinator and result and "reason" in result and a.action in cover_svc.COORDINATOR_ONLY_REASON_ACTIONS:
        result = {k: v for k, v in result.items() if k != "reason"}  # lý do từ chối chỉ tổ trưởng thấy
    if hide_reason and result and "reason" in result and a.action == "case.request_exemption":
        result = {k: v for k, v in result.items() if k != "reason"}  # lý do xin miễn không lộ qua audit
    if hide_reason and result and "note" in result and a.action == "case.return":
        result = {k: v for k, v in result.items() if k != "note"}  # lý do trả lại chỉ dành cho tổ trưởng
    return AuditOut(
        id=a.id, action=a.action, actor_id=a.actor_id, tool_result=result, pack_version=a.pack_version, at=a.at
    )


# ---------- đọc ----------


@router.get("", response_model=list[CaseOut])
def list_cases(
    state: str | None = None,
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> list[CaseOut]:
    cases = svc.list_cases(session, user, state=state, date_from=date_from, date_to=date_to, config=config)
    return [_out(c) for c in cases]


@router.get("/{case_id}", response_model=CaseDetail)
def get_case(
    case_id: str,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    return _detail(session, svc.get_case(session, user, case_id, config), user, config)


@router.get("/{case_id}/audit", response_model=list[AuditOut])
def case_audit(
    case_id: str,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> list[AuditOut]:
    case = svc.get_case(session, user, case_id, config)
    hide = user.id == case.requester_id
    show_plan = svc.sees_plan(session, user, case, config)  # phương án dự kiến chưa báo ai, không lộ qua nhật ký
    coordinator = cover_svc.sees_decline_reason(session, user, case, config)
    return [
        _audit(a, hide, coordinator, show_plan)
        for a in svc.audit_trail(session, user, case_id, config)
        if show_plan or a.action != "case.plan"
    ]


@router.get("/{case_id}/periods", response_model=list[PeriodOut])
def case_periods(
    case_id: str,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> list[PeriodOut]:
    """Các tiết của ca (sinh khi gửi duyệt) kèm trạng thái, người thay hiện tại và ngày dạy bù. Ai xem được ca thì xem được.
    Người xin nghỉ không thấy `exemption_reason`; người thay thấy `exemptions_left` ở tiết của mình."""
    return _periods_for(session, svc.get_case(session, user, case_id, config), user, config)


@router.get("/{case_id}/cards", response_model=list[Card])
def case_cards(
    case_id: str,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> list[Card]:
    """Thẻ của ca như người gọi được thấy (docs/card-schema.md). Nút sinh từ trạng thái ca/tiết + vai trò;
    không có việc gì với ca (hoặc không xem được ca) thì 404."""
    return card_svc.cards_for_case(session, user, case_id, config)


@router.get("/{case_id}/substitutes", response_model=list[SubstituteOut])
def list_substitutes(
    case_id: str,
    user: CurrentUser = Depends(COORDINATOR),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> list[SubstituteOut]:
    """Các lần bố trí người thay của ca. Chưa có xếp hạng (xem src/services/substitutes.py). Người xin nghỉ (dù là tổ
    trưởng hay BGH) không thấy `exemption_reason`."""
    return _proposals_for(session, svc.get_case(session, user, case_id, config), user, config)


# ---------- người tạo đơn ----------


@router.post("", response_model=CaseOut, status_code=201)
def create_case(
    body: CaseCreate,
    user: CurrentUser = Depends(REQUESTER),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseOut:
    case = svc.create_draft(session, user, config=config, **body.model_dump())
    session.commit()
    return _out(case)


@router.patch("/{case_id}", response_model=CaseOut)
def patch_case(
    case_id: str,
    body: CasePatch,
    user: CurrentUser = Depends(REQUESTER),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseOut:
    changes = body.model_dump(exclude={"version"}, exclude_none=True)
    case = svc.patch(session, user, case_id, body.version, changes, config)
    session.commit()
    return _out(case)


@router.post("/{case_id}/submit", response_model=CaseOut)
def submit_case(
    case_id: str,
    body: VersionBody,
    user: CurrentUser = Depends(REQUESTER),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseOut:
    """Gửi duyệt: ca vào awaiting_approval, chờ Ban Giám hiệu (hiệu trưởng hoặc phó hiệu trưởng)."""
    case = svc.submit(session, user, case_id, body.version, config)
    session.commit()
    return _out(case)


@router.delete("/{case_id}", response_model=CaseOut)
def cancel_case(
    case_id: str,
    if_match: str | None = Header(default=None, alias="If-Match"),
    user: CurrentUser = Depends(REQUESTER),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseOut:
    """Rút đơn khi chưa duyệt. Đơn đã duyệt thì dùng POST /cases/{id}/cancel-request (xin hủy nghỉ)."""
    case = svc.cancel(session, user, case_id, parse_if_match(if_match), config)
    session.commit()
    return _out(case)


@router.post("/{case_id}/cancel-request", response_model=CaseOut)
def request_cancel(
    case_id: str,
    body: CancelRequestBody,
    user: CurrentUser = Depends(REQUESTER),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseOut:
    """Xin hủy nghỉ khi đơn đã duyệt (kèm lý do); chờ Ban Giám hiệu đồng ý."""
    case = svc.request_cancel(session, user, case_id, body.version, body.reason, config)
    session.commit()
    return _out(case)


@router.post("/{case_id}/cancel-request/decision", response_model=CaseOut)
def decide_cancel(
    case_id: str,
    body: CancelDecisionBody,
    user: CurrentUser = Depends(DECIDER),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseOut:
    """Ban Giám hiệu đồng ý (ca -> cancelled) hoặc không đồng ý xin hủy nghỉ; người đến sau nhận 409 kèm tên."""
    case = svc.decide_cancel(
        session, user, case_id, action=body.action, version=body.version, note=body.note, config=config
    )
    session.commit()
    return _out(case)


# ---------- duyệt (một bước) ----------


@router.post("/{case_id}/decision", response_model=CaseOut)
def decide_case(
    case_id: str,
    body: DecisionBody,
    user: CurrentUser = Depends(DECIDER),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseOut:
    """Ban Giám hiệu (hiệu trưởng hoặc phó hiệu trưởng). Một người quyết định là đủ; người đến sau nhận 409 kèm tên
    người đã quyết định. `hold` = duyệt một phần (tiết ngoại lệ chờ tổ trưởng chốt); `return` trả gói cho tổ trưởng."""
    hold = [svc.HoldRef(h.date, h.period) for h in body.hold]
    case = svc.decide(
        session, user, case_id, action=body.action, version=body.version, note=body.note, hold=hold,
        hold_period_ids=body.hold_period_ids, partial=body.partial, config=config,
    )
    session.commit()
    return _out(case)


@router.post("/{case_id}/resubmit", response_model=CaseOut)
def resubmit_case(
    case_id: str,
    body: NoteBody,
    user: CurrentUser = Depends(COORDINATOR),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseOut:
    """Tổ trưởng gửi lại gói đã bị Ban Giám hiệu trả lại; ca về chờ duyệt."""
    case = svc.resubmit(session, user, case_id, body.version, body.note, config)
    session.commit()
    return _out(case)


@router.post("/{case_id}/plan", response_model=CaseDetail)
def plan_case(
    case_id: str,
    body: PlanBody,
    user: CurrentUser = Depends(COORDINATOR),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Tổ trưởng chuẩn bị phương án dạy thay khi đơn đang chờ duyệt hoặc bị trả lại. Người được dự kiến CHƯA được báo;
    Ban Giám hiệu duyệt thì phương án của các tiết không bị giữ lại thành phân công."""
    items = (
        None
        if body.assignments is None
        else [svc.Assignment(a.period_id, a.teacher_id, None, (a.note or "").strip() or None) for a in body.assignments]
    )
    case = svc.plan(
        session, user, case_id, version=body.version, assignments=items, teacher_id=body.teacher_id,
        period_ids=body.period_ids, note=body.note, config=config,
    )
    session.commit()
    return _detail(session, case, user, config)


# ---------- sau duyệt: bố trí, báo hoàn thành, xin miễn, dạy bù ----------


@router.post("/{case_id}/assignment", response_model=CaseDetail)
def assign_substitute(
    case_id: str,
    body: AssignBody,
    user: CurrentUser = Depends(COORDINATOR),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Bố trí theo từng tiết: tổ trưởng cùng tổ, hoặc Ban Giám hiệu (dự phòng).

    `assignments` bố trí (hoặc xếp dạy bù) từng tiết đang open, bố trí một phần được. Dạng cũ `teacher_id` áp cho mọi
    tiết đang open. Trạng thái ca được tổng hợp từ các tiết."""
    items = (
        None
        if body.assignments is None
        else [
            svc.Assignment(a.period_id, a.teacher_id, a.makeup_date, (a.note or "").strip() or None)
            for a in body.assignments
        ]
    )
    case = svc.assign_substitute(
        session, user, case_id, version=body.version, teacher_id=body.teacher_id, assignments=items,
        note=body.note, config=config,
    )
    session.commit()
    return _detail(session, case, user, config)


@router.post("/{case_id}/report-done", response_model=CaseDetail)
def report_done(
    case_id: str,
    body: ReportDoneBody,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Người thay báo hoàn thành các tiết được bố trí cho mình (chỉ tiết có ngày <= hôm nay), hoặc người điều phối xác
    nhận các tiết đã dạy bù (cần `makeup_date`). `period_ids` bỏ trống = mọi tiết hợp lệ của người gọi. Ai được làm tùy
    trạng thái từng tiết nên do engine kiểm tra, không khai báo ở route."""
    case = svc.report_done(
        session,
        user,
        case_id,
        version=body.version,
        period_ids=body.period_ids,
        makeup_date=body.makeup_date,
        config=config,
    )
    session.commit()
    return _detail(session, case, user, config)


@router.post("/{case_id}/exemption", response_model=CaseDetail)
def request_exemption(
    case_id: str,
    body: ExemptionBody,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Người được bố trí gửi lý do chính đáng để xin miễn/đổi các tiết của mình (chỉ các tiết đó đổi trạng thái).
    Người thay không được từ chối tùy ý."""
    case = svc.request_exemption(
        session, user, case_id, reason=body.reason, version=body.version, period_ids=body.period_ids, config=config
    )
    session.commit()
    return _detail(session, case, user, config)


@router.post("/{case_id}/exemption/resolve", response_model=CaseDetail)
def resolve_exemption(
    case_id: str,
    body: ResolveExemptionBody,
    user: CurrentUser = Depends(COORDINATOR),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Xử lý xin miễn các tiết đang chờ: option keep (giữ phân công), replace (kèm teacher_id khác) hoặc makeup
    (xếp dạy bù, `makeup_date` tùy chọn). `period_ids` bỏ trống = mọi tiết đang xin miễn."""
    case = svc.resolve_exemption(
        session,
        user,
        case_id,
        option=body.option,
        version=body.version,
        teacher_id=body.teacher_id,
        note=body.note,
        makeup_date=body.makeup_date,
        period_ids=body.period_ids,
        config=config,
    )
    session.commit()
    return _detail(session, case, user, config)


@router.post("/{case_id}/makeup", response_model=CaseDetail)
def schedule_makeup(
    case_id: str,
    body: MakeupBody,
    user: CurrentUser = Depends(COORDINATOR),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Không tìm được người thay: chuyển mọi tiết đang open sang dạy bù."""
    case = svc.schedule_makeup(
        session, user, case_id, version=body.version, note=body.note, makeup_date=body.makeup_date, config=config
    )
    session.commit()
    return _detail(session, case, user, config)


# ---------- bàn giao bài dạy từ giáo án (docs/api-contract.md mục "Bàn giao bài dạy") ----------


class HandoverDraftBody(BaseModel):
    text: str = Field(min_length=1, max_length=handover_svc.MAX_TEXT)


class HandoverNoteBody(BaseModel):
    """Một ghi chú để lưu. `version`: 0 = tiết chưa có ghi chú; khác 0 = version hiện tại của ghi chú (lệch thì 409)."""

    period_id: str = Field(min_length=1, max_length=64)
    lesson_title: str | None = Field(default=None, max_length=handover_svc.FIELD_LIMITS["lesson_title"])
    content: str | None = Field(default=None, max_length=handover_svc.FIELD_LIMITS["content"])
    homework: str | None = Field(default=None, max_length=handover_svc.FIELD_LIMITS["homework"])
    remarks: str | None = Field(default=None, max_length=handover_svc.FIELD_LIMITS["remarks"])
    version: int = Field(default=0, ge=0)


class HandoverSaveBody(BaseModel):
    notes: list[HandoverNoteBody] = Field(min_length=1, max_length=100)
    source: str = "manual"  # llm | offline | manual: nút xác nhận của bản nháp gửi lại đúng nguồn của bản nháp


class HandoverPatchBody(BaseModel):
    version: int = Field(default=0, ge=0)
    lesson_title: str | None = Field(default=None, max_length=handover_svc.FIELD_LIMITS["lesson_title"])
    content: str | None = Field(default=None, max_length=handover_svc.FIELD_LIMITS["content"])
    homework: str | None = Field(default=None, max_length=handover_svc.FIELD_LIMITS["homework"])
    remarks: str | None = Field(default=None, max_length=handover_svc.FIELD_LIMITS["remarks"])


class HandoverOut(BaseModel):
    """Ghi chú bàn giao của một tiết. Lớp, môn, tiết, ngày lấy từ `case_periods`."""

    id: str
    case_id: str
    period_id: str
    date: date
    period: int | None
    class_id: str | None
    subject: str | None
    lesson_title: str | None
    content: str | None
    homework: str | None
    remarks: str | None
    source: str
    version: int
    updated_by: str
    updated_at: datetime


def _handover_out(session: Session, notes: list[LessonHandover]) -> list[HandoverOut]:
    by_id = {p.id: p for p in session.query(CasePeriod).filter(CasePeriod.id.in_([n.case_period_id for n in notes]))}
    return [
        HandoverOut(
            id=n.id,
            case_id=n.case_id,
            period_id=n.case_period_id,
            date=by_id[n.case_period_id].date,
            period=by_id[n.case_period_id].period,
            class_id=by_id[n.case_period_id].class_id,
            subject=by_id[n.case_period_id].subject,
            lesson_title=n.lesson_title,
            content=n.content,
            homework=n.homework,
            remarks=n.remarks,
            source=n.source,
            version=n.version,
            updated_by=n.updated_by,
            updated_at=n.updated_at,
        )
        for n in notes
    ]


@router.get("/{case_id}/handover", response_model=list[HandoverOut])
def list_handover(
    case_id: str,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> list[HandoverOut]:
    """Ghi chú bàn giao bài dạy của ca như người gọi được thấy: người xin nghỉ và người điều phối/duyệt thấy mọi tiết,
    người thay chỉ thấy tiết của mình. Không xem được ca thì 404."""
    case = svc.get_case(session, user, case_id, config)
    return _handover_out(session, handover_svc.visible_notes(session, user, case, config))


@router.post("/{case_id}/handover/draft", response_model=Card)
def draft_handover(
    case_id: str,
    body: HandoverDraftBody,
    user: CurrentUser = Depends(REQUESTER),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> Card:
    """Tách giáo án dán vào thành BẢN NHÁP ghi chú theo tiết (thẻ `handover_draft`). KHÔNG ghi gì. Có LLM thì LLM tách;
    không có hoặc lỗi thì tách bằng luật; không tách được thì trả thẻ không có nút lưu để nhập tay. Chỉ người xin nghỉ."""
    draft = handover_svc.draft_from_text(session, user, case_id, body.text, config)
    return card_svc.handover_draft_card(draft, user, config)


@router.post("/{case_id}/handover", response_model=list[HandoverOut])
def save_handover(
    case_id: str,
    body: HandoverSaveBody,
    user: CurrentUser = Depends(REQUESTER),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> list[HandoverOut]:
    """Lưu các ghi chú đã xác nhận (nút của bản nháp). Mỗi ghi chú mang `version`; một mục sai thì không lưu mục nào.
    Chỉ người xin nghỉ, chỉ tiết chưa diễn ra. Ghi audit `handover.save` (không chứa nội dung)."""
    items = [handover_svc.NoteInput(**n.model_dump()) for n in body.notes]
    saved = handover_svc.save_notes(session, user, case_id, items, config, source=body.source)
    session.commit()
    return _handover_out(session, saved)


@router.patch("/{case_id}/handover/{period_id}", response_model=list[HandoverOut])
def patch_handover(
    case_id: str,
    period_id: str,
    body: HandoverPatchBody,
    user: CurrentUser = Depends(REQUESTER),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> list[HandoverOut]:
    """Nhập tay hoặc sửa ghi chú của MỘT tiết (nút "Nhập/Sửa ghi chú" trên thẻ; dùng được khi không có LLM)."""
    item = handover_svc.NoteInput(period_id=period_id, **body.model_dump())
    saved = handover_svc.save_notes(session, user, case_id, [item], config, source="manual")
    session.commit()
    return _handover_out(session, saved)
