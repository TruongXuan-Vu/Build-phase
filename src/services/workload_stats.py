from __future__ import annotations

import statistics
from collections import Counter
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core import clock
from src.core.approval_config import ApprovalConfig
from src.core.auth import CurrentUser, tenant_select
from src.core.errors import Forbidden
from src.core.ranking import school_year_start
from src.db.models import CasePeriod, SubstituteProposal, TimetableSlot, User
from src.packs import Pack
from src.services import directory, periods, substitutes


@dataclass(frozen=True)
class WorkloadRow:
    teacher_id: str
    name: str
    department: str | None
    substitute_done: int
    substitute_pending: int
    timetable_periods_per_week: int
    standard_periods_per_week: int | None
    standard_periods_per_year: int | None


@dataclass(frozen=True)
class WorkloadStats:
    year_from: date
    year_to: date
    rows: list[WorkloadRow]


def substitute_stats(
    session: Session, user: CurrentUser, cfg: ApprovalConfig, pack: Pack, *, year: int | None = None
) -> WorkloadStats:
    if not directory.can_browse(user, cfg):
        raise Forbidden("Chỉ người duyệt, người điều phối hoặc quản trị mới xem được thống kê dạy thay")
    today = clock.today()
    start = date(year, 8, 1) if year else school_year_start(today)
    end = date(start.year + 1, 7, 31)
    on = min(max(today, start), end)

    stmt = tenant_select(User, user)
    if cfg.coordinator_scope(user.role) == "department":
        if user.department is None:
            return WorkloadStats(start, end, [])
        stmt = stmt.where(User.department == user.department)
    people = [u for u in session.scalars(stmt.order_by(User.name, User.id)) if set(u.all_roles) & set(cfg.substitute_roles)]
    ids = [u.id for u in people]

    done: Counter = Counter()
    pending: Counter = Counter()
    weekly: Counter = Counter()
    if ids:
        rows = session.execute(
            select(SubstituteProposal.teacher_id, SubstituteProposal.status)
            .join(CasePeriod, CasePeriod.id == SubstituteProposal.case_period_id)
            .where(
                SubstituteProposal.tenant_id == user.tenant_id,
                SubstituteProposal.teacher_id.in_(ids),
                SubstituteProposal.status.in_((*substitutes.ACTIVE_STATUSES, substitutes.DONE)),
                CasePeriod.date >= start,
                CasePeriod.date <= end,
            )
        )
        for tid, status in rows:
            (done if status == substitutes.DONE else pending)[tid] += 1
        slots = session.scalars(
            select(TimetableSlot).where(TimetableSlot.tenant_id == user.tenant_id, TimetableSlot.teacher_id.in_(ids))
        )
        seen: set[tuple[str, int, int]] = set()
        for s in slots:
            if periods.slot_valid_on(s, on) and (s.teacher_id, s.weekday, s.period) not in seen:
                seen.add((s.teacher_id, s.weekday, s.period))
                weekly[s.teacher_id] += 1

    std = pack.substitute.workload_standard if pack.substitute else None
    return WorkloadStats(
        start,
        end,
        [
            WorkloadRow(
                teacher_id=u.id,
                name=u.name,
                department=u.department,
                substitute_done=done[u.id],
                substitute_pending=pending[u.id],
                timetable_periods_per_week=weekly[u.id],
                standard_periods_per_week=std.periods_per_week if std else None,
                standard_periods_per_year=std.periods_per_year if std else None,
            )
            for u in people
        ],
    )


MIN_GROUP = 3


@dataclass(frozen=True)
class MySummary:
    year_from: date
    year_to: date
    done: int
    pending: int
    by_month: list[tuple[date, int]]
    group_label: str
    group_size: int
    group_mean: float | None
    group_median: float | None
    standard_per_week: int | None
    standard_per_year: int | None
    percent_of_year_standard: float | None

    @property
    def total(self) -> int:
        return self.done + self.pending


def my_summary(session: Session, user: CurrentUser, cfg: ApprovalConfig, pack: Pack) -> MySummary:
    today = clock.today()
    start = school_year_start(today)
    end = date(start.year + 1, 7, 31)
    stmt = tenant_select(User, user)
    if user.department:
        stmt = stmt.where(User.department == user.department)
    group = [u.id for u in session.scalars(stmt) if set(u.all_roles) & set(cfg.substitute_roles)]
    if user.id not in group:
        group.append(user.id)
    rows = session.execute(
        select(SubstituteProposal.teacher_id, SubstituteProposal.status, CasePeriod.date)
        .join(CasePeriod, CasePeriod.id == SubstituteProposal.case_period_id)
        .where(
            SubstituteProposal.tenant_id == user.tenant_id,
            SubstituteProposal.teacher_id.in_(group),
            SubstituteProposal.status.in_((*substitutes.ACTIVE_STATUSES, substitutes.DONE)),
            CasePeriod.date >= start,
            CasePeriod.date <= end,
        )
    ).all()
    totals: Counter = Counter()
    done = pending = 0
    month: Counter = Counter()
    for tid, status, day in rows:
        totals[tid] += 1
        if tid == user.id:
            done, pending = done + (status == substitutes.DONE), pending + (status != substitutes.DONE)
            month[(day.year, day.month)] += 1
    months, cur = [], start
    while cur <= max(today, start):
        months.append((cur, month[(cur.year, cur.month)]))
        cur = date(cur.year + (cur.month == 12), cur.month % 12 + 1, 1)
    counts = [totals[t] for t in group]
    enough = len(group) >= MIN_GROUP
    std = pack.substitute.workload_standard if pack.substitute else None
    mine = done + pending
    return MySummary(
        year_from=start,
        year_to=end,
        done=done,
        pending=pending,
        by_month=months,
        group_label=f"tổ {user.department}" if user.department else "toàn trường",
        group_size=len(group),
        group_mean=round(statistics.fmean(counts), 1) if enough else None,
        group_median=float(statistics.median(counts)) if enough else None,
        standard_per_week=std.periods_per_week if std else None,
        standard_per_year=std.periods_per_year if std else None,
        percent_of_year_standard=round(100 * mine / std.periods_per_year, 1) if std and std.periods_per_year else None,
    )
