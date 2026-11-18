"""Endpoint ca nghỉ theo docs/api-contract.md (Quy trình v2).

Vai trò khai báo ngay trên từng route bằng `require_roles(...)`; engine (src/core/fsm.py) kiểm tra thêm quyền
chi tiết theo trạng thái (đúng người duyệt, ủy quyền còn hiệu lực cho cơ sở, cùng tổ, đúng người thay).
`tenant_id` luôn lấy từ token, client không gửi. Mỗi thao tác ghi commit MỘT lần ở cuối;
lỗi giữa chừng thì rollback cả ca lẫn audit.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser, get_current_user, require_roles
from src.core.versioning import parse_if_match
from src.db.base import get_session
from src.db.models import ApprovalStep, AuditLog, Case, SubstituteProposal
from src.services import cases as svc
from src.services import substitutes

router = APIRouter(prefix="/cases", tags=["cases"])

# Ai tạo/gửi/sửa/hủy đơn: giáo viên, tổ trưởng, BGH. Hiệu trưởng xin nghỉ NGOÀI hệ thống.
REQUESTERS = ("teacher", "dept_head", "bgh")
NO_PRINCIPAL_REQUESTS = {"principal": "Hiệu trưởng xin nghỉ ngoài hệ thống, không tạo hay gửi đơn trong hệ thống"}
# Ai bố trí người thay, xử lý xin miễn, xếp dạy bù (engine kiểm tra thêm: cùng tổ / ủy quyền cho cơ sở)
COORDINATORS = ("dept_head", "principal", "bgh")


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


class DecisionBody(BaseModel):
    action: str  # approve | reject | request_changes (kiểm tra ở service để trả validation_failed có `fields`)
    note: str | None = Field(default=None, max_length=2000)
    version: int = Field(ge=1)


class AssignBody(BaseModel):
    teacher_id: str = Field(min_length=1, max_length=64)
    version: int = Field(ge=1)


class ExemptionBody(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)
    version: int = Field(ge=1)


class ResolveExemptionBody(BaseModel):
    option: str  # keep | replace | makeup (kiểm tra ở service)
    teacher_id: str | None = Field(default=None, max_length=64)  # bắt buộc khi option = replace
    note: str | None = Field(default=None, max_length=2000)
    version: int = Field(ge=1)


class MakeupBody(BaseModel):
    note: str | None = Field(default=None, max_length=2000)
    makeup_date: date | None = None
    version: int = Field(ge=1)


class SubstituteOut(BaseModel):
    id: str
    case_id: str
    teacher_id: str
    rank: int
    reason: str | None
    violations: list[Any]
    status: str  # assigned | exemption_requested | done | released
    exemption_reason: str | None
    created_at: datetime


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


class CaseDetail(CaseOut):
    approval_steps: list[StepOut]
    substitutes: list[SubstituteOut] = []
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
    )


def _step(s: ApprovalStep) -> StepOut:
    return StepOut(level=s.level, approver_id=s.approver_id, decision=s.decision, note=s.note, decided_at=s.decided_at)


def _substitute(p: SubstituteProposal) -> SubstituteOut:
    return SubstituteOut(
        id=p.id,
        case_id=p.case_id,
        teacher_id=p.teacher_id,
        rank=p.rank,
        reason=p.reason,
        violations=p.violations or [],
        status=p.status,
        exemption_reason=p.exemption_reason,
        created_at=p.created_at,
    )


def _detail(session: Session, case: Case) -> CaseDetail:
    return CaseDetail(
        **_out(case).model_dump(),
        approval_steps=[_step(s) for s in svc.list_steps(session, case)],
        substitutes=[_substitute(p) for p in substitutes.list_proposals(session, case)],
    )


def _audit(a: AuditLog) -> AuditOut:
    return AuditOut(
        id=a.id, action=a.action, actor_id=a.actor_id, tool_result=a.tool_result, pack_version=a.pack_version, at=a.at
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
    return _detail(session, svc.get_case(session, user, case_id, config))


@router.get("/{case_id}/audit", response_model=list[AuditOut])
def case_audit(
    case_id: str,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> list[AuditOut]:
    return [_audit(a) for a in svc.audit_trail(session, user, case_id, config)]


@router.get("/{case_id}/substitutes", response_model=list[SubstituteOut])
def list_substitutes(
    case_id: str,
    user: CurrentUser = Depends(require_roles(*COORDINATORS)),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> list[SubstituteOut]:
    """Các lần bố trí người thay của ca. Chưa có xếp hạng (xem src/services/substitutes.py)."""
    return [_substitute(p) for p in svc.list_substitutes(session, user, case_id, config)]


# ---------- người tạo đơn ----------


@router.post("", response_model=CaseOut, status_code=201)
def create_case(
    body: CaseCreate,
    user: CurrentUser = Depends(require_roles(*REQUESTERS, denied=NO_PRINCIPAL_REQUESTS)),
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
    user: CurrentUser = Depends(require_roles(*REQUESTERS, denied=NO_PRINCIPAL_REQUESTS)),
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
    user: CurrentUser = Depends(require_roles(*REQUESTERS, denied=NO_PRINCIPAL_REQUESTS)),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseOut:
    """Gửi duyệt: ca vào awaiting_approval, chờ hiệu trưởng hoặc BGH được ủy quyền cho cơ sở của đơn."""
    case = svc.submit(session, user, case_id, body.version, config)
    session.commit()
    return _out(case)


@router.delete("/{case_id}", response_model=CaseOut)
def cancel_case(
    case_id: str,
    if_match: str | None = Header(default=None, alias="If-Match"),
    user: CurrentUser = Depends(require_roles(*REQUESTERS, denied=NO_PRINCIPAL_REQUESTS)),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseOut:
    case = svc.cancel(session, user, case_id, parse_if_match(if_match), config)
    session.commit()
    return _out(case)


# ---------- duyệt (một bước) ----------


@router.post("/{case_id}/decision", response_model=CaseOut)
def decide_case(
    case_id: str,
    body: DecisionBody,
    user: CurrentUser = Depends(
        require_roles(
            "principal",
            "bgh",
            denied={"dept_head": "Tổ trưởng không duyệt đơn; chỉ hiệu trưởng hoặc BGH được ủy quyền"},
        )
    ),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseOut:
    """Hiệu trưởng, hoặc BGH có ủy quyền hiệu lực cho cơ sở của đơn. Một người duyệt là đủ; người đến sau nhận 409."""
    case = svc.decide(session, user, case_id, action=body.action, version=body.version, note=body.note, config=config)
    session.commit()
    return _out(case)


# ---------- sau duyệt: bố trí, báo hoàn thành, xin miễn, dạy bù ----------


@router.post("/{case_id}/assignment", response_model=CaseDetail)
def assign_substitute(
    case_id: str,
    body: AssignBody,
    user: CurrentUser = Depends(require_roles(*COORDINATORS)),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Bố trí người dạy thay: tổ trưởng cùng tổ, hiệu trưởng, hoặc BGH được ủy quyền cho cơ sở. Ca sang substitute_assigned."""
    case = svc.assign_substitute(
        session, user, case_id, teacher_id=body.teacher_id, version=body.version, config=config
    )
    session.commit()
    return _detail(session, case)


