"""Giờ chuông (giờ vào/ra từng tiết) và trạng thái theo giờ của một tiết. Hàm thuần, không I/O.

CHƯA CHỐT với trường: giờ chuông thật chưa có trong file thời khóa biểu. Mặc định lấy đúng `BELL` của bản thử
(prototype/ui-v2/src/data/dates.ts): tiết 1-5 buổi sáng từ 07:00, tiết 6-8 buổi chiều từ 13:30, mỗi tiết 45 phút.
Đổi bằng biến môi trường `BELL_SCHEDULE`, dạng `1=07:00-07:45;2=07:50-08:35;...` (xem src/config.py).
"""

from __future__ import annotations

from datetime import date, datetime, time

from src.core.clock import VN_TZ

DEFAULT_BELL: dict[int, tuple[time, time]] = {
    1: (time(7, 0), time(7, 45)),
    2: (time(7, 50), time(8, 35)),
    3: (time(8, 50), time(9, 35)),
    4: (time(9, 40), time(10, 25)),
    5: (time(10, 30), time(11, 15)),
    6: (time(13, 30), time(14, 15)),
    7: (time(14, 20), time(15, 5)),
    8: (time(15, 15), time(16, 0)),
}

UPCOMING, IN_PROGRESS, FINISHED = "upcoming", "in_progress", "finished"  # sắp dạy / đang dạy / đã qua


def parse_bell(spec: str) -> dict[int, tuple[time, time]]:
    """`"1=07:00-07:45;2=07:50-08:35"` -> {1: (07:00, 07:45), ...}. Chuỗi trống = DEFAULT_BELL. Sai định dạng thì ném
    ValueError (giờ chuông sai âm thầm sẽ tự ghi "đã dạy" sai giờ)."""
    if not spec.strip():
        return dict(DEFAULT_BELL)
    out: dict[int, tuple[time, time]] = {}
    for part in spec.split(";"):
        if not part.strip():
            continue
        try:
            num, span = part.split("=")
            start, end = (time.fromisoformat(x.strip()) for x in span.split("-"))
            period = int(num)
        except ValueError:
            raise ValueError(f"BELL_SCHEDULE sai định dạng ở {part!r} (cần dạng 1=07:00-07:45)") from None
        if period < 1 or end <= start:
            raise ValueError(f"BELL_SCHEDULE: tiết {part!r} phải có số >= 1 và giờ ra sau giờ vào")
        out[period] = (start, end)
    return out


def bell() -> dict[int, tuple[time, time]]:
    from src.config import get_settings

    return parse_bell(get_settings().bell_schedule)


def window(day: date, period: int, schedule: dict[int, tuple[time, time]] | None = None) -> tuple[datetime, datetime]:
    """Giờ vào và giờ ra (giờ Việt Nam, có múi giờ) của tiết `period` ngày `day`. Tiết không có trong giờ chuông thì
    coi như kéo dài cả ngày (an toàn: không tự ghi "đã dạy" trước khi hết ngày)."""
    sched = schedule if schedule is not None else bell()
    start, end = sched.get(period, (time(0, 0), time(23, 59, 59)))
    return datetime.combine(day, start, VN_TZ), datetime.combine(day, end, VN_TZ)


def phase(day: date, period: int | None, now: datetime, schedule: dict[int, tuple[time, time]] | None = None) -> str:
    """Sắp dạy / đang dạy / đã qua theo giờ chuông. Tiết đại diện (không có số tiết) xét theo cả ngày."""
    if period is None:
        today = now.astimezone(VN_TZ).date()
        return UPCOMING if day > today else IN_PROGRESS if day == today else FINISHED
    start, end = window(day, period, schedule)
    if now < start:
        return UPCOMING
    return IN_PROGRESS if now < end else FINISHED
