from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel


class PeriodDef(BaseModel):
    period: int
    session: Literal["morning", "afternoon"]
    label: str
    short: str
    starts_at: str
    ends_at: str


class LeaveTypeOut(BaseModel):
    code: str
    name: str


class RoleOut(BaseModel):
    code: str
    label: str


class SchoolOut(BaseModel):
    """`days`, `classes` và số tiết lấy từ thời khóa biểu còn hiệu lực; giờ của `periods` theo mùa của hôm nay."""

    name: str
    now: dt.datetime
    today: dt.date
    days: list[int]
    periods: list[PeriodDef]
    classes: list[str]
    leave_types: list[LeaveTypeOut]
    roles: list[RoleOut]
    assistant_enabled: bool


class DayOut(BaseModel):
    date: dt.date
    holiday: str | None


class SlotOut(BaseModel):
    slot_id: str
    date: dt.date
    period: int
    class_id: str
    subject: str
    teacher_id: str
    teacher_name: str


ChangeKind = Literal["leave", "substitute", "makeup", "self_study"]
ChangeStatus = Literal["pending", "proposed", "committed"]


class ChangeOut(BaseModel):
    """Một thay đổi ở ô (`date`, `period`). `teacher_id` là người đứng lớp ở ô đó; trống khi chưa có ai hoặc lớp tự học.

    Tiết dạy bù đã hẹn giờ cho hai dòng cùng `period_id`: `self_study` ở ô gốc và `makeup` ở ô dạy bù."""

    case_id: str
    period_id: str
    date: dt.date
    period: int
    class_id: str
    subject: str
    kind: ChangeKind
    status: ChangeStatus
    absent_teacher_id: str
    absent_teacher_name: str
    teacher_id: str | None
    teacher_name: str | None
    label: str


class WeekOut(BaseModel):
    """`days` gồm các ngày trường có dạy trong tuần và ngày có thay đổi; ngày lễ không có `slots`."""

    week_start: dt.date
    days: list[DayOut]
    periods: list[PeriodDef]
    slots: list[SlotOut]
    changes: list[ChangeOut]
