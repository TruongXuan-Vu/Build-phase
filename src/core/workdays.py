"""Đếm ngày làm việc của một khoảng nghỉ.

Tạm thời: chỉ trừ thứ Bảy và Chủ nhật; chưa trừ ngày lễ (cần bảng Holiday theo docs/ontology.md).
Truyền `holidays` khi đã có nguồn dữ liệu lễ.
"""

from __future__ import annotations

from collections.abc import Collection
from datetime import date, timedelta


def working_days(date_from: date, date_to: date, holidays: Collection[date] = frozenset()) -> int:
    """Số ngày làm việc (T2-T6, không phải ngày lễ) trong [date_from, date_to], gồm cả hai đầu."""
    if date_to < date_from:
        raise ValueError("date_to phải >= date_from")
    span = (date_to - date_from).days + 1
    return sum(1 for d in (date_from + timedelta(days=i) for i in range(span)) if d.weekday() < 5 and d not in holidays)


def school_days(
    date_from: date, date_to: date, holidays: Collection[date] = frozenset(), *, saturday: bool = True
) -> list[date]:
    """Các ngày có thể có tiết học trong [date_from, date_to], gồm cả hai đầu, theo thứ tự tăng dần.

    Dùng để sinh tiết cần dạy thay từ thời khóa biểu. Khác `working_days` (đếm ngày làm việc để hiển thị, chỉ T2-T6):
    thời khóa biểu cho phép tiết vào thứ Bảy (`weekday` 6), nên mặc định tính cả thứ Bảy; ngày nào không có tiết
    trong thời khóa biểu thì không sinh tiết. Chủ nhật và ngày lễ luôn bị loại.
    """
    if date_to < date_from:
        raise ValueError("date_to phải >= date_from")
    last_weekday = 5 if saturday else 4  # Monday = 0
    span = (date_to - date_from).days + 1
    days = (date_from + timedelta(days=i) for i in range(span))
    return [d for d in days if d.weekday() <= last_weekday and d not in holidays]
