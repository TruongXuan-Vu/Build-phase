"""Giờ chuông (giờ vào/ra từng tiết) và trạng thái theo giờ của một tiết. Hàm thuần, không I/O.

Giờ chuông thật của trường (cấu hình ở src/config.py, `BELL_*`): mỗi tiết 45 phút, nghỉ 5 phút giữa hai tiết, không có
ra chơi dài. Buổi sáng tiết 1..5 vào 06:45 (mùa đông, mặc định 01/11 tới 31/03) hoặc 07:00 (mùa hè); buổi chiều tiết
6..10 vào 14:00. Giờ chuông tính THEO NGÀY vì phụ thuộc mùa.

Tiết không có trong giờ chuông (ví dụ tiết 11) không có giờ vào/ra: `window` coi như kéo dài cả ngày (không bao giờ bị
coi là đã qua trước khi hết ngày) và việc tự ghi "đã dạy" bỏ qua tiết đó (src/services/cover.py).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from src.core.clock import VN_TZ

UPCOMING, IN_PROGRESS, FINISHED = "upcoming", "in_progress", "finished"  # sắp dạy / đang dạy / đã qua

Schedule = dict[int, tuple[time, time]]


@dataclass(frozen=True)
class BellConfig:
    morning_start_winter: time = time(6, 45)
    morning_start_summer: time = time(7, 0)
    afternoon_start: time = time(14, 0)
    period_minutes: int = 45
    break_minutes: int = 5
    morning_periods: int = 5
    afternoon_periods: int = 5
    winter_from: tuple[int, int] = (11, 1)  # (tháng, ngày), gồm cả hai đầu
    winter_to: tuple[int, int] = (3, 31)


def _parse_time(value: str, name: str) -> time:
    try:
        return time.fromisoformat(value.strip())
    except ValueError:
        raise ValueError(f"{name} sai định dạng {value!r} (cần HH:MM)") from None


def _parse_month_day(value: str, name: str) -> tuple[int, int]:
    try:
        month, day = (int(x) for x in value.strip().split("-"))
        date(2024, month, day)  # năm nhuận: chấp nhận 02-29
    except ValueError:
        raise ValueError(f"{name} sai định dạng {value!r} (cần MM-DD)") from None
    return month, day


def config_from_settings(settings=None) -> BellConfig:
    """Đọc giờ chuông từ src/config.py. Sai định dạng thì ném ValueError (giờ chuông sai âm thầm sẽ tự ghi "đã dạy"
    sai giờ)."""
    if settings is None:
        from src.config import get_settings

        settings = get_settings()
    return BellConfig(
        morning_start_winter=_parse_time(settings.bell_morning_start_winter, "BELL_MORNING_START_WINTER"),
        morning_start_summer=_parse_time(settings.bell_morning_start_summer, "BELL_MORNING_START_SUMMER"),
        afternoon_start=_parse_time(settings.bell_afternoon_start, "BELL_AFTERNOON_START"),
        period_minutes=settings.bell_period_minutes,
        break_minutes=settings.bell_break_minutes,
        morning_periods=settings.bell_morning_periods,
        afternoon_periods=settings.bell_afternoon_periods,
        winter_from=_parse_month_day(settings.bell_winter_from, "BELL_WINTER_FROM"),
        winter_to=_parse_month_day(settings.bell_winter_to, "BELL_WINTER_TO"),
    )


def is_winter(day: date, cfg: BellConfig) -> bool:
    md = (day.month, day.day)
    if cfg.winter_from <= cfg.winter_to:  # khoảng trong cùng một năm
        return cfg.winter_from <= md <= cfg.winter_to
    return md >= cfg.winter_from or md <= cfg.winter_to  # vắt qua năm mới (01/11 -> 31/03)


def _block(first: int, count: int, start: time, cfg: BellConfig) -> Schedule:
    out: Schedule = {}
    at = datetime.combine(date(2000, 1, 1), start)
    for i in range(count):
        begin = at + timedelta(minutes=i * (cfg.period_minutes + cfg.break_minutes))
        end = begin + timedelta(minutes=cfg.period_minutes)
        if end.date() != begin.date() or begin.date() != at.date():
            raise ValueError("Giờ chuông vượt quá nửa đêm: kiểm tra BELL_*")
        out[first + i] = (begin.time(), end.time())
    return out


def _schedule(morning: time, cfg: BellConfig) -> Schedule:
    out = _block(1, cfg.morning_periods, morning, cfg)
    afternoon = _block(cfg.morning_periods + 1, cfg.afternoon_periods, cfg.afternoon_start, cfg)
    if out and afternoon and min(s for s, _ in afternoon.values()) < max(e for _, e in out.values()):
        raise ValueError("Buổi chiều vào trước khi buổi sáng tan: kiểm tra BELL_*")
    out.update(afternoon)
    return out


def schedule_for(day: date, cfg: BellConfig | None = None) -> Schedule:
    """Giờ chuông của ngày `day`: {tiết: (giờ vào, giờ ra)}. Sáng tiết 1..N, chiều nối tiếp (N+1..)."""
    cfg = cfg or config_from_settings()
    return _schedule(cfg.morning_start_winter if is_winter(day, cfg) else cfg.morning_start_summer, cfg)


def check_config(cfg: BellConfig | None = None) -> None:
    """Dựng giờ chuông của CẢ HAI mùa (lúc khởi động, src/main.py): sai cấu hình thì ném ValueError ngay, không đợi tới
    mùa kia mới lỗi khi phân công hay tự ghi "đã dạy"."""
    cfg = cfg or config_from_settings()
    for morning in (cfg.morning_start_winter, cfg.morning_start_summer):
        _schedule(morning, cfg)


def bell(day: date) -> Schedule:
    """Giờ chuông của ngày `day` theo cấu hình hiện tại."""
    return schedule_for(day)


def window(day: date, period: int, schedule: Schedule | None = None) -> tuple[datetime, datetime]:
    """Giờ vào và giờ ra (giờ Việt Nam, có múi giờ) của tiết `period` ngày `day`. Tiết không có trong giờ chuông thì
    coi như kéo dài cả ngày (an toàn: không bao giờ bị coi là đã qua trước khi hết ngày)."""
    sched = schedule if schedule is not None else bell(day)
    start, end = sched.get(period, (time(0, 0), time(23, 59, 59)))
    return datetime.combine(day, start, VN_TZ), datetime.combine(day, end, VN_TZ)


def phase(day: date, period: int | None, now: datetime, schedule: Schedule | None = None) -> str:
    """Sắp dạy / đang dạy / đã qua theo giờ chuông. Tiết đại diện (không có số tiết) xét theo cả ngày."""
    if period is None:
        today = now.astimezone(VN_TZ).date()
        return UPCOMING if day > today else IN_PROGRESS if day == today else FINISHED
    start, end = window(day, period, schedule)
    if now < start:
        return UPCOMING
    return IN_PROGRESS if now < end else FINISHED


def start_of(day: date, period: int | None, schedule: Schedule | None = None) -> datetime:
    """Giờ vào tiết; tiết đại diện (không có số tiết) và tiết ngoài giờ chuông tính từ 00:00 ngày đó."""
    if period is None:
        return datetime.combine(day, time(0, 0), VN_TZ)
    return window(day, period, schedule)[0]


def reply_deadline(day: date, period: int | None, now: datetime, hours: float | None = None) -> datetime | None:
    """Hạn người được phân công xác nhận hoặc từ chối: `COVER_DECLINE_HOURS` trước giờ vào tiết. Tiết hôm nay (gấp)
    luôn None, dù N giờ nhỏ thế nào; hạn đã qua lúc phân công (tiết sắp tới gần hơn N giờ) cũng None: phân công có hiệu
    lực ngay, không chờ trả lời."""
    if day <= now.astimezone(VN_TZ).date():
        return None
    if hours is None:
        from src.config import get_settings

        hours = get_settings().cover_decline_hours
    deadline = start_of(day, period) - timedelta(hours=hours)
    return deadline if deadline > now else None
