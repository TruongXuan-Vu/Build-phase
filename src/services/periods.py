"""Tiết cần dạy thay của một ca (`CasePeriod`) và thời khóa biểu (`TimetableSlot`).

Sinh tiết khi ca được duyệt: thời khóa biểu của người nghỉ x các ngày trong [date_from, date_to] khớp thứ. Người nghỉ
không có thời khóa biểu (hoặc không có tiết nào rơi vào khoảng nghỉ) thì có MỘT tiết đại diện cả ca, để luồng bố trí
vẫn chạy và người điều phối xử lý cả ca như trước.

Định dạng thời khóa biểu (T-025, do M4 nạp): mỗi dòng `timetable_slots` là một tiết cố định hằng tuần
`{teacher_id (users.id), class_id, subject, weekday (1 = T2 ... 6 = T7), period (1, 2, 3...), room?}`.
Service này chỉ đọc; không có thuật toán xếp hạng hay gợi ý (chỗ nối ở src/services/substitutes.py).
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from src.core import period_fsm as pf
from src.core.errors import VersionConflict
from src.core.workdays import school_days
from src.db.models import Case, CasePeriod, SubstituteProposal, TimetableSlot
from src.services import substitutes


def list_periods(session: Session, case: Case) -> list[CasePeriod]:
    """Các tiết của ca theo thứ tự ngày, tiết, rồi id (tiết đại diện không có số tiết nên xếp cuối ngày)."""
    rows = session.scalars(
        select(CasePeriod).where(CasePeriod.case_id == case.id, CasePeriod.tenant_id == case.tenant_id)
    )
    return sorted(rows, key=lambda p: (p.date, p.period if p.period is not None else 10**6, p.id))


def current_proposals(session: Session, case: Case) -> dict[str, SubstituteProposal]:
    """{period_id: bản ghi bố trí hiện tại} gồm assigned, exemption_requested và done (bản mới nhất theo rank)."""
    current: dict[str, SubstituteProposal] = {}
    keep = (*substitutes.ACTIVE_STATUSES, substitutes.DONE)
    for prop in substitutes.list_proposals(session, case):
        if prop.case_period_id and prop.status in keep:
            if prop.case_period_id not in current or prop.rank > current[prop.case_period_id].rank:
                current[prop.case_period_id] = prop
    return current


def teacher_slots(session: Session, tenant_id: str, teacher_id: str) -> list[TimetableSlot]:
    return list(
        session.scalars(
            select(TimetableSlot)
            .where(TimetableSlot.tenant_id == tenant_id, TimetableSlot.teacher_id == teacher_id)
            .order_by(TimetableSlot.weekday, TimetableSlot.period, TimetableSlot.id)
        )
    )


def generate_for_case(session: Session, case: Case) -> list[CasePeriod]:
    """Sinh tiết của ca khi duyệt (gọi trong cùng giao dịch với chuyển trạng thái). Chạy lại không sinh thêm."""
    existing = list_periods(session, case)
    if existing:
        return existing
    by_weekday: dict[int, list[TimetableSlot]] = defaultdict(list)
    for slot in teacher_slots(session, case.tenant_id, case.requester_id):
        by_weekday[slot.weekday].append(slot)
    created: list[CasePeriod] = []
    for day in school_days(case.date_from, case.date_to):
        for slot in by_weekday.get(day.isoweekday(), []):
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
    if not created:  # không có thời khóa biểu (hoặc không tiết nào trong khoảng nghỉ): một tiết đại diện cả ca
        created.append(
            CasePeriod(
                id=uuid.uuid4().hex, tenant_id=case.tenant_id, case_id=case.id, date=case.date_from, status=pf.OPEN
            )
        )
    session.add_all(created)
    session.flush()
    return created


def find_conflict(session: Session, period: CasePeriod, teacher_id: str) -> str | None:
    """Lý do `teacher_id` không dạy thay được `period` (trùng lịch), hoặc None.

    Trùng khi người đó đã có tiết dạy của chính mình (thời khóa biểu) vào đúng thứ và tiết đó, hoặc đã nhận dạy thay
    một tiết khác cùng ngày và cùng số tiết. Tiết đại diện (không có số tiết) không kiểm được nên không bao giờ trùng.
    """
    if period.period is None:
        return None
    own = session.scalars(
        select(TimetableSlot.id).where(
            TimetableSlot.tenant_id == period.tenant_id,
            TimetableSlot.teacher_id == teacher_id,
            TimetableSlot.weekday == period.date.isoweekday(),
            TimetableSlot.period == period.period,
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
    return None


def _label(period: CasePeriod) -> str:
    return f"tiết {period.period} ngày {period.date.isoformat()}"


def set_status(session: Session, period: CasePeriod, from_status: str, to_status: str, **values: Any) -> None:
    """Đổi trạng thái tiết có điều kiện `status == from_status`: hai người cùng đổi một tiết thì một người thua (409)."""
    result = session.execute(
        update(CasePeriod)
        .where(CasePeriod.id == period.id, CasePeriod.tenant_id == period.tenant_id, CasePeriod.status == from_status)
        .values(status=to_status, **values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise VersionConflict("Tiết vừa được người khác thay đổi; tải lại rồi thử lại")
    session.refresh(period)
