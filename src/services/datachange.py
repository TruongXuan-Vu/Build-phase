from __future__ import annotations

import re
import secrets
import unicodedata
import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from src.core import clock, fsm
from src.core.auth import CurrentUser, tenant_select
from src.core.errors import InvalidTransition, NotFound, ValidationFailed, VersionConflict
from src.core.labels import fmt_date
from src.core.security import hash_password
from src.db.datachange_models import DataChange
from src.db.models import (
    ApprovalStep,
    Case,
    CasePeriod,
    LessonHandover,
    SubstituteProposal,
    TimetableSlot,
    User,
)
from src.services.audit import record_audit
from src.services.timetable_import import Aliases, fold
from src.services.timetable_lock import lock_timetable

KINDS = ("reassign", "move_period", "add_teacher")
DEFAULT_WEEKLY_LIMIT = 19  # định mức THCS khi pack không khai báo
WEEKDAY_LABELS = {1: "Thứ Hai", 2: "Thứ Ba", 3: "Thứ Tư", 4: "Thứ Năm", 5: "Thứ Sáu", 6: "Thứ Bảy"}
_PENDING_CASE_STATES = (fsm.SUBMITTED, fsm.CHANGES_REQUESTED, fsm.AWAITING_APPROVAL, fsm.RETURNED)
_APPROVED_CASE_STATES = tuple(sorted(fsm.CANCEL_REQUESTABLE_STATES))
_LIVE_CASE_STATES = (*_PENDING_CASE_STATES, *_APPROVED_CASE_STATES)
_OPEN_CASE_STATES = (*_LIVE_CASE_STATES, fsm.COMPLETED)
_ACTIVE_PROPOSAL_STATES = ("assigned", "exemption_requested")
_SLOT_KINDS = ("reassign", "move_period")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_TEACHING_ROLES = frozenset({"teacher", "dept_head"})


@dataclass
class Preview:
    diff: list[dict[str, str]] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    clashes: list[dict[str, Any]] = field(default_factory=list)
    workload: dict[str, Any] | None = None
    notify: list[str] = field(default_factory=list)

    @property
    def can_apply(self) -> bool:
        return not self.problems

    def checks(self) -> dict[str, Any]:
        return {
            "can_apply": self.can_apply,
            "problems": self.problems,
            "warnings": self.warnings,
            "clashes": self.clashes,
            "workload": self.workload,
        }


def _ascii_lower(text: str) -> str:
    out = []
    for ch in text:
        base = unicodedata.normalize("NFD", ch)[:1] or ch
        base = "d" if base in "đĐ" else base.lower()[:1]
        out.append(base or ch)
    return "".join(out)


_REASSIGN = re.compile(
    r"^\s*tu\s+(?:ngay\s+)?(?P<d>\d{1,2})\s*[/.-]\s*(?P<m>\d{1,2})(?:\s*[/.-]\s*(?P<y>\d{2,4}))?\s*[,:]?\s*"
    r"(?:mon\s+)?(?P<subject>\S.*?)\s+lop\s+(?P<cls>\d{1,2}\s*[a-z0-9]*)\s*[,:]?\s*"
    r"(?:chuyen|giao|doi)\s+(?:cho|sang)\s+(?P<name>\S.*?)\s*[.!]?\s*$"
)
_TITLE = re.compile(r"^(?:giao vien|thay|co|gv)\s+")


def _effective(day: int, month: int, year: str | None, today: date) -> date:
    try:
        if year:
            return date(int(year) + (2000 if len(year) == 2 else 0), month, day)
        d = date(today.year, month, day)
        if d >= today:
            return d
        if today.month >= 8 and month <= 5:
            return date(today.year + 1, month, day)
    except ValueError as exc:
        raise ValidationFailed("Ngày hiệu lực không hợp lệ", fields=["text"]) from exc
    raise ValidationFailed(
        f"Ngày hiệu lực {fmt_date(d)} đã qua; hãy ghi ngày từ mai trở đi (kèm năm nếu là năm sau)",
        fields=["effective_from"],
    )


def parse_text(text: str, today: date | None = None) -> dict[str, Any] | None:
    low = _ascii_lower(text)
    m = _REASSIGN.match(low)
    if m is None:
        return None
    today = today or clock.today()
    eff = _effective(int(m["d"]), int(m["m"]), m["y"], today)
    subject = text[m.start("subject") : m.end("subject")].strip()
    cls = text[m.start("cls") : m.end("cls")].replace(" ", "").upper()
    name = text[m.start("name") : m.end("name")].strip()
    title = _TITLE.match(_ascii_lower(name))
    if title:
        name = name[title.end() :].strip()
    return {"kind": "reassign", "effective_from": eff, "subject": subject, "class_id": cls, "to_teacher_name": name}


