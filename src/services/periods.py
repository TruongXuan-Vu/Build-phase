from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date
from typing import Any

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from src.core import period_fsm as pf
from src.core.errors import VersionConflict
from src.core.fsm import AWAITING_APPROVAL, RETURNED
from src.db.models import Case, CasePeriod, LessonHandover, SubstituteProposal, TimetableSlot
from src.services import substitutes
from src.services.calendar import teaching_days
from src.services.timetable_lock import lock_timetable

LEAVE_IGNORED_STATES = ("draft", "rejected", "cancelled")


def list_periods(session: Session, case: Case) -> list[CasePeriod]:
    rows = session.scalars(
        select(CasePeriod).where(CasePeriod.case_id == case.id, CasePeriod.tenant_id == case.tenant_id)
    )
    return sorted(rows, key=lambda p: (p.date, p.period if p.period is not None else 10**6, p.id))


def current_proposals(session: Session, case: Case) -> dict[str, SubstituteProposal]:
    current: dict[str, SubstituteProposal] = {}
    keep = (*substitutes.ACTIVE_STATUSES, substitutes.DONE)
    for prop in substitutes.list_proposals(session, case):
        if prop.case_period_id and prop.status in keep:
            if prop.case_period_id not in current or prop.rank > current[prop.case_period_id].rank:
                current[prop.case_period_id] = prop
    return current


def slot_valid_on(slot: TimetableSlot, day: date) -> bool:
    return slot.valid_from <= day and (slot.valid_to is None or day <= slot.valid_to)


def teacher_slots(session: Session, tenant_id: str, teacher_id: str) -> list[TimetableSlot]:
    return list(
        session.scalars(
            select(TimetableSlot)
            .where(TimetableSlot.tenant_id == tenant_id, TimetableSlot.teacher_id == teacher_id)
            .order_by(TimetableSlot.weekday, TimetableSlot.period, TimetableSlot.id)
        )
    )


def _lesson(p: CasePeriod) -> tuple:
    return (p.date, p.period, p.class_id, p.subject)


def regenerate_for_case(session: Session, case: Case) -> list[CasePeriod]:
    """Gửi lại đơn đã sửa: giữ tiết còn trùng ngày, tiết, lớp, môn (kèm ghi chú bàn giao), bỏ tiết thừa, thêm tiết thiếu."""
    wanted = {_lesson(p): p for p in _build_for_case(session, case)}
    old = list_periods(session, case)
    _delete_periods(session, [p for p in old if _lesson(p) not in wanted])
    for p in old:
        if (same := wanted.pop(_lesson(p), None)) is not None:
            p.slot_id = same.slot_id
    session.add_all(wanted.values())
    session.flush()
    return list_periods(session, case)


def generate_for_case(session: Session, case: Case) -> list[CasePeriod]:
    if existing := list_periods(session, case):
        return existing
    created = _build_for_case(session, case)
    session.add_all(created)
    session.flush()
    return created


def _build_for_case(session: Session, case: Case) -> list[CasePeriod]:
    lock_timetable(session, case.tenant_id)
    by_weekday: dict[int, list[TimetableSlot]] = defaultdict(list)
    for slot in teacher_slots(session, case.tenant_id, case.requester_id):
        by_weekday[slot.weekday].append(slot)
    created: list[CasePeriod] = []
    for day in teaching_days(case.date_from, case.date_to):
        for slot in by_weekday.get(day.isoweekday(), []):
            if not slot_valid_on(slot, day):
                continue
            created.append(
                CasePeriod(
                    id=uuid.uuid4().hex,
                    tenant_id=case.tenant_id,
                    case_id=case.id,
                    date=day,
                    slot_id=slot.id,
                    class_id=slot.class_id,
                    subject=slot.subject,
                    period=slot.period,
                    status=pf.OPEN,
                )
            )
    if not created:
        created.append(
            CasePeriod(
                id=uuid.uuid4().hex, tenant_id=case.tenant_id, case_id=case.id, date=case.date_from, status=pf.OPEN
            )
        )
    return created


