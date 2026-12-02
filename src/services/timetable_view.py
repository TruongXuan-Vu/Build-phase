from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, timedelta

from sqlalchemy import Select, and_, or_, select
from sqlalchemy.orm import Session

from src.core import bell, clock
from src.core import period_fsm as pf
from src.core.approval_config import ApprovalConfig
from src.core.auth import CurrentUser, tenant_select
from src.core.errors import ValidationFailed
from src.core.fsm import AWAITING_APPROVAL, COMPLETED, RETURNED, SUBMITTED
from src.core.labels import fmt_day_month
from src.db.models import Case, CasePeriod, SubstituteProposal, TimetableSlot, User
from src.models.timetable import (
    ChangeKind,
    ChangeOut,
    ChangeStatus,
    DayOut,
    LeaveTypeOut,
    PeriodDef,
    RoleOut,
    SchoolOut,
    SlotOut,
    WeekOut,
)
from src.packs.models import Pack
from src.services import cases as case_svc
from src.services import periods, substitutes
from src.services.calendar import holidays_in
from src.services.directory import names_by_id
from src.services.llm import llm_enabled

BEFORE_APPROVAL = frozenset({SUBMITTED, AWAITING_APPROVAL, RETURNED})
APPROVED = pf.POST_APPROVAL_STATES | {COMPLETED}
DEFAULT_WEEKDAYS = (1, 2, 3, 4, 5)


def _period_defs(day: date, numbers: Iterable[int]) -> list[PeriodDef]:
    cfg = bell.config_from_settings()
    schedule = bell.schedule_for(day, cfg)
    out = []
    for n in sorted(set(numbers) or schedule):
        start, end = bell.window(day, n, schedule)
        morning = n <= cfg.morning_periods
        in_session = n if morning else n - cfg.morning_periods
        out.append(
            PeriodDef(
                period=n,
                session="morning" if morning else "afternoon",
                label=f"Tiết {in_session}" if morning else f"Chiều · Tiết {in_session}",
                short=str(in_session) if morning else f"C{in_session}",
                starts_at=f"{start:%H:%M}",
                ends_at=f"{end:%H:%M}",
            )
        )
    return out


def _class_order(class_id: str) -> list[tuple[int, str]]:
    return [(int(x), "") if x.isdecimal() else (-1, x) for x in re.split(r"(\d+)", class_id) if x]


def school(session: Session, user: CurrentUser, cfg: ApprovalConfig, pack: Pack) -> SchoolOut:
    now = clock.local_now()
    today = now.date()
    used = session.execute(
        select(TimetableSlot.class_id, TimetableSlot.weekday, TimetableSlot.period)
        .where(
            TimetableSlot.tenant_id == user.tenant_id,
            or_(TimetableSlot.valid_to.is_(None), TimetableSlot.valid_to >= today),
        )
        .distinct()
    ).all()
    return SchoolOut(
        name=pack.name,
        now=now,
        today=today,
        days=sorted({r.weekday for r in used} or DEFAULT_WEEKDAYS),
        periods=_period_defs(today, (r.period for r in used)),
        classes=sorted({r.class_id for r in used}, key=_class_order),
        leave_types=[LeaveTypeOut(code=lt.code, name=lt.name) for lt in pack.leave_types],
        roles=[RoleOut(code=code, label=cfg.role_label(code)) for code in pack.roles],
        assistant_enabled=llm_enabled(),
    )


def week(
    session: Session,
    user: CurrentUser,
    cfg: ApprovalConfig,
    *,
    week_of: date,
    class_id: str | None = None,
    teacher_id: str | None = None,
) -> WeekOut:
    if (class_id is None) == (teacher_id is None):
        raise ValidationFailed("Chọn đúng một trong class_id và teacher_id", fields=["class_id", "teacher_id"])
    monday = week_of - timedelta(days=week_of.weekday())
    sunday = monday + timedelta(days=6)
    in_week = (
        TimetableSlot.tenant_id == user.tenant_id,
        TimetableSlot.valid_from <= sunday,
        or_(TimetableSlot.valid_to.is_(None), TimetableSlot.valid_to >= monday),
    )
    used = session.execute(select(TimetableSlot.weekday, TimetableSlot.period).where(*in_week).distinct()).all()
    holidays = {h.day: h.name or "Nghỉ lễ" for h in holidays_in(monday, sunday)}
    whose = TimetableSlot.class_id == class_id if class_id is not None else TimetableSlot.teacher_id == teacher_id
    slots = [
        (day, slot)
        for slot in session.scalars(select(TimetableSlot).where(*in_week, whose))
        for day in [monday + timedelta(days=slot.weekday - 1)]
        if periods.slot_valid_on(slot, day) and day not in holidays
    ]
    changes = _changes(session, user, cfg, monday, sunday, class_id=class_id, teacher_id=teacher_id)

    people = {s.teacher_id for _, s in slots} | {t for c in changes for t in (c.absent_id, c.teacher_id) if t}
    names = names_by_id(session, user.tenant_id, people)
    days = {monday + timedelta(days=w - 1) for w in ({r.weekday for r in used} or DEFAULT_WEEKDAYS)}
    return WeekOut(
        week_start=monday,
        days=[DayOut(date=d, holiday=holidays.get(d)) for d in sorted(days | {c.day for c in changes})],
        periods=_period_defs(monday, [*(r.period for r in used), *(c.period for c in changes)]),
        slots=[
            SlotOut(
                slot_id=s.id,
                date=day,
                period=s.period,
                class_id=s.class_id,
                subject=s.subject,
                teacher_id=s.teacher_id,
                teacher_name=names[s.teacher_id],
            )
            for day, s in sorted(slots, key=lambda x: (x[0], x[1].period, x[1].class_id, x[1].teacher_id))
        ],
        changes=[c.out(names) for c in sorted(changes, key=lambda c: (c.day, c.period, c.row.id, c.kind))],
    )