def looks_like_change(text: str) -> bool:
    return _REASSIGN.match(_ascii_lower(text)) is not None


def _is_teacher(u: User) -> bool:
    return bool(_TEACHING_ROLES & set(u.all_roles))


def resolve_teacher(session: Session, user: CurrentUser, name: str) -> tuple[User, bool]:
    needle = fold(name)
    if not needle:
        raise ValidationFailed("Chưa nêu giáo viên nhận", fields=["to_teacher_name"])
    words = needle.split()
    teachers = [u for u in session.scalars(tenant_select(User, user)) if _is_teacher(u)]
    for approx, tier in (
        (False, [u for u in teachers if fold(u.name) == needle]),
        (False, [u for u in teachers if fold(u.name).endswith(" " + needle)]),
        (True, [u for u in teachers if all(w in fold(u.name).split() for w in words)]),
    ):
        if len(tier) == 1:
            return tier[0], approx
        if len(tier) > 1:
            raise ValidationFailed(
                f'Có {len(tier)} giáo viên khớp tên "{name}"; hãy nói rõ họ và tên', fields=["to_teacher_name"]
            )
    raise ValidationFailed(f'Không tìm thấy giáo viên tên "{name}"', fields=["to_teacher_name"])


@lru_cache(maxsize=1)
def _subject_aliases() -> dict[str, str]:
    try:
        return dict(Aliases.load().canonical)
    except (OSError, ValueError):
        return {}


def _subject_key(subject: str) -> str:
    return fold(_subject_aliases().get(fold(subject)) or subject)


def weekly_limit(pack: Any) -> int:
    sub = getattr(pack, "substitute", None)
    std = getattr(sub, "workload_standard", None) if sub is not None else None
    return int(std.periods_per_week) if std is not None else DEFAULT_WEEKLY_LIMIT


def _overlapping(stmt, eff: date):
    return stmt.where(or_(TimetableSlot.valid_to.is_(None), TimetableSlot.valid_to >= eff))


def _active_on(s: TimetableSlot, day: date) -> bool:
    return s.valid_from <= day and (s.valid_to is None or day <= s.valid_to)


def _ranges_meet(a: TimetableSlot, b: TimetableSlot, eff: date) -> bool:
    start = max(a.valid_from, b.valid_from, eff)
    ends = [x for x in (a.valid_to, b.valid_to) if x is not None]
    return not ends or start <= min(ends)


def _names(session: Session, user: CurrentUser, ids: set[str]) -> dict[str, str]:
    if not ids:
        return {}
    return dict(
        session.execute(select(User.id, User.name).where(User.tenant_id == user.tenant_id, User.id.in_(ids))).all()
    )


def _class_subject_slots(
    session: Session, user: CurrentUser, class_id: str, subject: str, eff: date
) -> list[TimetableSlot]:
    key = _subject_key(subject)
    stmt = _overlapping(tenant_select(TimetableSlot, user), eff).where(
        func.lower(TimetableSlot.class_id) == class_id.strip().lower()
    )
    return [s for s in session.scalars(stmt) if _subject_key(s.subject) == key]


def _live_case_periods(session: Session, slot_ids: list[str], eff: date, states: tuple[str, ...]) -> int:
    if not slot_ids:
        return 0
    stmt = (
        select(func.count())
        .select_from(CasePeriod)
        .join(Case, Case.id == CasePeriod.case_id)
        .where(CasePeriod.slot_id.in_(slot_ids), CasePeriod.date >= eff, Case.state.in_(states))
    )
    return int(session.scalar(stmt) or 0)


def _live_case_problems(session: Session, slot_ids: list[str], eff: date) -> list[str]:
    out = []
    if n := _live_case_periods(session, slot_ids, eff, _PENDING_CASE_STATES):
        out.append(f"{n} tiết từ ngày hiệu lực đang nằm trong đơn nghỉ chờ duyệt; chờ đơn được xử lý xong rồi soạn lại")
    if n := _live_case_periods(session, slot_ids, eff, _APPROVED_CASE_STATES):
        out.append(f"{n} tiết từ ngày hiệu lực đang nằm trong đơn nghỉ đã duyệt; xử lý các đơn đó trước")
    return out


