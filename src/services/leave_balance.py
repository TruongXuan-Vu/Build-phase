"""Phép thâm niên (Bộ luật Lao động 2019 Điều 114) của #26 chưa áp dụng: hệ thống chưa có ngày vào làm, và chưa xác nhận
trường áp dụng chế độ phép năm nào cho giáo viên (giáo viên nghỉ hè thay phép năm).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.fsm import AWAITING_APPROVAL, CANCELLED, CHANGES_REQUESTED, DRAFT, REJECTED, SUBMITTED
from src.db.models import Case
from src.packs.models import Pack
from src.services.calendar import leave_working_days

PENDING_STATES = frozenset({SUBMITTED, AWAITING_APPROVAL})
NOT_COUNTED = frozenset({DRAFT, CHANGES_REQUESTED, REJECTED, CANCELLED})


@dataclass(frozen=True)
class Balance:
    leave_type: str
    leave_name: str
    year: int
    quota_days: float | None
    used_days: int
    pending_days: int
    requested_days: int

    @property
    def available_days(self) -> float | None:
        return None if self.quota_days is None else max(self.quota_days - self.used_days, 0)

    @property
    def balance_after(self) -> float | None:
        if self.quota_days is None:
            return None
        return self.quota_days - self.used_days - self.pending_days - self.requested_days

    @property
    def sufficient(self) -> bool:
        after = self.balance_after
        return after is None or after >= 0

    def summary(self) -> str:
        n = _num
        if self.quota_days is None:
            return f"{self.leave_name}: không trừ số dư phép. Năm {self.year} đã dùng {self.used_days} ngày."
        text = (
            f"{self.leave_name} năm {self.year}: hạn mức {n(self.quota_days)} ngày, đã dùng {self.used_days}, "
            f"còn {n(self.available_days or 0)}"
        )
        if self.pending_days:
            text += f" (chưa trừ {self.pending_days} ngày của đơn đang chờ duyệt)"
        if self.requested_days:
            after = self.balance_after or 0
            text += (
                f". Nếu nghỉ thêm {self.requested_days} ngày làm việc thì còn {n(after)} ngày"
                if after >= 0
                else f". Nghỉ thêm {self.requested_days} ngày làm việc sẽ vượt hạn mức {n(-after)} ngày"
            )
        return text + "."


def _num(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


def _days_in_year(c: Case, year: int, pack: Pack) -> int:
    lo, hi = max(c.date_from, date(year, 1, 1)), min(c.date_to, date(year, 12, 31))
    return leave_working_days(lo, hi, pack) if lo <= hi else 0


def balance_for(
    session: Session,
    *,
    tenant_id: str,
    user_id: str,
    leave_type: str,
    pack: Pack,
    year: int,
    requested: tuple[date, date] | None = None,
) -> Balance:
    lt = next((x for x in pack.leave_types if x.code == leave_type), None)
    if lt is None:
        raise ValueError(f"Loại nghỉ {leave_type!r} không có trong pack")
    rows = session.scalars(
        select(Case).where(
            Case.tenant_id == tenant_id,
            Case.requester_id == user_id,
            Case.leave_type == leave_type,
            Case.state.not_in(NOT_COUNTED),
            Case.date_from <= date(year, 12, 31),
            Case.date_to >= date(year, 1, 1),
        )
    ).all()
    used = sum(_days_in_year(c, year, pack) for c in rows if c.state not in PENDING_STATES)
    pending = sum(_days_in_year(c, year, pack) for c in rows if c.state in PENDING_STATES)
    asked = 0
    if requested is not None:
        lo, hi = requested
        lo, hi = max(lo, date(year, 1, 1)), min(hi, date(year, 12, 31))
        asked = leave_working_days(lo, hi, pack) if lo <= hi else 0
    return Balance(
        leave_type=lt.code,
        leave_name=lt.name,
        year=year,
        quota_days=lt.yearly_quota_days or None,
        used_days=used,
        pending_days=pending,
        requested_days=asked,
    )
