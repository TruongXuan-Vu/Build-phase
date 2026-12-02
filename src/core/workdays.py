from __future__ import annotations

from collections.abc import Collection
from datetime import date, timedelta


def working_days(date_from: date, date_to: date, holidays: Collection[date] = frozenset()) -> int:
    if date_to < date_from:
        raise ValueError("date_to phải >= date_from")
    span = (date_to - date_from).days + 1
    return sum(1 for d in (date_from + timedelta(days=i) for i in range(span)) if d.weekday() < 5 and d not in holidays)


def school_days(
    date_from: date, date_to: date, holidays: Collection[date] = frozenset(), *, saturday: bool = True
) -> list[date]:
    if date_to < date_from:
        raise ValueError("date_to phải >= date_from")
    last_weekday = 5 if saturday else 4
    span = (date_to - date_from).days + 1
    days = (date_from + timedelta(days=i) for i in range(span))
    return [d for d in days if d.weekday() <= last_weekday and d not in holidays]