@dataclass(frozen=True)
class _Change:
    row: CasePeriod
    absent_id: str
    day: date
    period: int
    kind: ChangeKind
    status: ChangeStatus
    label: str
    teacher_id: str | None = None

    def out(self, names: dict[str, str]) -> ChangeOut:
        name = names[self.teacher_id] if self.teacher_id else None
        return ChangeOut(
            case_id=self.row.case_id,
            period_id=self.row.id,
            date=self.day,
            period=self.period,
            class_id=self.row.class_id or "",
            subject=self.row.subject or "",
            kind=self.kind,
            status=self.status,
            absent_teacher_id=self.absent_id,
            absent_teacher_name=names[self.absent_id],
            teacher_id=self.teacher_id,
            teacher_name=name,
            label=self.label.format(name=name),
        )


def _changes(
    session: Session,
    user: CurrentUser,
    cfg: ApprovalConfig,
    monday: date,
    sunday: date,
    *,
    class_id: str | None,
    teacher_id: str | None,
) -> list[_Change]:
    query = _periods_touching(user, monday, sunday, class_id=class_id, teacher_id=teacher_id)
    # Giữ User trong `rows`: sees_plan lấy người xin nghỉ bằng session.get, có sẵn trong phiên thì không thêm truy vấn.
    rows = session.execute(query).all()
    if not rows:
        return []
    proposals = session.scalars(
        tenant_select(SubstituteProposal, user)
        .where(SubstituteProposal.case_period_id.in_([p.id for p, _, _ in rows]))
        .order_by(SubstituteProposal.rank)
    ).all()
    planned = {x.case_period_id: x.teacher_id for x in proposals if x.status == substitutes.PLANNED}
    current = {x.case_period_id: x.teacher_id for x in proposals if x.status in substitutes.VISIBLE_STATUSES}
    cases = {case.id: case for _, case, _ in rows}
    plan_visible = {i: case_svc.sees_plan(session, user, case, cfg) for i, case in cases.items()}

    found: list[_Change] = []
    for p, case, _ in rows:
        own = case.requester_id == user.id
        cell = _cell(p, case, current.get(p.id), planned.get(p.id), own=own, sees_plan=plan_visible[case.id])
        if cell is None:
            continue
        found.append(cell)
        if cell.kind == "self_study" and p.makeup_date is not None and p.makeup_period is not None:
            label = f"Dạy bù tiết ngày {fmt_day_month(p.date)}"
            found.append(
                replace(
                    cell,
                    day=p.makeup_date,
                    period=p.makeup_period,
                    kind="makeup",
                    label=label,
                    teacher_id=case.requester_id,
                )
            )
    return [
        c
        for c in found
        if monday <= c.day <= sunday and (teacher_id is None or teacher_id in (c.absent_id, c.teacher_id))
    ]


def _periods_touching(
    user: CurrentUser, monday: date, sunday: date, *, class_id: str | None, teacher_id: str | None
) -> Select:
    q = (
        select(CasePeriod, Case, User)
        .join(Case, Case.id == CasePeriod.case_id)
        .join(User, User.id == Case.requester_id)
        .where(
            CasePeriod.tenant_id == user.tenant_id,
            Case.state.in_(BEFORE_APPROVAL | APPROVED),
            CasePeriod.period.is_not(None),
            or_(
                CasePeriod.date.between(monday, sunday),
                and_(CasePeriod.makeup_date.between(monday, sunday), CasePeriod.makeup_period.is_not(None)),
            ),
        )
    )
    if class_id is not None:
        return q.where(CasePeriod.class_id == class_id)
    standing_in = select(SubstituteProposal.case_period_id).where(
        SubstituteProposal.tenant_id == user.tenant_id,
        SubstituteProposal.teacher_id == teacher_id,
        SubstituteProposal.status.in_((*substitutes.VISIBLE_STATUSES, substitutes.PLANNED)),
    )
    return q.where(or_(Case.requester_id == teacher_id, CasePeriod.id.in_(standing_in)))


def _cell(
    p: CasePeriod, case: Case, current: str | None, planned: str | None, *, own: bool, sees_plan: bool
) -> _Change | None:
    """Ô ở ngày nghỉ như người xem này được thấy; None khi họ chưa được biết tiết này có thay đổi."""

    def cell(kind: ChangeKind, status: ChangeStatus, label: str, teacher_id: str | None = None) -> _Change:
        return _Change(p, case.requester_id, p.date, p.period, kind, status, label, teacher_id)

    if case.state in BEFORE_APPROVAL or p.status == pf.OPEN:
        if sees_plan and planned:
            return cell("substitute", "proposed", "Giữ lại, đề xuất {name}" if p.held else "Đề xuất {name}", planned)
        if not (sees_plan or own):
            return None
        if case.state in BEFORE_APPROVAL:
            return cell("leave", "pending", "Chờ duyệt")
        return cell("leave", "pending", "Giữ lại, chờ bố trí" if p.held and sees_plan else "Chờ bố trí")
    if p.status == pf.MAKEUP or current is None:
        when = f", dạy bù {fmt_day_month(p.makeup_date)}" if p.makeup_date else ""
        return cell("self_study", "committed", f"Lớp tự học{when}")
    asking_out = p.status == pf.EXEMPTION_REQUESTED_PERIOD and (sees_plan or own)
    return cell("substitute", "committed", "{name} dạy thay" + (", đang xin miễn" if asking_out else ""), current)
