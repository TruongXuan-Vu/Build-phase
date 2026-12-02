"""Endpoint dạy thay theo giờ cho giao diện v2 (src/services/cover.py): người được phân công xác nhận / từ chối, xin
miễn, báo vắng, lớp tự học, hẹn dạy bù, "Việc cần trả lời" của giáo viên và "Tiết cần người" của tổ trưởng.

Phân công (gấp hay không) vẫn là MỘT endpoint: POST /cases/{id}/assignment.

Mỗi request chạy `sweep` trước (tự ghi đã dạy / đã dạy bù) và commit riêng phần đó, rồi mới làm việc của request.
`tenant_id` luôn lấy từ token.
"""

from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.cases import COORDINATOR, CaseDetail, _detail
from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser, get_current_user, require_roles
from src.db.base import get_session
from src.db.models import CasePeriod, SubstituteProposal
from src.services import cover as svc

router = APIRouter(prefix="/cover", tags=["cover"])


class ReasonBody(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)


class MakeupSlotBody(BaseModel):
    date: date
    period: int = Field(ge=1, le=20)


class PeriodBrief(BaseModel):
    id: str
    case_id: str
    date: date
    period: int | None
    class_id: str | None
    subject: str | None
    status: str
    makeup_date: date | None
    makeup_period: int | None


class AssignmentOut(BaseModel):
    proposal_id: str
    teacher_id: str
    respond_by: datetime | None  # trống = có hiệu lực ngay (tiết gấp, tổ trưởng giữ phân công), không cần trả lời
    confirmed_at: datetime | None
    needs_reply: bool  # còn hạn xác nhận / từ chối


class TodoOut(BaseModel):
    kind: str  # cover_assignment | makeup_unscheduled | handover_missing
    case_id: str
    period: PeriodBrief
    assignment: AssignmentOut | None = None


class ReopenedOut(BaseModel):
    kind: str  # declined | withdrawn | no_show
    reason: str | None  # lý do từ chối / xin miễn (chỉ người điều phối gọi được endpoint này)
    by: str | None
    at: datetime


class OpenPeriodOut(BaseModel):
    case_id: str
    case_version: int
    requester_id: str
    period: PeriodBrief
    phase: str  # upcoming | in_progress | finished
    urgent: bool  # tiết hôm nay chưa qua: phân công có hiệu lực ngay, không chờ xác nhận
    passed: bool  # tiết đã qua: ghi nhận lớp tự học
    starts_at: datetime
    reopened: ReopenedOut | None


class TodayPeriodOut(BaseModel):
    case_id: str
    period: PeriodBrief
    phase: str
    display: str  # upcoming | in_progress | taught | needs_cover | self_study | exemption_requested
    teacher_id: str | None
    starts_at: datetime
    ends_at: datetime | None


class SlotOut(BaseModel):
    date: date
    period: int


def _brief(p: CasePeriod) -> PeriodBrief:
    return PeriodBrief(
        id=p.id, case_id=p.case_id, date=p.date, period=p.period, class_id=p.class_id, subject=p.subject,
        status=p.status, makeup_date=p.makeup_date, makeup_period=p.makeup_period,
    )  # fmt: skip


def _assignment(prop: SubstituteProposal, needs_reply: bool) -> AssignmentOut:
    return AssignmentOut(
        proposal_id=prop.id, teacher_id=prop.teacher_id,
        respond_by=svc._aware(prop.respond_by) if prop.respond_by else None,
        confirmed_at=svc._aware(prop.confirmed_at) if prop.confirmed_at else None, needs_reply=needs_reply,
    )  # fmt: skip


def _swept(session: Session, user: CurrentUser, config: ApprovalConfig) -> None:
    svc.sweep(session, user.tenant_id, config=config)
    session.commit()


# ---------- đọc ----------


