"""Sửa dữ liệu trường sau khi nạp (go-production), nhóm "datachange".

Quản trị nói với Trợ lý (hoặc gửi thẳng tham số), hệ thống soạn một bản đề xuất (proposed) có các dòng Trước/Sau và kết
quả kiểm tra; quản trị áp dụng (applied) thì thời khóa biểu đổi TỪ NGÀY HIỆU LỰC và giáo viên liên quan được báo; hoàn tác
(reverted) được tới TRƯỚC ngày hiệu lực. Không nạp lại cả file (việc đó chỉ dùng khi sang học kỳ mới).

Ba loại thay đổi:
- reassign: một lớp-môn chuyển cho giáo viên khác từ một ngày.
- move_period: đổi một tiết của lớp-môn sang thứ/tiết khác từ một ngày.
- add_teacher: thêm tài khoản giáo viên.

Luật:
- Ngày hiệu lực không được ở quá khứ (không sửa lịch đã dạy).
- Trùng giờ (giáo viên dạy hai lớp cùng tiết, hoặc lớp có hai tiết cùng giờ) CHẶN áp dụng.
- Vượt định mức tiết/tuần (pack `substitute.workload_standard.periods_per_week`, mặc định 19) chỉ là CẢNH BÁO: định mức
  chỉ để thống kê (đã xác nhận với trường 18/11).
- Tiết sau ngày hiệu lực đang nằm trong đơn nghỉ đã duyệt CHẶN áp dụng (xử lý đơn trước), vì đổi lịch sẽ làm lệch tiết.
- Hai quản trị cùng áp dụng: chỉ một người thành công, người kia nhận 409.

Thời khóa biểu đổi bằng khoảng hiệu lực (`valid_from`, `valid_to`): dòng cũ đóng lại ở ngày trước ngày hiệu lực, dòng mới
bắt đầu từ ngày hiệu lực. Dòng bắt đầu từ ngày hiệu lực trở đi thì sửa tại chỗ. `undo` ghi đủ để hoàn tác chính xác.
"""

from __future__ import annotations

import re
import secrets
import unicodedata
import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from src.core import clock
from src.core.auth import CurrentUser, tenant_select
from src.core.errors import InvalidTransition, NotFound, ValidationFailed, VersionConflict
from src.core.labels import fmt_date
from src.core.security import hash_password
from src.db.datachange_models import DataChange
from src.db.models import Case, CasePeriod, SubstituteProposal, TimetableSlot, User
from src.services.audit import record_audit
from src.services.timetable_import import Aliases, fold

KINDS = ("reassign", "move_period", "add_teacher")
DEFAULT_WEEKLY_LIMIT = 19  # định mức THCS khi pack không khai báo
WEEKDAY_LABELS = {1: "Thứ Hai", 2: "Thứ Ba", 3: "Thứ Tư", 4: "Thứ Năm", 5: "Thứ Sáu", 6: "Thứ Bảy"}
_CLOSED_CASE_STATES = ("cancelled", "rejected")
_TEACHING_ROLES = frozenset({"teacher", "dept_head"})


@dataclass
class Preview:
    diff: list[dict[str, str]] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)  # chặn áp dụng
    warnings: list[str] = field(default_factory=list)  # chỉ báo
    clashes: list[dict[str, Any]] = field(default_factory=list)
    workload: dict[str, Any] | None = None
    notify: list[str] = field(default_factory=list)  # id giáo viên liên quan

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


# ---------- đọc câu nói ----------


def _ascii_lower(text: str) -> str:
    """Bỏ dấu, chữ thường, GIỮ NGUYÊN độ dài (mỗi ký tự thành đúng một ký tự) để cắt lại được chuỗi gốc theo vị trí."""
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
        return d if d >= today else date(today.year + 1, month, day)
    except ValueError as exc:
        raise ValidationFailed("Ngày hiệu lực không hợp lệ", fields=["text"]) from exc


def parse_text(text: str, today: date | None = None) -> dict[str, Any] | None:
    """Mẫu "Từ dd/mm[/yyyy], <Môn> lớp <Lớp> chuyển cho <tên>" thành tham số reassign; không khớp thì None.

    Parser luật (mock-first, không cần LLM). Tên người được giữ nguyên chữ gốc, resolve sang id ở bước sau."""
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


def resolve_teacher(session: Session, user: CurrentUser, name: str) -> User:
    """Tên (không phân biệt dấu, hoa thường) -> MỘT giáo viên của trường. Ưu tiên khớp cả họ tên, rồi khớp phần cuối tên,
    rồi chứa. Không thấy hoặc nhiều người khớp thì ValidationFailed (không đoán)."""
    needle = fold(name)
    if not needle:
        raise ValidationFailed("Chưa nêu giáo viên nhận", fields=["to_teacher_name"])
    teachers = [u for u in session.scalars(tenant_select(User, user)) if _TEACHING_ROLES & set(u.all_roles)]
    for tier in (
        [u for u in teachers if fold(u.name) == needle],
        [u for u in teachers if fold(u.name).endswith(" " + needle)],
        [u for u in teachers if needle in fold(u.name)],
    ):
        if len(tier) == 1:
            return tier[0]
        if len(tier) > 1:
            raise ValidationFailed(
                f'Có {len(tier)} giáo viên khớp tên "{name}"; hãy nói rõ họ và tên', fields=["to_teacher_name"]
            )
    raise ValidationFailed(f'Không tìm thấy giáo viên tên "{name}"', fields=["to_teacher_name"])


