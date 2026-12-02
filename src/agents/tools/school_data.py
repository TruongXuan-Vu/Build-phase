from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from datetime import date, timedelta
from typing import Literal

from pydantic import Field

from src.agents.tools.context import ToolContext
from src.agents.tools.domain import DomainTool, ToolResult
from src.agents.tools.overview import RangeArgs, week_range
from src.core import clock
from src.core.errors import Forbidden
from src.core.labels import fmt_date, weekday_label
from src.models.timetable import WeekOut
from src.services import directory, timetable_view
from src.services.timetable_import import fold

Dataset = Literal["timetable", "staff"]
MAX_DAYS = 14
MAX_STAFF = 40
_TITLES = frozenset({"co", "thay", "gv", "giao", "vien"})
NOT_FOR_YOU = (
    "Bạn xem được thời khóa biểu của mình và của từng lớp; tra theo tên giáo viên khác hoặc danh sách giáo viên thì chỉ "
    "người duyệt, người điều phối và quản trị xem được."
)


class SchoolDataArgs(RangeArgs):
    dataset: Dataset = Field(description="timetable = lịch dạy, thời khóa biểu; staff = danh sách giáo viên theo tổ")
    class_name: str | None = Field(default=None, max_length=32, description='timetable của một lớp, vd "8A"')
    teacher_name: str | None = Field(
        default=None, max_length=100, description="tên giáo viên KHÁC người hỏi; trống = chính người hỏi"
    )
    department: str | None = Field(default=None, max_length=100, description="staff: lọc theo tên tổ")


def _day(d: date) -> str:
    return f"{weekday_label(d)} {fmt_date(d)}"


def _span(args: SchoolDataArgs) -> tuple[date, date]:
    if args.date_from:
        return args.date_from, args.date_to or args.date_from
    if args.week:
        return week_range(args.week, clock.today())
    return clock.today(), clock.today()


def _name_tokens(name: str) -> set[str]:
    words = set(fold(name).split())
    return words - _TITLES or words


def _find_teacher(s, ctx: ToolContext, asked: str) -> tuple[str, str] | ToolResult:
    want = _name_tokens(asked)
    if want <= set(fold(ctx.user.name).split()):
        return ctx.user.id, "bạn"
    people = directory.list_users(s, ctx.user, ctx.cfg, limit=directory.MAX_USERS)
    found = [u for u in people if want <= set(fold(u.name).split())]
    if not found:
        return ToolResult(f'Không tìm thấy giáo viên tên "{asked}".', ok=False)
    if len(found) > 1:
        names = "; ".join(f"{u.name} ({u.department or 'chưa có tổ'})" for u in found[:8])
        return ToolResult(f'Có {len(found)} người khớp với "{asked}", hãy hỏi rõ là ai: {names}.', ok=False)
    return found[0].id, found[0].name


def _day_lines(week: WeekOut, day: date, *, by_class: bool) -> list[str]:
    when = {p.period: f"{p.label} ({p.starts_at} đến {p.ends_at})" for p in week.periods}
    changes = defaultdict(list)
    for c in week.changes:
        if c.date == day:
            changes[c.period, c.class_id].append(c)
    rows: list[tuple[int, str]] = []
    for slot in (x for x in week.slots if x.date == day):
        here = [c for c in changes[slot.period, slot.class_id] if c.absent_teacher_id == slot.teacher_id and c.kind != "makeup"]
        for c in here:
            changes[slot.period, slot.class_id].remove(c)
        who = f", {slot.teacher_name}" if by_class else ""
        note = "".join(f"; {slot.teacher_name} nghỉ: {c.label}" for c in here)
        rows.append((slot.period, f"{when[slot.period]}: lớp {slot.class_id}, môn {slot.subject}{who}{note}"))
    for (period, class_id), left in changes.items():
        for c in left:
            rows.append((period, f"{when[period]}: lớp {class_id}, môn {c.subject}; {c.label} (tiết của {c.absent_teacher_name})"))
    return [text for _, text in sorted(rows)]