def _delete_periods(session: Session, rows: list[CasePeriod]) -> None:
    ids = [p.id for p in rows]
    for model in (SubstituteProposal, LessonHandover):
        for row in session.scalars(select(model).where(model.case_period_id.in_(ids))):
            session.delete(row)
    session.flush()
    for p in rows:
        session.delete(p)
    session.flush()


def discard_for_case(session: Session, case: Case, *, keep_noted: bool = False) -> int:
    rows = list_periods(session, case)
    if not rows:
        return 0
    if any(p.status != pf.OPEN for p in rows):
        raise VersionConflict("Ca đã có tiết được bố trí; tải lại rồi thử lại")
    for prop in session.scalars(
        select(SubstituteProposal).where(SubstituteProposal.case_period_id.in_([p.id for p in rows]))
    ):
        session.delete(prop)
    session.flush()
    if keep_noted:
        noted = set(session.scalars(select(LessonHandover.case_period_id).where(LessonHandover.case_id == case.id)))
        rows = [p for p in rows if p.id not in noted]
    _delete_periods(session, rows)
    return len(rows)


def find_conflict(session: Session, period: CasePeriod, teacher_id: str) -> str | None:
    on_leave = find_leave_conflict(session, period, teacher_id)
    if on_leave is not None:
        return on_leave
    if period.period is None:
        return None
    own = session.scalars(
        select(TimetableSlot.id).where(
            TimetableSlot.tenant_id == period.tenant_id,
            TimetableSlot.teacher_id == teacher_id,
            TimetableSlot.weekday == period.date.isoweekday(),
            TimetableSlot.period == period.period,
            TimetableSlot.valid_from <= period.date,
            or_(TimetableSlot.valid_to.is_(None), TimetableSlot.valid_to >= period.date),
        )
    ).first()
    if own is not None:
        return f"đã có tiết dạy của mình vào {_label(period)}"
    other = session.scalars(
        select(CasePeriod.id)
        .join(SubstituteProposal, SubstituteProposal.case_period_id == CasePeriod.id)
        .where(
            CasePeriod.tenant_id == period.tenant_id,
            CasePeriod.id != period.id,
            CasePeriod.date == period.date,
            CasePeriod.period == period.period,
            SubstituteProposal.teacher_id == teacher_id,
            SubstituteProposal.status.in_(substitutes.ACTIVE_STATUSES),
        )
    ).first()
    if other is not None:
        return f"đã nhận dạy thay một tiết khác vào {_label(period)}"
    makeup = session.scalars(
        select(CasePeriod.id)
        .join(Case, Case.id == CasePeriod.case_id)
        .where(
            CasePeriod.tenant_id == period.tenant_id,
            CasePeriod.id != period.id,
            CasePeriod.status == pf.MAKEUP,
            CasePeriod.makeup_date == period.date,
            CasePeriod.makeup_period == period.period,
            Case.requester_id == teacher_id,
        )
    ).first()
    if makeup is not None:
        return f"đã hẹn dạy bù một tiết của mình vào {_label(period)}"
    return None


def find_leave_conflict(session: Session, period: CasePeriod, teacher_id: str) -> str | None:
    other = session.scalars(
        select(Case)
        .where(
            Case.tenant_id == period.tenant_id,
            Case.requester_id == teacher_id,
            Case.id != period.case_id,
            Case.state.not_in(LEAVE_IGNORED_STATES),
            Case.date_from <= period.date,
            Case.date_to >= period.date,
        )
        .order_by(Case.date_from, Case.id)
    ).first()
    if other is None:
        return None
    return (
        f"đang nghỉ từ {other.date_from.isoformat()} đến {other.date_to.isoformat()} (ca {other.id}), "
        f"trùng {_label(period)}"
    )