def _subject_key(subject: str) -> str:
    try:
        canonical = Aliases.load().canonical.get(fold(subject))
    except (OSError, ValueError):
        canonical = None
    return fold(canonical or subject)


# ---------- kiểm tra ----------


def weekly_limit(pack: Any) -> int:
    sub = getattr(pack, "substitute", None)
    std = getattr(sub, "workload_standard", None) if sub is not None else None
    return int(std.periods_per_week) if std is not None else DEFAULT_WEEKLY_LIMIT


def _overlapping(stmt, eff: date):
    return stmt.where(or_(TimetableSlot.valid_to.is_(None), TimetableSlot.valid_to >= eff))


def _active_on(s: TimetableSlot, day: date) -> bool:
    return s.valid_from <= day and (s.valid_to is None or day <= s.valid_to)


def _ranges_meet(a: TimetableSlot, b: TimetableSlot, eff: date) -> bool:
    """Hai dòng có cùng hiệu lực ở ít nhất một ngày từ `eff` trở đi."""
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
    return [s for s in session.scalars(stmt) if fold(s.subject) == key]


def _live_case_periods(session: Session, slot_ids: list[str], eff: date) -> int:
    if not slot_ids:
        return 0
    stmt = (
        select(func.count())
        .select_from(CasePeriod)
        .join(Case, Case.id == CasePeriod.case_id)
        .where(CasePeriod.slot_id.in_(slot_ids), CasePeriod.date >= eff, Case.state.not_in(_CLOSED_CASE_STATES))
    )
    return int(session.scalar(stmt) or 0)


def _teacher_clashes(
    session: Session,
    user: CurrentUser,
    teacher_id: str,
    moving: list[TimetableSlot],
    eff: date,
    at: tuple[int, int] | None,
) -> list[dict[str, Any]]:
    """Tiết của `teacher_id` trùng giờ với các tiết sẽ chuyển (ở giờ `at` nếu đổi tiết, không thì giờ của chính tiết)."""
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
    names = _names(session, user, {from_id, to_id})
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
    if live := _live_case_periods(session, [s.id for s in slots], eff):
        out.problems.append(f"{live} tiết từ ngày hiệu lực đang nằm trong đơn nghỉ đã duyệt; xử lý các đơn đó trước")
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
    if live := _live_case_periods(session, list(moving_ids), eff):
        out.problems.append(f"{live} tiết từ ngày hiệu lực đang nằm trong đơn nghỉ đã duyệt; xử lý các đơn đó trước")
    out.notify = teachers
    return out


def preview_add_teacher(session: Session, user: CurrentUser, pack: Any, params: dict[str, Any]) -> Preview:
    out = Preview()
    name = params["name"].strip()
    dept = (params.get("department") or "").strip()
    out.diff.append(
        {"field": "teacher", "before": "Chưa có", "after": f"Giáo viên mới: {name}" + (f", tổ {dept}" if dept else "")}
    )
    if params.get("email") and session.scalar(select(User.id).where(User.email == params["email"].lower())):
        out.problems.append("Email đã có tài khoản")
    if any(fold(u.name) == fold(name) for u in session.scalars(tenant_select(User, user))):
        out.warnings.append("Trường đã có người cùng tên; kiểm tra lại để không tạo trùng")
    return out


_PREVIEW = {"reassign": preview_reassign, "move_period": preview_move, "add_teacher": preview_add_teacher}


# ---------- vòng đời ----------


def _jsonable(params: dict[str, Any]) -> dict[str, Any]:
    return {k: (v.isoformat() if isinstance(v, date) else v) for k, v in params.items() if v is not None}


def _from_json(params: dict[str, Any]) -> dict[str, Any]:
    out = dict(params)
    out["effective_from"] = date.fromisoformat(out["effective_from"])
    return out


