"""Mọi file ghi thời khóa biểu phải lấy khóa thời khóa biểu (src/services/timetable_lock.py::lock_timetable).

Đường ghi mới quên khóa đã xảy ra nhiều lần: áp dụng/hoàn tác thay đổi dữ liệu và seed_timetable.py (sửa ở 09900fb,
9d83a12), seed_school.py nạp dữ liệu trường thật (sửa ở d20e8ee). Không khóa thì một lần nạp có thể chen giữa lúc áp
dụng hay hoàn tác thay đổi dữ liệu, hoặc lúc gắn tiết của đơn vào dòng thời khóa biểu sắp bị đóng.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WRITES_SLOTS = re.compile(r"(?<!class )\bTimetableSlot\(|\b(?:insert|update|delete)\(TimetableSlot\b")


def test_every_module_that_writes_timetable_slots_takes_the_timetable_lock():
    unlocked = [
        str(path.relative_to(ROOT))
        for folder in ("src", "scripts")
        for path in sorted((ROOT / folder).rglob("*.py"))
        if WRITES_SLOTS.search(text := path.read_text(encoding="utf-8")) and "lock_timetable(" not in text
    ]
    assert not unlocked, (
        "Ghi TimetableSlot mà không gọi lock_timetable(session, tenant_id) (src/services/timetable_lock.py) trước khi "
        "ghi, trong cùng giao dịch: " + ", ".join(unlocked)
    )