def _recipient_warnings(
    session: Session, user: CurrentUser, teacher_id: str, name: str, times: set[tuple[int, int]], eff: date
) -> list[str]:
    out: list[str] = []
    weekdays = {wd for wd, _ in times}
    cases = session.scalars(
        tenant_select(Case, user).where(
            Case.requester_id == teacher_id, Case.state.in_(_OPEN_CASE_STATES), Case.date_to >= eff
        )
    )
    hit = []
    for c in cases:
        start = max(c.date_from, eff)
        days = min(7, (c.date_to - start).days + 1)
        if any((start + timedelta(days=i)).isoweekday() in weekdays for i in range(days)):
            hit.append(c)
    if hit:
        out.append(f"{name} có {len(hit)} đơn nghỉ vào ngày có tiết sẽ nhận (từ {fmt_date(eff)}); cần bố trí người dạy")
    duties = session.execute(
        select(CasePeriod.date, CasePeriod.period)
        .join(SubstituteProposal, SubstituteProposal.case_period_id == CasePeriod.id)
        .where(
            SubstituteProposal.tenant_id == user.tenant_id,
            SubstituteProposal.teacher_id == teacher_id,
            SubstituteProposal.status.in_(_ACTIVE_PROPOSAL_STATES),
            CasePeriod.date >= eff,
        )
    ).all()
    busy = [d for d, p in duties if (d.isoweekday(), p) in times]
    if busy:
        out.append(
            f"{name} đang được phân công dạy thay {len(busy)} tiết trùng giờ các tiết sẽ nhận "
            f"(từ {fmt_date(min(busy))}); cần đổi người dạy thay"
        )
    return out


def _teacher_clashes(
    session: Session,
    user: CurrentUser,
    teacher_id: str,
    moving: list[TimetableSlot],
    eff: date,
    at: tuple[int, int] | None,
) -> list[dict[str, Any]]:
    moving_ids = {s.id for s in moving}
    own = [
        t
        for t in session.scalars(
            _overlapping(tenant_select(TimetableSlot, user), eff).where(TimetableSlot.teacher_id == teacher_id)
        )
        if t.id not in moving_ids
    ]
    out = []
    for s in moving:
        wd, p = at or (s.weekday, s.period)
        for t in own:
            if t.weekday == wd and t.period == p and _ranges_meet(s, t, eff):
                out.append(
                    {"teacher_id": teacher_id, "weekday": wd, "period": p, "class_id": t.class_id, "slot_id": t.id}
                )
    return out


def _day_label(d: date) -> str:
    wd = WEEKDAY_LABELS.get(d.isoweekday())
    return f"{wd} {fmt_date(d)}" if wd else fmt_date(d)


def _reference_day(slots: list[TimetableSlot], eff: date) -> date:
    return max(eff, min(s.valid_from for s in slots))


def preview_reassign(session: Session, user: CurrentUser, pack: Any, params: dict[str, Any]) -> Preview:
    eff: date = params["effective_from"]
    out = Preview()
    slots = _class_subject_slots(session, user, params["class_id"], params["subject"], eff)
    if params.get("from_teacher_id"):
        slots = [s for s in slots if s.teacher_id == params["from_teacher_id"]]
    label = f"{params['subject']} lớp {params['class_id']}"
    if not slots:
        out.problems.append(f"Không có tiết {label} trong thời khóa biểu từ {fmt_date(eff)}")
        return out
    current = sorted({s.teacher_id for s in slots})
    to_id = params["to_teacher_id"]
    if len(current) > 1 and not params.get("from_teacher_id"):
        out.problems.append(f"{label} có {len(current)} giáo viên cùng dạy; hãy nêu người chuyển đi")
        return out
    from_id = current[0]
    if to_id == from_id:
        out.problems.append(f"Giáo viên này đang dạy {label}")
        return out
    target = session.scalar(tenant_select(User, user).where(User.id == to_id))
    if target is None or not _is_teacher(target):
        out.problems.append("Người nhận không còn là giáo viên của trường; hãy soạn lại thay đổi")
        return out
    names = _names(session, user, {from_id, to_id})
    if params.get("name_match"):
        out.warnings.append(f"Khớp gần đúng: {params['name_match']}; kiểm tra đúng người trước khi áp dụng")
    ref = _reference_day(slots, eff)
    n = len({(s.weekday, s.period) for s in slots if _active_on(s, ref)})
    out.diff.append(
        {
            "field": "teacher",
            "before": f"{label}: {names.get(from_id, from_id)} · {n} tiết/tuần",
            "after": f"{label}: {names.get(to_id, to_id)} · {n} tiết/tuần, từ {_day_label(eff)}",
        }
    )
    out.clashes = _teacher_clashes(session, user, to_id, slots, eff, None)
    if out.clashes:
        where = ", ".join(
            f"{WEEKDAY_LABELS.get(c['weekday'])} tiết {c['period']} (lớp {c['class_id']})" for c in out.clashes
        )
        out.problems.append(
            f"{len(out.clashes)} tiết trùng giờ với lịch hiện có của {names.get(to_id, to_id)}: {where}"
        )
    before = sum(
        1
        for t in session.scalars(tenant_select(TimetableSlot, user).where(TimetableSlot.teacher_id == to_id))
        if _active_on(t, ref)
    )
    limit = weekly_limit(pack)
    out.workload = {
        "teacher_id": to_id,
        "before": before,
        "after": before + n,
        "limit": limit,
        "over": before + n > limit,
    }
    if before + n > limit:
        out.warnings.append(f"Định mức của {names.get(to_id, to_id)}: {before} → {before + n} tiết/tuần (vượt {limit})")
    out.problems.extend(_live_case_problems(session, [s.id for s in slots], eff))
    times = {(s.weekday, s.period) for s in slots}
    out.warnings.extend(_recipient_warnings(session, user, to_id, names.get(to_id, to_id), times, eff))
    out.notify = [from_id, to_id]
    return out