def duties_on(session: Session, tenant_id: str, teacher_id: str, date_from: date, date_to: date) -> list[CasePeriod]:
    """Tiết ngoài thời khóa biểu mà người này phải đứng lớp: dạy thay đang nhận và dạy bù đã hẹn."""
    covering = (
        select(SubstituteProposal.case_period_id)
        .where(
            SubstituteProposal.tenant_id == tenant_id,
            SubstituteProposal.teacher_id == teacher_id,
            SubstituteProposal.status.in_(substitutes.ACTIVE_STATUSES),
        )
        .scalar_subquery()
    )
    rows = session.scalars(
        select(CasePeriod)
        .join(Case, Case.id == CasePeriod.case_id)
        .where(
            CasePeriod.tenant_id == tenant_id,
            Case.state.in_(pf.POST_APPROVAL_STATES),
            or_(
                and_(
                    CasePeriod.id.in_(covering),
                    CasePeriod.status.in_((pf.ASSIGNED, pf.EXEMPTION_REQUESTED_PERIOD)),
                    CasePeriod.date.between(date_from, date_to),
                ),
                and_(
                    Case.requester_id == teacher_id,
                    CasePeriod.status == pf.MAKEUP,
                    CasePeriod.makeup_date.between(date_from, date_to),
                ),
            ),
        )
    )
    return sorted(rows, key=lambda p: (*_duty_time(p), p.id))


def _duty_time(p: CasePeriod) -> tuple[date, int]:
    return (p.makeup_date, p.makeup_period or 0) if p.status == pf.MAKEUP else (p.date, p.period or 0)


LEAVE_PENDING_DENIED = "Bạn đã xin nghỉ ngày này, đơn đang chờ duyệt"


def pending_leaves(session: Session, tenant_id: str, teacher_id: str) -> list[Case]:
    """Đơn nghỉ người này đã gửi mà chưa có quyết định."""
    return list(
        session.scalars(
            select(Case).where(
                Case.tenant_id == tenant_id, Case.requester_id == teacher_id, Case.state.in_((AWAITING_APPROVAL, RETURNED))
            )
        )
    )


def on_pending_leave(period: CasePeriod, leaves: list[Case]) -> bool:
    return any(c.date_from <= period.date <= c.date_to for c in leaves)


def duties_warning(duties: list[CasePeriod]) -> str | None:
    if not duties:
        return None
    then = []
    if any(p.status != pf.MAKEUP for p in duties):
        then.append("tiết dạy thay về lại tổ trưởng để tìm người khác")
    if any(p.status == pf.MAKEUP for p in duties):
        then.append("giờ dạy bù phải hẹn lại")
    return f"Đang nhận {'; '.join(duty_text(p) for p in duties)}. Đơn được duyệt thì {', '.join(then)}"


def duty_text(p: CasePeriod) -> str:
    day, number = _duty_time(p)
    parts = ["dạy bù" if p.status == pf.MAKEUP else "dạy thay", f"tiết {number}" if number else ""]
    parts += [f"lớp {p.class_id}" if p.class_id else "", f"ngày {day:%d/%m/%Y}"]
    return " ".join(x for x in parts if x)


def period_label(period: CasePeriod) -> str:
    return _label(period)


def _label(period: CasePeriod) -> str:
    if period.period is None:
        return f"ngày {period.date.isoformat()}"
    return f"tiết {period.period} ngày {period.date.isoformat()}"


def set_status(session: Session, period: CasePeriod, from_status: str, to_status: str, **values: Any) -> None:
    result = session.execute(
        update(CasePeriod)
        .where(CasePeriod.id == period.id, CasePeriod.tenant_id == period.tenant_id, CasePeriod.status == from_status)
        .values(status=to_status, **values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise VersionConflict("Tiết vừa được người khác thay đổi; tải lại rồi thử lại")
    session.refresh(period)
