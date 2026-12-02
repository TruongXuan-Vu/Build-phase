from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from src.core.labels import fmt_day_month
from src.models.cards import Tone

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
    subjects: frozenset[str] = frozenset()
    classes: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Need:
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
    makeup_without_same_subject: bool = False


@dataclass
class World:
    teachers: Sequence[Teacher]
    absent_department: str | None = None
    busy: frozenset[tuple[str, date, int]] = frozenset()
    on_leave: frozenset[tuple[str, date]] = frozenset()
    day_load: Mapping[tuple[str, date], int] = field(default_factory=dict)
    week_load: Mapping[tuple[str, tuple[int, int]], int] = field(default_factory=dict)
    month_substitutes: Mapping[tuple[str, tuple[int, int]], int] = field(default_factory=dict)
    year_substitutes: Mapping[str, int] = field(default_factory=dict)
    exclude: Mapping[str, frozenset[str]] = field(default_factory=dict)
    exams: frozenset[tuple[str, date, int]] = frozenset()


@dataclass(frozen=True)
class Choice:
    teacher: Teacher
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class Suggestion:
    need: Need
    best: Choice | None
    fallbacks: tuple[Choice, ...]
    excluded: Mapping[str, int]
    makeup_date: date | None
    reason: str
    missing_timetable: bool = False
    supervisor: Choice | None = None
    warnings: tuple[str, ...] = ()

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
    busy: set[tuple[str, date, int]] = field(default_factory=set)
    day: Counter = field(default_factory=Counter)
    week: Counter = field(default_factory=Counter)
    subs: Counter = field(default_factory=Counter)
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
            key.append(month)
        elif c == "rotation":
            key.append(world.year_substitutes.get(t.id, 0) + picked.subs[t.id])
        else:
            key.append(0 if flags[c] else 1)
    key.append(t.id)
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
    criteria = criteria_in_effect(soft_preferences) if rank_candidates else ()
    picked = _Picked()
    out: dict[str, Suggestion] = {}
    ordered = sorted(needs, key=lambda n: (n.day, n.period if n.period is not None else -1, n.period_id))
    for need in ordered:
        if need.period is None:
            out[need.period_id] = Suggestion(
                need, None, (), {}, None, "Chưa có thời khóa biểu của người xin nghỉ nên chưa gợi ý được người thay", True
            )
            continue
        valid: list[Teacher] = []
        only_subject: list[Teacher] = []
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


def class_changes(suggestions: Sequence[Suggestion]) -> dict[str, int]:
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


def impact_lines(suggestions: Sequence[Suggestion]) -> list[tuple[str, Tone]]:
    lines: list[tuple[str, Tone]] = []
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
            lines.append((s.reason, "warning"))
        elif s.best is None and s.makeup_date is not None:
            where = f"tiết {s.need.period} lớp {s.need.class_id}" if s.need.class_id else f"tiết {s.need.period}"
            guard = f"; {s.supervisor.teacher.name} trông lớp" if s.supervisor else ""
            lines.append(
                (f"{where[:1].upper()}{where[1:]} ngày {fmt_day_month(s.need.day)} chưa có người: đề xuất dạy bù ngày {fmt_day_month(s.makeup_date)}, chưa chốt{guard}", "warning")
            )
    for s in suggestions:
        if s.has_exam:
            lines.append(
                (f"Tiết {s.need.period} lớp {s.need.class_id} ngày {fmt_day_month(s.need.day)} có lịch kiểm tra: báo người thay coi kiểm tra", "warning")
            )
    return lines


def explain_excluded(excluded: Mapping[str, int]) -> str:
    return "; ".join(f"{n} người {why}" for why, n in sorted(excluded.items(), key=lambda kv: (-kv[1], kv[0])))
