from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone

VN_TZ = timezone(timedelta(hours=7))


def now() -> datetime:
    return datetime.now(UTC)


def today() -> date:
    return datetime.now(VN_TZ).date()


def local_now() -> datetime:
    return now().astimezone(VN_TZ)