def preview_move(session: Session, user: CurrentUser, pack: Any, params: dict[str, Any]) -> Preview:
    eff: date = params["effective_from"]
    out = Preview()
    wd, p, nwd, np_ = params["weekday"], params["period"], params["new_weekday"], params["new_period"]
    label = f"{params['subject']} lớp {params['class_id']}"
    slots = [
        s
        for s in _class_subject_slots(session, user, params["class_id"], params["subject"], eff)
        if s.weekday == wd and s.period == p
    ]
    if not slots:
        out.problems.append(f"Không có tiết {label} vào {WEEKDAY_LABELS.get(wd, wd)} tiết {p} từ {fmt_date(eff)}")
        return out
    if (wd, p) == (nwd, np_):
        out.problems.append("Giờ mới trùng giờ cũ")
        return out
    out.diff.append(
        {
            "field": "period",
            "before": f"{label}: {WEEKDAY_LABELS.get(wd)} tiết {p}",
            "after": f"{label}: {WEEKDAY_LABELS.get(nwd)} tiết {np_}, từ {fmt_date(eff)}",
        }
    )
    moving_ids = {s.id for s in slots}
    cls = params["class_id"].strip().lower()
    class_busy = [
        t
        for t in session.scalars(
            _overlapping(tenant_select(TimetableSlot, user), eff).where(
                func.lower(TimetableSlot.class_id) == cls, TimetableSlot.weekday == nwd, TimetableSlot.period == np_
            )
        )
        if t.id not in moving_ids and any(_ranges_meet(s, t, eff) for s in slots)
    ]
    for t in class_busy:
        out.clashes.append(
            {"teacher_id": t.teacher_id, "weekday": nwd, "period": np_, "class_id": t.class_id, "slot_id": t.id}
        )
    teachers = sorted({s.teacher_id for s in slots})
    for tid in teachers:
        out.clashes.extend(
            _teacher_clashes(session, user, tid, [s for s in slots if s.teacher_id == tid], eff, (nwd, np_))
        )
    if out.clashes:
        out.problems.append(f"{len(out.clashes)} chỗ trùng giờ vào {WEEKDAY_LABELS.get(nwd)} tiết {np_}")
    out.problems.extend(_live_case_problems(session, list(moving_ids), eff))
    names = _names(session, user, set(teachers))
    for tid in teachers:
        out.warnings.extend(_recipient_warnings(session, user, tid, names.get(tid, tid), {(nwd, np_)}, eff))
    out.notify = teachers
    return out


def preview_add_teacher(session: Session, user: CurrentUser, pack: Any, params: dict[str, Any]) -> Preview:
    out = Preview()
    name = params["name"].strip()
    dept = (params.get("department") or "").strip()
    out.diff.append(
        {"field": "teacher", "before": "Chưa có", "after": f"Giáo viên mới: {name}" + (f", tổ {dept}" if dept else "")}
    )
    email = (params.get("email") or "").strip().lower()
    if email and session.scalar(select(User.id).where(func.lower(User.email) == email)):
        out.problems.append("Email đã có tài khoản")
    if any(fold(u.name) == fold(name) for u in session.scalars(tenant_select(User, user))):
        out.warnings.append("Trường đã có người cùng tên; kiểm tra lại để không tạo trùng")
    return out


_PREVIEW = {"reassign": preview_reassign, "move_period": preview_move, "add_teacher": preview_add_teacher}


def _jsonable(params: dict[str, Any]) -> dict[str, Any]:
    return {k: (v.isoformat() if isinstance(v, date) else v) for k, v in params.items() if v is not None}


def _from_json(params: dict[str, Any]) -> dict[str, Any]:
    out = dict(params)
    out["effective_from"] = date.fromisoformat(out["effective_from"])
    return out