def normalize(session: Session, user: CurrentUser, raw: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """Đầu vào API/tool -> tham số đã chuẩn hóa (kèm câu nói gốc nếu có). Sai thì ValidationFailed."""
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
            params["to_teacher_id"] = resolve_teacher(session, user, params.get("to_teacher_name") or "").id
        elif session.scalar(tenant_select(User, user).where(User.id == params["to_teacher_id"])) is None:
            raise ValidationFailed("Không tìm thấy giáo viên nhận", fields=["to_teacher_id"])
        params.pop("to_teacher_name", None)
    return params, text


def preview(session: Session, user: CurrentUser, pack: Any, params: dict[str, Any]) -> Preview:
    return _PREVIEW[params["kind"]](session, user, pack, params)


def propose(session: Session, user: CurrentUser, pack: Any, raw: dict[str, Any]) -> DataChange:
    params, text = normalize(session, user, raw)
    pv = preview(session, user, pack, params)
    change = DataChange(
        id=uuid.uuid4().hex,
        tenant_id=user.tenant_id,
        kind=params["kind"],
        status="proposed",
        effective_from=params["effective_from"],
        source_text=text[:500] if text else None,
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
    """Thay đổi đã áp dụng có liên quan tới người gọi (giáo viên được báo)."""
    rows = session.scalars(tenant_select(DataChange, user).where(DataChange.status == "applied"))
    return sorted((c for c in rows if user.id in (c.notified or [])), key=lambda c: c.effective_from)


def _claim(session: Session, change: DataChange, frm: str, to: str, **values: Any) -> None:
    """Đổi trạng thái có điều kiện (chống hai người cùng thao tác): chỉ thành công nếu trạng thái và version chưa đổi."""
    res = session.execute(
        update(DataChange)
        .where(DataChange.id == change.id, DataChange.status == frm, DataChange.version == change.version)
        .values(status=to, version=change.version + 1, **values)
    )
    if res.rowcount != 1:
        raise VersionConflict("Thay đổi này vừa được người khác xử lý; tải lại để xem")
    session.refresh(change)


def apply(session: Session, user: CurrentUser, pack: Any, change_id: str) -> DataChange:
    change = get(session, user, change_id)
    if change.status != "proposed":
        raise InvalidTransition("Chỉ áp dụng được thay đổi đang chờ xem")
    if change.effective_from < clock.today():
        raise InvalidTransition("Ngày hiệu lực đã qua; hãy soạn lại thay đổi")
    params = _from_json(change.params)
    pv = preview(session, user, pack, params)  # kiểm lại trên dữ liệu hiện tại
    if pv.problems:
        raise InvalidTransition("Không áp dụng được: " + "; ".join(pv.problems))
    _claim(session, change, "proposed", "applied", applied_by=user.id, applied_at=clock.now())
    undo = _APPLY[change.kind](session, user, params)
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
    change = get(session, user, change_id)
    if change.status != "applied":
        raise InvalidTransition("Chỉ hoàn tác được thay đổi đã áp dụng")
    if clock.today() >= change.effective_from:
        raise InvalidTransition(f"Thay đổi đã có hiệu lực từ {fmt_date(change.effective_from)}, không hoàn tác được")
    _claim(session, change, "applied", "reverted", closed_by=user.id, closed_at=clock.now())
    _REVERT[change.kind](session, user, change.undo or {}, change.effective_from)
    session.flush()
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


# ---------- ghi thời khóa biểu ----------


def _split(session: Session, slots: list[TimetableSlot], eff: date, **new: Any) -> dict[str, list]:
    """Đổi các dòng từ ngày `eff`: dòng bắt đầu trước thì đóng lại và tạo dòng mới; dòng bắt đầu từ `eff` thì sửa tại chỗ."""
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
    return _split(session, slots, eff, weekday=params["new_weekday"], period=params["new_period"])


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
            password_hash=hash_password(secrets.token_urlsafe(24)),  # chưa đăng nhập được tới khi quản trị cấp mật khẩu
        )
    )
    session.flush()
    return {"user_id": uid}


def _used(session: Session, slot_ids: list[str], eff: date | None = None) -> bool:
    if not slot_ids:
        return False
    stmt = select(CasePeriod.id).where(CasePeriod.slot_id.in_(slot_ids))
    if eff is not None:
        stmt = stmt.where(CasePeriod.date >= eff)
    return session.scalar(stmt.limit(1)) is not None


def _revert_slots(session: Session, user: CurrentUser, undo: dict, eff: date) -> None:
    created = list(undo.get("created") or [])
    edited = list(undo.get("edited") or [])
    if _used(session, created) or _used(session, [e["id"] for e in edited], eff):
        raise InvalidTransition("Lịch mới đã có đơn nghỉ hoặc dạy thay gắn vào; xử lý các đơn đó trước khi hoàn tác")
    for sid in created:
        slot = session.scalar(tenant_select(TimetableSlot, user).where(TimetableSlot.id == sid))
        if slot is not None:
            session.delete(slot)
    session.flush()
    for c in undo.get("closed") or []:
        slot = session.scalar(tenant_select(TimetableSlot, user).where(TimetableSlot.id == c["id"]))
        if slot is not None:
            slot.valid_to = date.fromisoformat(c["valid_to"]) if c["valid_to"] else None
    for e in edited:
        slot = session.scalar(tenant_select(TimetableSlot, user).where(TimetableSlot.id == e["id"]))
        if slot is not None:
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
        or session.scalar(select(Case.id).where(Case.requester_id == uid).limit(1))
        or session.scalar(select(SubstituteProposal.id).where(SubstituteProposal.teacher_id == uid).limit(1))
    )
    if in_use:
        raise InvalidTransition("Giáo viên mới đã có lịch dạy hoặc đơn; không hoàn tác được")
    session.delete(new)
    session.flush()


_APPLY = {"reassign": _apply_reassign, "move_period": _apply_move, "add_teacher": _apply_add_teacher}
_REVERT = {"reassign": _revert_slots, "move_period": _revert_slots, "add_teacher": _revert_add_teacher}
