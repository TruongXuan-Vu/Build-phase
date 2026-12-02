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
    pass


@dataclass(frozen=True)
class Holiday:
    day: date
    name: str


def _resolve(source: str) -> Path:
    p = Path(source)
    return p if p.is_absolute() else PROJECT_ROOT / p


@lru_cache(maxsize=8)
def _read(path: str, mtime_ns: int) -> tuple[Holiday, ...]:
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
    return working_days(date_from, date_to, holidays(pack))


def teaching_days(date_from: date, date_to: date, pack: Pack | None = None) -> list[date]:
    return school_days(date_from, date_to, holidays(pack))


def holidays_in(date_from: date, date_to: date, pack: Pack | None = None) -> list[Holiday]:
    return [h for h in holiday_list(pack) if date_from <= h.day <= date_to]