def normalize(session: Session, user: CurrentUser, raw: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    text = (raw.get("text") or "").strip() or None
    params = dict(raw)
    params.pop("text", None)
    if text:
        parsed = parse_text(text)
        if parsed is None:
            raise ValidationFailed(
                'Chưa hiểu thay đổi. Mẫu: "Từ 14/12, Toán lớp 6A chuyển cho <tên giáo viên>"', fields=["text"]
            )
        params = {**parsed, **{k: v for k, v in params.items() if v is not None}}
    kind = params.get("kind")
    if kind not in KINDS:
        raise ValidationFailed(f"kind phải là một trong {', '.join(KINDS)}", fields=["kind"])
    eff = params.get("effective_from") or (clock.today() if kind == "add_teacher" else None)
    if isinstance(eff, str):
        eff = date.fromisoformat(eff)
    if eff is None:
        raise ValidationFailed("Thiếu ngày hiệu lực", fields=["effective_from"])
    if eff < clock.today():
        raise ValidationFailed("Ngày hiệu lực không được ở quá khứ", fields=["effective_from"])
    if kind in _SLOT_KINDS and eff <= clock.today():
        raise ValidationFailed(
            "Ngày hiệu lực phải từ ngày mai (không đổi các tiết đã hoặc đang dạy hôm nay)", fields=["effective_from"]
        )
    params["effective_from"] = eff
    need = {
        "reassign": ("class_id", "subject"),
        "move_period": ("class_id", "subject", "weekday", "period", "new_weekday", "new_period"),
        "add_teacher": ("name",),
    }[kind]
    missing = [k for k in need if params.get(k) in (None, "")]
    if missing:
        raise ValidationFailed("Thiếu thông tin: " + ", ".join(missing), fields=missing)
    if kind == "reassign":
        if not params.get("to_teacher_id"):
            teacher, approx = resolve_teacher(session, user, params.get("to_teacher_name") or "")
            params["to_teacher_id"] = teacher.id
            if approx:
                params["name_match"] = teacher.name
        else:
            target = session.scalar(tenant_select(User, user).where(User.id == params["to_teacher_id"]))
            if target is None:
                raise ValidationFailed("Không tìm thấy giáo viên nhận", fields=["to_teacher_id"])
            if not _is_teacher(target):
                raise ValidationFailed("Người nhận phải là giáo viên hoặc tổ trưởng", fields=["to_teacher_id"])
        params.pop("to_teacher_name", None)
    if kind == "add_teacher" and params.get("email") is not None:
        email = str(params["email"]).strip().lower()
        if email and not _EMAIL.match(email):
            raise ValidationFailed("Email không hợp lệ", fields=["email"])
        params["email"] = email or None
    return params, text


def preview(session: Session, user: CurrentUser, pack: Any, params: dict[str, Any]) -> Preview:
    return _PREVIEW[params["kind"]](session, user, pack, params)


def propose(session: Session, user: CurrentUser, pack: Any, raw: dict[str, Any]) -> DataChange:
    change_input = dict(raw)
    reason = (change_input.pop("reason", None) or "").strip() or None
    params, text = normalize(session, user, change_input)
    pv = preview(session, user, pack, params)
    change = DataChange(
        id=uuid.uuid4().hex,
        tenant_id=user.tenant_id,
        kind=params["kind"],
        status="proposed",
        effective_from=params["effective_from"],
        source_text=text[:500] if text else None,
        reason=reason,
        params=_jsonable(params),
        diff=pv.diff,
        checks=pv.checks(),
        notified=[],
        version=1,
        created_by=user.id,
    )
    session.add(change)
    session.flush()
    record_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        action="datachange.propose",
        tool_result={
            "data_change_id": change.id,
            "kind": change.kind,
            "effective_from": change.effective_from.isoformat(),
        },
    )
    return change


def get(session: Session, user: CurrentUser, change_id: str) -> DataChange:
    change = session.scalar(tenant_select(DataChange, user).where(DataChange.id == change_id))
    if change is None:
        raise NotFound("Không tìm thấy thay đổi dữ liệu")
    return change


def list_changes(session: Session, user: CurrentUser, status: str | None = None) -> list[DataChange]:
    stmt = tenant_select(DataChange, user)
    if status:
        stmt = stmt.where(DataChange.status == status)
    return list(session.scalars(stmt.order_by(DataChange.created_at.desc(), DataChange.id)))


def notices_for(session: Session, user: CurrentUser) -> list[DataChange]:
    rows = session.scalars(tenant_select(DataChange, user).where(DataChange.status.in_(("applied", "reverted"))))
    return sorted((c for c in rows if user.id in (c.notified or [])), key=lambda c: c.effective_from)


