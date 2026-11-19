"""Thống kê tiết dạy thay theo người trong một năm học (đã xác nhận với trường 18/11).

CHỈ để xem và so với định mức (`substitute.workload_standard` của pack: THCS 19, tiểu học 23 tiết/tuần, 35 tuần/năm); KHÔNG
dùng để loại hay xếp hạng người thay (xếp hạng xoay vòng dùng số tiết dạy thay ở `src/services/suggestions.py`). Không ghi gì.

Ai xem được: người duyệt, người được ủy quyền, người điều phối, quản trị (như danh bạ); vai trò điều phối phạm vi tổ (tổ
trưởng) chỉ thấy người cùng tổ.
"""

from __future__ import annotations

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
    substitute_done: int  # tiết dạy thay đã báo xong trong năm học
    substitute_pending: int  # tiết đang được bố trí (chưa dạy hoặc đang xin miễn)
    timetable_periods_per_week: int  # tiết dạy chính mỗi tuần theo thời khóa biểu có hiệu lực vào ngày tính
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
    on = min(max(today, start), end)  # ngày lấy thời khóa biểu có hiệu lực

    stmt = tenant_select(User, user)
    if cfg.coordinator_scope(user.role) == "department":
        if user.department is None:
            return WorkloadStats(start, end, [])
        stmt = stmt.where(User.department == user.department)
    # vai trò phụ nằm trong cột JSON: lọc trong Python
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
        seen: set[tuple[str, int, int]] = set()  # một tiết dạy ghép nhiều lớp vẫn là một tiết của người đó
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
