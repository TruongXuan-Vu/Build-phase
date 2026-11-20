"""Gợi ý người dạy thay TẤT ĐỊNH (S-02 đến S-04): hàm thuần, không DB, không LLM, không ngẫu nhiên.

Hệ thống chỉ GỢI Ý; người điều phối chốt bằng nút (docs/card-schema.md). Quy trình cho từng tiết cần người, theo thứ tự ngày
rồi số tiết:

S-02 LỌC CỨNG: loại người không thỏa một điều kiện (vi phạm là loại, không nới ngầm):
  - đang nghỉ vào ngày đó; đã có tiết khác (thời khóa biểu hoặc đã nhận dạy thay) đúng ngày và tiết đó;
  - nhận thêm tiết này sẽ vượt `max_periods_per_day` hoặc `max_periods_per_week` của pack (giá trị mẫu, chờ phỏng vấn;
    đếm cả tiết dạy của mình lẫn tiết dạy thay, và cả các tiết đã gợi ý trước đó trong cùng phương án; None = không giới hạn);
  - `require_same_subject` bật thì phải cùng môn.
  Không còn ai: KHÔNG nới điều kiện, gợi ý dạy bù (cùng thứ và tiết ở tuần sau; chưa kiểm lớp có trống tiết đó không).

S-03 XẾP THỨ TỰ gợi ý: so sánh theo thứ tự các tiêu chí trong `soft_preferences` của pack (đầu danh sách ưu tiên hơn); đây là
thứ tự từ điển, KHÔNG có điểm số hay trọng số, và là thứ tự TẠM chờ trường xác nhận (docs/school-pack-s01-s04.md). Tiêu chí hiểu được:
  rotation (xoay vòng, đã xác nhận với trường 18/11: ít tiết dạy thay nhất từ đầu năm học, tính CẢ các tiết đã gợi ý trước
  đó trong cùng phương án nên một phương án dài được chia đều), same_subject (cùng môn), balance_workload (ít tiết dạy thay
  trong tháng, tính trước phương án này; giữ cho pack cũ), same_department (cùng
  tổ với người xin nghỉ), class_continuity (liền tiết cùng lớp với người đã được gợi ý ở tiết kề trong phương án, để lớp
  ít đổi giáo viên), knows_class (đã dạy lớp này). Tiêu chí lạ trong pack bị bỏ qua (nêu trong ghi chú). Hòa hết thì theo id.
  `rank_candidates=False` thì chỉ lọc cứng, các ứng viên xếp theo id và ghi rõ chưa xếp hạng.

S-04 HỆ QUẢ của phương án: số tiết dạy thay của từng người; số lần mỗi lớp đổi giáo viên trong ngày; tiết chưa có người (đề
xuất dạy bù, chưa chốt); tiết đại diện cả ca không có thời khóa biểu (không đủ dữ liệu để gợi ý). Chưa có dữ liệu lịch kiểm tra nên
chưa cảnh báo tiết trùng kiểm tra.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from src.core.labels import fmt_day_month

KNOWN_CRITERIA = ("rotation", "same_subject", "balance_workload", "same_department", "class_continuity", "knows_class")
CRITERIA_LABELS = {
    "rotation": "xoay vòng (ít tiết dạy thay nhất từ đầu năm học)",
    "same_subject": "cùng môn",
    "balance_workload": "ít tiết dạy thay trong tháng",
    "same_department": "cùng tổ với người xin nghỉ",
    "class_continuity": "liền tiết cùng lớp",
    "knows_class": "đã dạy lớp này",
}
RANKING_NOTE = "Thứ tự gợi ý theo tiêu chí tạm của pack (chờ trường xác nhận), không phải điểm số"
UNRANKED_NOTE = "Chưa xếp hạng: chỉ lọc điều kiện cứng, thứ tự các ứng viên chỉ để dễ đọc"


@dataclass(frozen=True)
class Teacher:
    id: str
    name: str
    department: str | None = None
    subjects: frozenset[str] = frozenset()  # môn họ dạy (từ thời khóa biểu)
    classes: frozenset[str] = frozenset()  # lớp họ dạy


@dataclass(frozen=True)
class Need:
    """Một tiết cần người dạy thay. `period`/`class_id` trống ở tiết đại diện cả ca (không có thời khóa biểu)."""

    period_id: str
    day: date
    period: int | None
    class_id: str | None
    subject: str | None


@dataclass(frozen=True)
class Limits:
    max_per_day: int | None = None
    max_per_week: int | None = None
    require_same_subject: bool = False
    no_timetable_conflict: bool = True
    # Pack `substitute.no_same_subject: makeup` (phỏng vấn buổi 1 và 4): không có ai cùng môn trống tiết thì đề xuất DẠY
    # BÙ và gợi ý một người trống tiết lên trông lớp, thay vì xếp người khác môn dạy thay.
    makeup_without_same_subject: bool = False


@dataclass
class World:
    """Ảnh chụp dữ liệu để lọc và xếp (service dựng từ DB). Mọi khóa là (id giáo viên, ...)."""

    teachers: Sequence[Teacher]
    absent_department: str | None = None
    busy: frozenset[tuple[str, date, int]] = frozenset()  # đã có tiết (thời khóa biểu hoặc dạy thay) đúng ngày và tiết
    on_leave: frozenset[tuple[str, date]] = frozenset()
    day_load: Mapping[tuple[str, date], int] = field(default_factory=dict)  # số tiết trong ngày (dạy + dạy thay)
    week_load: Mapping[tuple[str, tuple[int, int]], int] = field(default_factory=dict)  # theo (năm ISO, tuần ISO)
    month_substitutes: Mapping[tuple[str, tuple[int, int]], int] = field(default_factory=dict)  # theo (năm, tháng)
    year_substitutes: Mapping[str, int] = field(default_factory=dict)  # số tiết dạy thay từ đầu năm học (rotation)
    exclude: Mapping[str, frozenset[str]] = field(default_factory=dict)  # {period_id: người không được gợi ý cho tiết đó}
    exams: frozenset[tuple[str, date, int]] = frozenset()  # (lớp, ngày, tiết) có lịch kiểm tra (warn_on_exam)


@dataclass(frozen=True)
class Choice:
    teacher: Teacher
    reasons: tuple[str, ...]  # các tiêu chí phù hợp bằng chữ, tiếng Việt


@dataclass(frozen=True)
class Suggestion:
    need: Need
    best: Choice | None
    fallbacks: tuple[Choice, ...]  # dự phòng, thứ tự theo cùng tiêu chí
    excluded: Mapping[str, int]  # lý do loại -> số người bị loại vì lý do đó (S-02)
    makeup_date: date | None  # đề xuất dạy bù khi không có ai hợp lệ
    reason: str  # lý do chung bằng chữ
    missing_timetable: bool = False
    supervisor: Choice | None = None  # người trống tiết lên trông lớp khi đề xuất dạy bù (không phải người dạy thay)
    warnings: tuple[str, ...] = ()  # mã cảnh báo, vd "exam_scheduled_in_affected_slot"

    @property
    def has_exam(self) -> bool:
        return EXAM_WARNING in self.warnings


EXAM_WARNING = "exam_scheduled_in_affected_slot"


def iso_week(day: date) -> tuple[int, int]:
    iso = day.isocalendar()
    return iso.year, iso.week


def criteria_in_effect(soft_preferences: Sequence[str]) -> tuple[str, ...]:
    return tuple(c for c in soft_preferences if c in KNOWN_CRITERIA)


NOT_SAME_SUBJECT = "không cùng môn"


def _exclusions(need: Need, t: Teacher, world: World, limits: Limits, picked: _Picked) -> str | None:
    """Lý do loại `t` khỏi `need` (S-02), hoặc None nếu đủ điều kiện."""
    if t.id in world.exclude.get(need.period_id, frozenset()):
        return "đã từng được bố trí hoặc xin miễn tiết này"
    if (t.id, need.day) in world.on_leave:
        return "đang nghỉ vào ngày này"
    if need.period is not None and limits.no_timetable_conflict:
        if (t.id, need.day, need.period) in world.busy or (t.id, need.day, need.period) in picked.busy:
            return "đã có tiết khác cùng lúc"
    day = world.day_load.get((t.id, need.day), 0) + picked.day.get((t.id, need.day), 0)
    if limits.max_per_day is not None and day + 1 > limits.max_per_day:
        return f"quá {limits.max_per_day} tiết một ngày"
    wk = iso_week(need.day)
    week = world.week_load.get((t.id, wk), 0) + picked.week.get((t.id, wk), 0)
    if limits.max_per_week is not None and week + 1 > limits.max_per_week:
        return f"quá {limits.max_per_week} tiết một tuần"
    if limits.require_same_subject and need.subject and need.subject not in t.subjects:
        return NOT_SAME_SUBJECT
    return None


@dataclass
class _Picked:
    """Các gợi ý đã chọn trong phương án này (để tính tải, trùng tiết và liền tiết)."""

    busy: set[tuple[str, date, int]] = field(default_factory=set)
    day: Counter = field(default_factory=Counter)
    week: Counter = field(default_factory=Counter)
    subs: Counter = field(default_factory=Counter)  # số tiết đã gợi ý cho từng người trong phương án này
    by_class_day: dict[tuple[str, date], dict[int, str]] = field(default_factory=lambda: defaultdict(dict))

    def add(self, need: Need, teacher_id: str) -> None:
        if need.period is not None:
            self.busy.add((teacher_id, need.day, need.period))
            if need.class_id:
                self.by_class_day[(need.class_id, need.day)][need.period] = teacher_id
        self.day[(teacher_id, need.day)] += 1
        self.week[(teacher_id, iso_week(need.day))] += 1
        self.subs[teacher_id] += 1


def school_year_start(day: date) -> date:
    """Đầu năm học chứa `day`: 1/8 (năm học Việt Nam bắt đầu cuối tháng 8 hoặc đầu tháng 9)."""
    return date(day.year if day.month >= 8 else day.year - 1, 8, 1)


def _matches(need: Need, t: Teacher, world: World, picked: _Picked) -> dict[str, bool]:
    adjacent = False
    if need.period is not None and need.class_id:
        row = picked.by_class_day.get((need.class_id, need.day), {})
        adjacent = row.get(need.period - 1) == t.id or row.get(need.period + 1) == t.id
    return {
        "same_subject": bool(need.subject) and need.subject in t.subjects,
        "same_department": bool(world.absent_department) and t.department == world.absent_department,
        "class_continuity": adjacent,
        "knows_class": bool(need.class_id) and need.class_id in t.classes,
    }


def _sort_key(need: Need, t: Teacher, world: World, picked: _Picked, criteria: Sequence[str]) -> tuple:
    flags = _matches(need, t, world, picked)
    month = world.month_substitutes.get((t.id, (need.day.year, need.day.month)), 0)
    key: list = []
    for c in criteria:
        if c == "balance_workload":
            key.append(month)  # ít hơn thì tốt hơn
        elif c == "rotation":
            key.append(world.year_substitutes.get(t.id, 0) + picked.subs[t.id])  # ít hơn thì tốt hơn
        else:
            key.append(0 if flags[c] else 1)  # có tiêu chí thì tốt hơn
    key.append(t.id)  # hòa hết: theo id cho kết quả xác định
    return tuple(key)


def _reasons(need: Need, t: Teacher, world: World, picked: _Picked, criteria: Sequence[str]) -> tuple[str, ...]:
    flags = _matches(need, t, world, picked)
    out = ["Tiết này đang trống"]
    for c in criteria:
        if c == "same_subject" and flags[c]:
            out.append(f"Cùng môn {need.subject}")
        elif c == "same_department" and flags[c]:
            out.append(f"Cùng tổ {t.department}")
        elif c == "class_continuity" and flags[c]:
            out.append(f"Liền tiết trước hoặc sau, lớp {need.class_id} không phải đổi giáo viên")
        elif c == "knows_class" and flags[c]:
            out.append(f"Đã dạy lớp {need.class_id}")
        elif c == "balance_workload":
            n = world.month_substitutes.get((t.id, (need.day.year, need.day.month)), 0)
            out.append("Tháng này chưa dạy thay tiết nào" if n == 0 else f"Tháng này đã dạy thay {n} tiết")
        elif c == "rotation":
            n, extra = world.year_substitutes.get(t.id, 0), picked.subs[t.id]
            text = "Năm học này chưa dạy thay tiết nào" if n == 0 else f"Năm học này đã dạy thay {n} tiết"
            out.append(text + (f", thêm {extra} tiết trong phương án này" if extra else ""))
    return tuple(out)


def suggest(
    needs: Sequence[Need],
    world: World,
    limits: Limits,
    *,
    top_n: int = 3,
    soft_preferences: Sequence[str] = (),
    rank_candidates: bool = True,
) -> list[Suggestion]:
    """Gợi ý cho từng tiết (xử lý theo ngày rồi số tiết; mỗi gợi ý tính vào tải của các tiết sau trong cùng phương án)."""
    criteria = criteria_in_effect(soft_preferences) if rank_candidates else ()
    picked = _Picked()
    out: dict[str, Suggestion] = {}
    ordered = sorted(needs, key=lambda n: (n.day, n.period if n.period is not None else -1, n.period_id))
    for need in ordered:
        if need.period is None:  # tiết đại diện cả ca: không có thời khóa biểu của người nghỉ nên không gợi ý được
            out[need.period_id] = Suggestion(
                need, None, (), {}, None, "Chưa có thời khóa biểu của người xin nghỉ nên chưa gợi ý được người thay", True
            )
            continue
        valid: list[Teacher] = []
        only_subject: list[Teacher] = []  # trống tiết, chỉ bị loại vì khác môn: vẫn trông lớp được
        excluded: Counter = Counter()
        for t in world.teachers:
            why = _exclusions(need, t, world, limits, picked)
            if why is None:
                valid.append(t)
            else:
                excluded[why] += 1
                if why == NOT_SAME_SUBJECT:
                    only_subject.append(t)
        valid.sort(key=lambda t: _sort_key(need, t, world, picked, criteria))
        warnings = (EXAM_WARNING,) if need.class_id and (need.class_id, need.day, need.period) in world.exams else ()
        exam_text = "; lớp có lịch kiểm tra tiết này, cần người coi kiểm tra" if warnings else ""
        guards = valid or sorted(only_subject, key=lambda t: _sort_key(need, t, world, picked, criteria))
        if guards and limits.makeup_without_same_subject and need.subject and not any(
            need.subject in t.subjects for t in valid
        ):
            makeup = need.day + timedelta(days=7)
            guard = Choice(guards[0], _reasons(need, guards[0], world, picked, criteria))
            picked.add(need, guard.teacher.id)
            reason = (
                f"Không có giáo viên {need.subject} nào trống tiết {need.period} ngày {fmt_day_month(need.day)}: đề xuất "
                f"dạy bù vào {fmt_day_month(makeup)} (cùng thứ, tuần sau, chưa kiểm tra lớp có trống tiết đó); gợi ý "
                f"{guard.teacher.name} (trống tiết) lên trông lớp, ghi sổ đầu bài lý do giáo viên vắng" + exam_text
            )
            out[need.period_id] = Suggestion(
                need, None, (), dict(excluded), makeup, reason, supervisor=guard, warnings=warnings
            )
            continue
        if not valid:
            makeup = need.day + timedelta(days=7)
            reason = (
                f"Không giáo viên nào đủ điều kiện tiết {need.period} ngày {fmt_day_month(need.day)}; "
                f"đề xuất dạy bù vào {fmt_day_month(makeup)} (cùng thứ, tuần sau), chưa kiểm tra lớp có trống tiết đó"
            )
            if excluded:
                reason += f" ({explain_excluded(excluded)})"
            out[need.period_id] = Suggestion(need, None, (), dict(excluded), makeup, reason + exam_text, warnings=warnings)
            continue
        choices = [Choice(t, _reasons(need, t, world, picked, criteria)) for t in valid[: max(top_n, 1)]]
        picked.add(need, choices[0].teacher.id)
        out[need.period_id] = Suggestion(
            need,
            choices[0],
            tuple(choices[1:]),
            dict(excluded),
            None,
            "; ".join(choices[0].reasons) + exam_text,
            warnings=warnings,
        )
    return [out[n.period_id] for n in needs]


# ---------- S-04: hệ quả của phương án ----------


def class_changes(suggestions: Sequence[Suggestion]) -> dict[str, int]:
    """Số lần mỗi lớp đổi giáo viên: mỗi chuỗi tiết liền nhau trong ngày do cùng một người dạy thay là MỘT lần đổi
    (từ giáo viên thường sang người thay, rồi sang người thay khác). Tiết dạy bù không đổi giáo viên của lớp lúc này."""
    rows: dict[tuple[str, date], dict[int, str]] = defaultdict(dict)
    for s in suggestions:
        if s.best is not None and s.need.class_id and s.need.period is not None:
            rows[(s.need.class_id, s.need.day)][s.need.period] = s.best.teacher.id
    changes: Counter = Counter()
    for (class_id, _), by_period in rows.items():
        previous: tuple[int, str] | None = None
        for period in sorted(by_period):
            who = by_period[period]
            if previous is None or previous[1] != who or previous[0] + 1 != period:
                changes[class_id] += 1
            previous = (period, who)
    return dict(changes)


def impact_lines(suggestions: Sequence[Suggestion]) -> list[tuple[str, str]]:
    """[(câu tiếng Việt, tông)] mô tả hệ quả nếu áp dụng phương án; tông: neutral | info | warning."""
    lines: list[tuple[str, str]] = []
    per_teacher: Counter = Counter()
    names: dict[str, str] = {}
    for s in suggestions:
        if s.best is not None:
            per_teacher[s.best.teacher.id] += 1
            names[s.best.teacher.id] = s.best.teacher.name
    for tid, n in sorted(per_teacher.items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append((f"{names[tid]} dạy thay {n} tiết trong phương án này", "neutral"))
    for class_id, n in sorted(class_changes(suggestions).items()):
        lines.append((f"Lớp {class_id} đổi giáo viên {n} lần", "info"))
    for s in suggestions:
        if s.missing_timetable:
            lines.append((s.reason, "warning"))  # timetable_data_missing
        elif s.best is None and s.makeup_date is not None:
            where = f"tiết {s.need.period} lớp {s.need.class_id}" if s.need.class_id else f"tiết {s.need.period}"
            guard = f"; {s.supervisor.teacher.name} trông lớp" if s.supervisor else ""
            lines.append(
                (f"{where[:1].upper()}{where[1:]} ngày {fmt_day_month(s.need.day)} chưa có người: đề xuất dạy bù ngày {fmt_day_month(s.makeup_date)}, chưa chốt{guard}", "warning")
            )  # class_uncovered / makeup_scheduled (chưa chốt)
    for s in suggestions:
        if s.has_exam:
            lines.append(
                (f"Tiết {s.need.period} lớp {s.need.class_id} ngày {fmt_day_month(s.need.day)} có lịch kiểm tra: báo người thay coi kiểm tra", "warning")
            )  # exam_scheduled_in_affected_slot
    return lines


def explain_excluded(excluded: Mapping[str, int]) -> str:
    """Tóm tắt vì sao loại người, vd "2 người đang nghỉ; 3 người đã có tiết khác cùng lúc"."""
    return "; ".join(f"{n} người {why}" for why, n in sorted(excluded.items(), key=lambda kv: (-kv[1], kv[0])))