@router.post("/{case_id}/report-done", response_model=CaseDetail)
def report_done(
    case_id: str,
    body: VersionBody,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Người thay báo hoàn thành (substitute_assigned), hoặc người điều phối xác nhận đã dạy bù (makeup_pending).
    Ai được làm tùy trạng thái nên do engine kiểm tra, không khai báo ở route."""
    case = svc.report_done(session, user, case_id, version=body.version, config=config)
    session.commit()
    return _detail(session, case)


@router.post("/{case_id}/exemption", response_model=CaseDetail)
def request_exemption(
    case_id: str,
    body: ExemptionBody,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Người được bố trí gửi lý do chính đáng để xin miễn/đổi. Người thay không được từ chối tùy ý."""
    case = svc.request_exemption(session, user, case_id, reason=body.reason, version=body.version, config=config)
    session.commit()
    return _detail(session, case)


@router.post("/{case_id}/exemption/resolve", response_model=CaseDetail)
def resolve_exemption(
    case_id: str,
    body: ResolveExemptionBody,
    user: CurrentUser = Depends(require_roles(*COORDINATORS)),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Xử lý xin miễn: option keep (giữ phân công), replace (kèm teacher_id khác) hoặc makeup (xếp dạy bù)."""
    case = svc.resolve_exemption(
        session,
        user,
        case_id,
        option=body.option,
        version=body.version,
        teacher_id=body.teacher_id,
        note=body.note,
        config=config,
    )
    session.commit()
    return _detail(session, case)


@router.post("/{case_id}/makeup", response_model=CaseDetail)
def schedule_makeup(
    case_id: str,
    body: MakeupBody,
    user: CurrentUser = Depends(require_roles(*COORDINATORS)),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Không tìm được người thay: chuyển ca sang makeup_pending (chờ dạy bù)."""
    case = svc.schedule_makeup(
        session, user, case_id, version=body.version, note=body.note, makeup_date=body.makeup_date, config=config
    )
    session.commit()
    return _detail(session, case)