def can_revert(change: DataChange, today: date | None = None) -> bool:
    if change.status != "applied":
        return False
    return change.kind == "add_teacher" or (today or clock.today()) < change.effective_from


def _claim(session: Session, change: DataChange, frm: str, to: str, **values: Any) -> None:
    res = session.execute(
        update(DataChange)
        .where(DataChange.id == change.id, DataChange.status == frm, DataChange.version == change.version)
        .values(status=to, version=change.version + 1, **values)
    )
    if res.rowcount != 1:
        raise VersionConflict("Thay đổi này vừa được người khác xử lý; tải lại để xem")
    session.refresh(change)


def apply(session: Session, user: CurrentUser, pack: Any, change_id: str) -> DataChange:
    lock_timetable(session, user.tenant_id)
    change = get(session, user, change_id)
    if change.status != "proposed":
        raise InvalidTransition("Chỉ áp dụng được thay đổi đang chờ xem")
    today = clock.today()
    if change.effective_from < today or (change.kind in _SLOT_KINDS and change.effective_from <= today):
        raise InvalidTransition("Ngày hiệu lực đã qua hoặc là hôm nay; hãy soạn lại thay đổi")
    params = _from_json(change.params)
    pv = preview(session, user, pack, params)
    if pv.problems:
        raise InvalidTransition("Không áp dụng được: " + "; ".join(pv.problems))
    _claim(session, change, "proposed", "applied", applied_by=user.id, applied_at=clock.now())
    undo = _APPLY[change.kind](session, user, params)
    if change.kind in _SLOT_KINDS:
        rows = list(undo.get("created") or []) + [e["id"] for e in undo.get("edited") or []]
        clash = _clash_after_write(
            session,
            user,
            rows,
            params["effective_from"],
            exclude=_touched(undo),
            check_class=change.kind == "move_period",
        )
        if clash:
            raise VersionConflict(
                f"Lịch vừa đổi trùng giờ {clash}, có thể do một thay đổi khác vừa áp dụng; tải lại để xem"
            )
    undo["seq"] = _next_seq(session, user)
    change.undo = undo
    change.diff = pv.diff
    change.checks = pv.checks()
    change.notified = pv.notify
    session.flush()
    record_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        action="datachange.apply",
        tool_result={
            "data_change_id": change.id,
            "kind": change.kind,
            "effective_from": change.effective_from.isoformat(),
            "notified": pv.notify,
        },
    )
    return change


def revert(session: Session, user: CurrentUser, change_id: str) -> DataChange:
    lock_timetable(session, user.tenant_id)
    change = get(session, user, change_id)
    if change.status != "applied":
        raise InvalidTransition("Chỉ hoàn tác được thay đổi đã áp dụng")
    if not can_revert(change):
        raise InvalidTransition(f"Thay đổi đã có hiệu lực từ {fmt_date(change.effective_from)}, không hoàn tác được")
    if change.kind in _SLOT_KINDS:
        _assert_no_later_dependents(session, user, change)
    _claim(session, change, "applied", "reverted", closed_by=user.id, closed_at=clock.now())
    undo = change.undo or {}
    _REVERT[change.kind](session, user, undo, change.effective_from)
    session.flush()
    if change.kind in _SLOT_KINDS:
        restored = [c["id"] for c in undo.get("closed") or []] + [e["id"] for e in undo.get("edited") or []]
        clash = _clash_after_write(
            session,
            user,
            restored,
            change.effective_from,
            exclude=_touched(undo),
            check_class=change.kind == "move_period",
            shared_subjects=set(undo.get("cohabit") or []),
        )
        if clash:
            raise InvalidTransition(
                f"Hoàn tác sẽ làm trùng giờ {clash} với lịch đã đổi sau đó; hoàn tác hoặc sửa thay đổi đó trước"
            )
    record_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        action="datachange.revert",
        tool_result={"data_change_id": change.id, "kind": change.kind, "notified": change.notified},
    )
    return change


def discard(session: Session, user: CurrentUser, change_id: str) -> DataChange:
    change = get(session, user, change_id)
    if change.status != "proposed":
        raise InvalidTransition("Chỉ bỏ được thay đổi đang chờ xem")
    _claim(session, change, "proposed", "discarded", closed_by=user.id, closed_at=clock.now())
    record_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        action="datachange.discard",
        tool_result={"data_change_id": change.id, "kind": change.kind},
    )
    return change


def _touched(undo: dict | None) -> set[str]:
    undo = undo or {}
    return (
        set(undo.get("created") or [])
        | {c["id"] for c in undo.get("closed") or []}
        | {e["id"] for e in undo.get("edited") or []}
    )


