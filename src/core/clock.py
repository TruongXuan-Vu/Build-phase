"""Ngày hiện tại theo giờ Việt Nam (UTC+7, không có giờ mùa hè). Tách ra để test thay được."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone

VN_TZ = timezone(timedelta(hours=7))


def now() -> datetime:
    return datetime.now(UTC)


def today() -> date:
    """Hôm nay theo giờ Việt Nam; dùng để xét hiệu lực ủy quyền."""
    return datetime.now(VN_TZ).date()


def local_now() -> datetime:
    """Bây giờ theo giờ Việt Nam, suy từ `now()` (test thay `now` là đổi được cả giờ lẫn ngày)."""
    return now().astimezone(VN_TZ)
