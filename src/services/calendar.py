"""Lịch nghỉ lễ của pack (T-022) và phép đếm ngày dùng chung cho cả hệ thống.

Pack khai báo `holidays.source` (CSV `date,name`, đường dẫn tương đối tính từ gốc repo). Mọi nơi đếm ngày làm việc của
đơn (thẻ, API, tool của Trợ lý) và sinh tiết cần dạy thay từ thời khóa biểu đều đi qua đây, để chỉ có MỘT cách đếm
(C-03 của #26 dùng lại `src.core.workdays`).

Pack không có khối `holidays`, hoặc file chưa có, thì coi như không có ngày lễ (ghi cảnh báo một lần) thay vì làm hỏng
việc tạo đơn. File sai định dạng thì ném `HolidayFileError` ngay: lịch lễ sai âm thầm nguy hiểm hơn là báo lỗi.
"""

from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

from src.core.workdays import school_days, working_days
from src.packs.loader import PROJECT_ROOT
from src.packs.models import Pack

log = logging.getLogger(__name__)


class HolidayFileError(ValueError):
    """File lịch lễ đọc được nhưng sai định dạng."""


@dataclass(frozen=True)
class Holiday:
    day: date
    name: str


def _resolve(source: str) -> Path:
    p = Path(source)
    return p if p.is_absolute() else PROJECT_ROOT / p


@lru_cache(maxsize=8)
def _read(path: str, mtime_ns: int) -> tuple[Holiday, ...]:  # mtime trong khóa cache: sửa file thì đọc lại
    rows: list[Holiday] = []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or "date" not in reader.fieldnames:
            raise HolidayFileError(f"{path}: thiếu cột 'date' (định dạng: date,name)")
        for n, row in enumerate(reader, start=2):
            raw = (row.get("date") or "").strip()
            if not raw:
                continue
            try:
                day = date.fromisoformat(raw)
            except ValueError:
                raise HolidayFileError(f"{path} dòng {n}: ngày phải là YYYY-MM-DD (nhận {raw!r})") from None
            rows.append(Holiday(day, (row.get("name") or "").strip()))
    return tuple(sorted(rows, key=lambda h: h.day))


_warned: set[str] = set()


def holiday_list(pack: Pack | None = None) -> tuple[Holiday, ...]:
    """Các ngày lễ của pack (đang dùng nếu không truyền), tăng dần."""
    if pack is None:
        from src.packs import get_pack

        pack = get_pack()
    if pack.holidays is None:
        return ()
    path = _resolve(pack.holidays.source)
    try:
        mtime = path.stat().st_mtime_ns
    except FileNotFoundError:
        if str(path) not in _warned:
            _warned.add(str(path))
            log.warning("Không thấy file lịch lễ %s: đếm ngày làm việc không trừ ngày lễ", pack.holidays.source)
        return ()
    return _read(str(path), mtime)


def holidays(pack: Pack | None = None) -> frozenset[date]:
    return frozenset(h.day for h in holiday_list(pack))


def leave_working_days(date_from: date, date_to: date, pack: Pack | None = None) -> int:
    """Số ngày làm việc của khoảng nghỉ (T2-T6, trừ ngày lễ của pack), gồm cả hai đầu."""
    return working_days(date_from, date_to, holidays(pack))


def teaching_days(date_from: date, date_to: date, pack: Pack | None = None) -> list[date]:
    """Các ngày có thể có tiết (T2-T7, trừ Chủ nhật và ngày lễ của pack), để sinh tiết cần dạy thay."""
    return school_days(date_from, date_to, holidays(pack))


def holidays_in(date_from: date, date_to: date, pack: Pack | None = None) -> list[Holiday]:
    """Ngày lễ rơi vào khoảng nghỉ (để báo người dùng vì sao số ngày ít hơn số ngày lịch)."""
    return [h for h in holiday_list(pack) if date_from <= h.day <= date_to]