@router.get("/todo", response_model=list[TodoOut])
def my_todo(
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> list[TodoOut]:
    """ "Việc cần trả lời" của giáo viên: tiết được phân công dạy thay (ngày khác: còn hạn xác nhận / từ chối; hôm
    nay: báo ngay), tiết chưa hẹn dạy bù, tiết chưa có ghi chú bàn giao."""
    _swept(session, user, config)
    return [
        TodoOut(
            kind=i.kind,
            case_id=i.case_id,
            period=_brief(i.period),
            assignment=_assignment(i.assignment, i.needs_reply) if i.assignment else None,
        )
        for i in svc.todo(session, user)
    ]


@router.get("/open-periods", response_model=list[OpenPeriodOut])
def open_periods(
    user: CurrentUser = Depends(COORDINATOR),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> list[OpenPeriodOut]:
    """ "Tiết cần người" của tổ trưởng (ca mình điều phối), sắp theo độ gấp."""
    _swept(session, user, config)
    return [
        OpenPeriodOut(
            case_id=o.case.id,
            case_version=o.case.version,
            requester_id=o.case.requester_id,
            period=_brief(o.period),
            phase=o.phase,
            urgent=o.urgency == svc.URGENT_TODAY,
            passed=o.urgency == svc.PASSED,
            starts_at=o.start,
            reopened=ReopenedOut(**{**o.reopened, "at": svc._aware(o.reopened["at"])}) if o.reopened else None,
        )  # fmt: skip
        for o in svc.open_periods(session, user, config)
    ]


@router.get("/today", response_model=list[TodayPeriodOut])
def today(
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> list[TodayPeriodOut]:
    """Tiết dạy thay hôm nay (trong phạm vi xem được) với trạng thái theo giờ chuông."""
    _swept(session, user, config)
    return [
        TodayPeriodOut(
            case_id=x["case"].id,
            period=_brief(x["period"]),
            phase=x["phase"],
            display=x["display"],
            teacher_id=x["teacher_id"],
            starts_at=x["start"],
            ends_at=x["end"],
        )  # fmt: skip
        for x in svc.today_periods(session, user, config)
    ]


@router.get("/periods/{period_id}/makeup-options", response_model=list[SlotOut])
def makeup_options(
    period_id: str,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> list[SlotOut]:
    """Giờ dạy bù được cho tiết (giáo viên nghỉ và lớp cùng trống, sau ngày nghỉ, chưa qua)."""
    _swept(session, user, config)
    return [SlotOut(date=d, period=n) for d, n in svc.makeup_options(session, user, period_id, config)]


# ---------- ghi ----------


@router.post("/periods/{period_id}/confirm", response_model=CaseDetail)
def confirm(
    period_id: str,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Người được phân công tiết ngày khác xác nhận sẽ dạy (trước hạn `respond_by`)."""
    _swept(session, user, config)
    case = svc.confirm(session, user, period_id, config)
    session.commit()
    return _detail(session, case, user, config)


@router.post("/periods/{period_id}/decline", response_model=CaseDetail)
def decline(
    period_id: str,
    body: ReasonBody,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Người được phân công tiết ngày khác từ chối kèm lý do (trước hạn `respond_by`); tiết quay lại "Tiết cần người",
    lý do chỉ người điều phối thấy."""
    _swept(session, user, config)
    case = svc.decline(session, user, period_id, body.reason, config)
    session.commit()
    return _detail(session, case, user, config)


@router.post("/periods/{period_id}/withdraw", response_model=CaseDetail)
def withdraw(
    period_id: str,
    body: ReasonBody,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Người đã nhận dạy thay xin miễn ("có việc đột xuất") kèm lý do, trước giờ vào tiết; tiết quay lại "Tiết cần
    người" của tổ trưởng."""
    _swept(session, user, config)
    case = svc.withdraw(session, user, period_id, body.reason, config)
    session.commit()
    return _detail(session, case, user, config)


@router.post("/periods/{period_id}/no-show", response_model=CaseDetail)
def no_show(
    period_id: str,
    user: CurrentUser = Depends(COORDINATOR),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Tổ trưởng báo người dạy thay vắng (tiết hôm nay): tiết quay lại cần người để phân công gấp."""
    _swept(session, user, config)
    case = svc.no_show(session, user, period_id, config)
    session.commit()
    return _detail(session, case, user, config)


@router.post("/periods/{period_id}/self-study", response_model=CaseDetail)
def self_study(
    period_id: str,
    user: CurrentUser = Depends(COORDINATOR),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Tiết đã qua mà không có người: ghi nhận lớp tự học, tiết chuyển sang cần dạy bù."""
    _swept(session, user, config)
    case = svc.self_study(session, user, period_id, config)
    session.commit()
    return _detail(session, case, user, config)


@router.put("/periods/{period_id}/makeup-slot", response_model=PeriodBrief)
def set_makeup_slot(
    period_id: str,
    body: MakeupSlotBody,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> PeriodBrief:
    """Người nghỉ (hoặc người điều phối) hẹn hoặc đổi giờ dạy bù; hết giờ đó thì tự ghi đã dạy bù."""
    _swept(session, user, config)
    p = svc.set_makeup_slot(session, user, period_id, body.date, body.period, config)
    session.commit()
    return _brief(p)


@router.post("/sweep")
def run_sweep(
    user: CurrentUser = Depends(require_roles("admin")),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> dict:
    """Chạy tay việc tự ghi đã dạy / đã dạy bù (việc nền trong src/main.py đã chạy định kỳ; tắt nó thì cron gọi đây)."""
    result = svc.sweep(session, user.tenant_id, config=config)
    session.commit()
    return result