def _timetable(s, ctx: ToolContext, args: SchoolDataArgs) -> ToolResult:
    start, end = _span(args)
    if end < start:
        return ToolResult("Ngày cuối phải sau ngày đầu.", ok=False)
    if (end - start).days >= MAX_DAYS:
        return ToolResult(f"Khoảng ngày quá dài: tối đa {MAX_DAYS} ngày mỗi lần.", ok=False)
    if args.class_name:
        asked = fold(args.class_name).removeprefix("lop").strip()
        classes = timetable_view.school(s, ctx.user, ctx.cfg, ctx.pack).classes
        class_id = next((c for c in classes if fold(c) == asked), None)
        if class_id is None:
            return ToolResult(f'Không có lớp "{args.class_name}" trong thời khóa biểu.', ok=False)
        whose, title = {"class_id": class_id}, f"lớp {class_id}"
    else:
        person = _find_teacher(s, ctx, args.teacher_name) if args.teacher_name else (ctx.user.id, "bạn")
        if isinstance(person, ToolResult):
            return person
        whose, title = {"teacher_id": person[0]}, person[1]

    lines: list[str] = []
    monday = start - timedelta(days=start.weekday())
    while monday <= end:
        week = timetable_view.week(s, ctx.user, ctx.cfg, week_of=monday, **whose)
        holidays = {d.date: d.holiday for d in week.days if d.holiday}
        for day in (monday + timedelta(days=i) for i in range(7)):
            if not start <= day <= end:
                continue
            rows = _day_lines(week, day, by_class="class_id" in whose)
            if rows:
                lines.append(f"{_day(day)}, {len(rows)} tiết:")
                lines.extend(f"- {r}" for r in rows)
            else:
                lines.append(f"{_day(day)}: " + (f"nghỉ lễ ({holidays[day]})." if day in holidays else "không có tiết nào."))
        monday += timedelta(days=7)
    return ToolResult(f"Thời khóa biểu của {title}.\n" + "\n".join(lines))


def _staff(s, ctx: ToolContext, args: SchoolDataArgs) -> ToolResult:
    dept = fold(args.department or "").removeprefix("to ").strip()
    name = _name_tokens(args.teacher_name) if args.teacher_name else set()
    people = [
        u
        for u in directory.list_users(s, ctx.user, ctx.cfg, limit=directory.MAX_USERS)
        if dept in fold(u.department or "") and name <= set(fold(u.name).split())
    ]
    if not people:
        return ToolResult("Không có ai khớp điều kiện này.")
    more = f" (hiện {MAX_STAFF} người đầu)" if len(people) > MAX_STAFF else ""
    lines = [f"- {u.name}: {ctx.cfg.role_label(u.role)}, tổ {u.department or 'chưa có'}" for u in people[:MAX_STAFF]]
    return ToolResult(f"Có {len(people)} người{more}:\n" + "\n".join(lines))


DATASETS: dict[str, Callable[..., ToolResult]] = {"timetable": _timetable, "staff": _staff}


def read_school_data(ctx: ToolContext, args: SchoolDataArgs) -> ToolResult:
    """Mỗi bộ dữ liệu gọi đúng hàm dịch vụ mà giao diện dùng, với quyền của người hỏi; LLM không viết truy vấn."""
    with ctx.read_only_session() as s:
        try:
            return DATASETS[args.dataset](s, ctx, args)
        except Forbidden:
            return ToolResult(NOT_FOR_YOU, ok=False)


SCHOOL_DATA_TOOLS: dict[str, DomainTool] = {
    "read_school_data": DomainTool(
        "read_school_data",
        "Đọc dữ liệu trường mà người hỏi được xem. dataset=timetable: lịch dạy của chính người hỏi (mặc định), của một lớp "
        "hoặc một giáo viên, trong hôm nay (mặc định), một tuần hay một khoảng ngày, kèm thay đổi dạy thay, dạy bù; dùng "
        "cho 'hôm nay tôi có lịch gì', 'mai tôi dạy tiết nào', 'thời khóa biểu lớp 8A tuần sau'. dataset=staff: giáo viên "
        "theo tổ",
        SchoolDataArgs,
        read_school_data,
    )
}