def _seq(change: DataChange) -> int:
    return int((change.undo or {}).get("seq") or 0)


def _next_seq(session: Session, user: CurrentUser) -> int:
    rows = session.scalars(tenant_select(DataChange, user).where(DataChange.status.in_(("applied", "reverted"))))
    return 1 + max((_seq(c) for c in rows), default=0)


def _applied_after(a: DataChange, b: DataChange) -> bool:
    if _seq(a) and _seq(b):
        return _seq(a) > _seq(b)
    return bool(a.applied_at and b.applied_at and a.applied_at > b.applied_at)


def _assert_no_later_dependents(session: Session, user: CurrentUser, change: DataChange) -> None:
    mine = _touched(change.undo)
    if not mine:
        return
    stmt = tenant_select(DataChange, user).where(
        DataChange.status == "applied", DataChange.id != change.id, DataChange.kind.in_(_SLOT_KINDS)
    )
    later = [c for c in session.scalars(stmt) if _applied_after(c, change) and _touched(c.undo) & mine]
    if later:
        what = "; ".join((c.diff or [{}])[0].get("after", c.kind) for c in later)
        raise InvalidTransition(
            f"Có {len(later)} thay đổi áp dụng sau dựa trên lịch này ({what}); hoàn tác các thay đổi đó trước"
        )


def _clash_after_write(
    session: Session,
    user: CurrentUser,
    ids: list[str],
    eff: date,
    *,
    exclude: set[str],
    check_class: bool,
    shared_subjects: set[str] | None = None,
) -> str | None:
    if not ids:
        return None
    shared = shared_subjects or set()
    for s in session.scalars(tenant_select(TimetableSlot, user).where(TimetableSlot.id.in_(ids))):
        same_resource = TimetableSlot.teacher_id == s.teacher_id
        if check_class:
            same_resource = or_(same_resource, func.lower(TimetableSlot.class_id) == s.class_id.lower())
        same_time = _overlapping(tenant_select(TimetableSlot, user), eff).where(
            TimetableSlot.id.not_in(exclude | {s.id}),
            TimetableSlot.weekday == s.weekday,
            TimetableSlot.period == s.period,
            same_resource,
        )
        for t in session.scalars(same_time):
            if not _ranges_meet(s, t, eff):
                continue
            if t.teacher_id != s.teacher_id and _subject_key(t.subject) in shared:
                continue
            who = "cùng giáo viên" if t.teacher_id == s.teacher_id else "cùng lớp"
            return f"{WEEKDAY_LABELS.get(s.weekday)} tiết {s.period} (lớp {t.class_id}, {who})"
    return None


def _split(session: Session, slots: list[TimetableSlot], eff: date, **new: Any) -> dict[str, list]:
    undo: dict[str, list] = {"created": [], "closed": [], "edited": []}
    for s in slots:
        if s.valid_from < eff:
            undo["closed"].append({"id": s.id, "valid_to": s.valid_to.isoformat() if s.valid_to else None})
            copy = TimetableSlot(
                id=uuid.uuid4().hex,
                tenant_id=s.tenant_id,
                teacher_id=s.teacher_id,
                class_id=s.class_id,
                subject=s.subject,
                weekday=s.weekday,
                period=s.period,
                room=s.room,
                valid_from=eff,
                valid_to=s.valid_to,
            )
            for k, v in new.items():
                setattr(copy, k, v)
            s.valid_to = eff - timedelta(days=1)
            session.add(copy)
            undo["created"].append(copy.id)
        else:
            undo["edited"].append({"id": s.id, **{k: getattr(s, k) for k in new}})
            for k, v in new.items():
                setattr(s, k, v)
    session.flush()
    return undo


def _apply_reassign(session: Session, user: CurrentUser, params: dict[str, Any]) -> dict:
    eff = params["effective_from"]
    slots = _class_subject_slots(session, user, params["class_id"], params["subject"], eff)
    if params.get("from_teacher_id"):
        slots = [s for s in slots if s.teacher_id == params["from_teacher_id"]]
    return _split(session, slots, eff, teacher_id=params["to_teacher_id"])


def _apply_move(session: Session, user: CurrentUser, params: dict[str, Any]) -> dict:
    eff = params["effective_from"]
    slots = [
        s
        for s in _class_subject_slots(session, user, params["class_id"], params["subject"], eff)
        if s.weekday == params["weekday"] and s.period == params["period"]
    ]
    moving = {s.id for s in slots}
    cohabit = sorted(
        {
            _subject_key(t.subject)
            for t in session.scalars(
                _overlapping(tenant_select(TimetableSlot, user), eff).where(
                    func.lower(TimetableSlot.class_id) == params["class_id"].strip().lower(),
                    TimetableSlot.weekday == params["weekday"],
                    TimetableSlot.period == params["period"],
                )
            )
            if t.id not in moving
        }
    )
    undo = _split(session, slots, eff, weekday=params["new_weekday"], period=params["new_period"])
    undo["cohabit"] = cohabit
    return undo


