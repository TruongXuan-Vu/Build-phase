"""Endpoint dạy thay theo giờ cho giao diện v2 (src/services/cover.py): lời nhờ, xin miễn, báo vắng, lớp tự học, hẹn
dạy bù, "Việc cần trả lời" của giáo viên và "Tiết cần người" của tổ trưởng.

Mỗi request chạy `sweep` trước (tự ghi đã dạy / đã dạy bù / lời nhờ quá hạn) và commit riêng phần đó, rồi mới làm việc
của request. `tenant_id` luôn lấy từ token.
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
from src.db.models import CasePeriod, CoverRequest
from src.services import cover as svc

router = APIRouter(prefix="/cover", tags=["cover"])


class AskBody(BaseModel):
    period_id: str = Field(min_length=1, max_length=64)
    teacher_id: str = Field(min_length=1, max_length=64)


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


class RequestOut(BaseModel):
    id: str
    case_id: str
    case_period_id: str
    teacher_id: str
    requested_by: str
    status: str  # pending | accepted | declined | expired
    reason: str | None
    deadline_at: datetime
    created_at: datetime
    responded_at: datetime | None


class TodoOut(BaseModel):
    kind: str  # cover_request | makeup_unscheduled | handover_missing
    case_id: str
    period: PeriodBrief
    request: RequestOut | None = None


class ReopenedOut(BaseModel):
    kind: str  # declined | expired | withdrawn | no_show
    reason: str | None  # lý do không nhận / xin miễn
    by: str | None
    at: datetime


class OpenPeriodOut(BaseModel):
    case_id: str
    case_version: int
    requester_id: str
    period: PeriodBrief
    phase: str  # upcoming | in_progress | finished
    urgent: bool  # tiết hôm nay chưa qua: phân công thẳng
    passed: bool  # tiết đã qua: ghi nhận lớp tự học
    starts_at: datetime
    pending_request: RequestOut | None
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


def _request(r: CoverRequest) -> RequestOut:
    return RequestOut(
        id=r.id, case_id=r.case_id, case_period_id=r.case_period_id, teacher_id=r.teacher_id,
        requested_by=r.requested_by, status=r.status, reason=r.reason, deadline_at=svc._aware(r.deadline_at),
        created_at=svc._aware(r.created_at), responded_at=svc._aware(r.responded_at) if r.responded_at else None,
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
    """ "Việc cần trả lời" của giáo viên: lời nhờ dạy thay chờ trả lời, tiết chưa hẹn dạy bù, tiết chưa có ghi chú
    bàn giao."""
    _swept(session, user, config)
    return [
        TodoOut(
            kind=i.kind, case_id=i.case_id, period=_brief(i.period), request=_request(i.request) if i.request else None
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
            pending_request=_request(o.request) if o.request else None,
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


@router.post("/requests", response_model=RequestOut, status_code=201)
def ask(
    body: AskBody,
    user: CurrentUser = Depends(COORDINATOR),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> RequestOut:
    """Tổ trưởng gửi lời nhờ dạy thay một tiết chưa gấp (tiết hôm nay thì phân công thẳng qua /cases/{id}/assignment)."""
    _swept(session, user, config)
    req = svc.ask(session, user, body.period_id, body.teacher_id, config)
    session.commit()
    return _request(req)


@router.post("/requests/{request_id}/accept", response_model=CaseDetail)
def accept(
    request_id: str,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Người được nhờ nhận dạy thay tiết đó."""
    _swept(session, user, config)
    case = svc.accept(session, user, request_id, config)
    session.commit()
    return _detail(session, case, user, config)


@router.post("/requests/{request_id}/decline", response_model=RequestOut)
def decline(
    request_id: str,
    body: ReasonBody,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> RequestOut:
    """Người được nhờ không nhận, kèm lý do; tiết quay lại "Tiết cần người"."""
    _swept(session, user, config)
    req = svc.decline(session, user, request_id, body.reason)
    session.commit()
    return _request(req)


@router.post("/periods/{period_id}/withdraw", response_model=CaseDetail)
def withdraw(
    period_id: str,
    body: ReasonBody,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    config: ApprovalConfig = Depends(get_approval_config),
) -> CaseDetail:
    """Người đã nhận dạy thay xin miễn kèm lý do; tiết quay lại "Tiết cần người" của tổ trưởng."""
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
    """Cho lịch chạy nền (cron) gọi định kỳ: tự ghi đã dạy / đã dạy bù / lời nhờ quá hạn."""
    result = svc.sweep(session, user.tenant_id, config=config)
    session.commit()
    return result