def _apply_add_teacher(session: Session, user: CurrentUser, params: dict[str, Any]) -> dict:
    uid = uuid.uuid4().hex
    email = (params.get("email") or "").strip().lower() or f"gv-{uid[:10]}@chua-co-email.local"
    session.add(
        User(
            id=uid,
            tenant_id=user.tenant_id,
            email=email,
            name=params["name"].strip(),
            role="teacher",
            department=(params.get("department") or "").strip() or None,
            password_hash=hash_password(secrets.token_urlsafe(24)),
        )
    )
    session.flush()
    return {"user_id": uid}


def _used(session: Session, slot_ids: list[str], eff: date | None = None) -> bool:
    if not slot_ids:
        return False
    stmt = (
        select(CasePeriod.id)
        .join(Case, Case.id == CasePeriod.case_id)
        .where(CasePeriod.slot_id.in_(slot_ids), Case.state.in_(_LIVE_CASE_STATES))
    )
    if eff is not None:
        stmt = stmt.where(CasePeriod.date >= eff)
    return session.scalar(stmt.limit(1)) is not None


def _revert_slots(session: Session, user: CurrentUser, undo: dict, eff: date) -> None:
    created = list(undo.get("created") or [])
    edited = list(undo.get("edited") or [])
    if _used(session, created) or _used(session, [e["id"] for e in edited], eff):
        raise InvalidTransition("Lịch mới đã có đơn nghỉ hoặc dạy thay gắn vào; xử lý các đơn đó trước khi hoàn tác")
    origin = {new: old["id"] for new, old in zip(created, undo.get("closed") or [], strict=False)}
    if created:
        for p in session.scalars(select(CasePeriod).where(CasePeriod.slot_id.in_(created))):
            p.slot_id = origin.get(p.slot_id)
        session.flush()

    def _slot(sid: str) -> TimetableSlot:
        slot = session.scalar(tenant_select(TimetableSlot, user).where(TimetableSlot.id == sid))
        if slot is None:
            raise InvalidTransition("Thời khóa biểu đã thay đổi sau khi áp dụng; không hoàn tác tự động được")
        return slot

    for sid in created:
        session.delete(_slot(sid))
    session.flush()
    for c in undo.get("closed") or []:
        _slot(c["id"]).valid_to = date.fromisoformat(c["valid_to"]) if c["valid_to"] else None
    for e in edited:
        slot = _slot(e["id"])
        for k, v in e.items():
            if k != "id":
                setattr(slot, k, v)
    session.flush()


def _revert_add_teacher(session: Session, user: CurrentUser, undo: dict, eff: date) -> None:
    uid = undo.get("user_id")
    new = session.scalar(tenant_select(User, user).where(User.id == uid)) if uid else None
    if new is None:
        return
    in_use = (
        session.scalar(select(TimetableSlot.id).where(TimetableSlot.teacher_id == uid).limit(1))
        or session.scalar(select(Case.id).where(or_(Case.requester_id == uid, Case.approver_id == uid)).limit(1))
        or session.scalar(select(ApprovalStep.id).where(ApprovalStep.approver_id == uid).limit(1))
        or session.scalar(select(SubstituteProposal.id).where(SubstituteProposal.teacher_id == uid).limit(1))
        or session.scalar(
            select(LessonHandover.id)
            .where(or_(LessonHandover.created_by == uid, LessonHandover.updated_by == uid))
            .limit(1)
        )
    )
    if in_use:
        raise InvalidTransition("Giáo viên mới đã có lịch dạy, đơn, bố trí hoặc bàn giao; không hoàn tác được")
    pending = session.scalars(tenant_select(DataChange, user).where(DataChange.status == "proposed"))
    if any((c.params or {}).get("to_teacher_id") == uid for c in pending):
        raise InvalidTransition(
            "Giáo viên mới đang được nêu trong đề xuất chờ áp dụng; bỏ đề xuất đó trước khi hoàn tác"
        )
    session.delete(new)
    session.flush()


_APPLY = {"reassign": _apply_reassign, "move_period": _apply_move, "add_teacher": _apply_add_teacher}
_REVERT = {"reassign": _revert_slots, "move_period": _revert_slots, "add_teacher": _revert_add_teacher}
