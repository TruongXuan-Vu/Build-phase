from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core import clock
from src.core import period_fsm as pf
from src.core.approval_config import ApprovalConfig
from src.core.auth import CurrentUser
from src.core.errors import Forbidden, InvalidTransition, NotFound, ValidationFailed, VersionConflict
from src.core.fsm import AWAITING_APPROVAL, EDITABLE_STATES, RETURNED
from src.core.labels import fmt_date
from src.db.models import Case, CasePeriod, LessonHandover, SubstituteProposal, User
from src.services import cases as case_svc
from src.services import periods
from src.services.audit import record_audit

MAX_TEXT = 20000
FIELDS = ("lesson_title", "content", "homework", "remarks")
FIELD_LIMITS = {"lesson_title": 300, "content": 4000, "homework": 2000, "remarks": 2000}
MAX_UNASSIGNED = 20
SOURCES = ("llm", "manual")
AUDIT_SAVE = "handover.save"
WRITABLE_STATES = pf.POST_APPROVAL_STATES | {AWAITING_APPROVAL, RETURNED}
SUBSTITUTE_VISIBLE_STATES = pf.POST_APPROVAL_STATES | {pf.COMPLETED}


class LLMNote(BaseModel):
    period_key: str = Field(description='Khóa tiết trong danh sách, vd "p1". KHÔNG tự đặt khóa khác.')
    lesson_title: str = Field(default="", description="Tên bài (để ghi sổ đầu bài), đúng chữ trong giáo án")
    content: str = Field(default="", description="Nội dung / tiến trình dạy, tóm tắt từ giáo án")
    homework: str = Field(default="", description="Bài tập giao về nhà, nếu có")
    remarks: str = Field(default="", description="Lưu ý: kiểm tra, ôn tập, dặn dò, nếu có")


class LLMHandover(BaseModel):
    """Output của bước tách giáo án. Không có ngày, lớp, môn hay số: chỉ khóa tiết và chữ lấy từ giáo án."""

    notes: list[LLMNote] = Field(default_factory=list)
    unassigned: list[str] = Field(
        default_factory=list, description="Các câu/đoạn của giáo án KHÔNG khớp tiết nào trong danh sách"
    )


@dataclass(frozen=True)
class NoteInput:
    period_id: str
    lesson_title: str | None = None
    content: str | None = None
    homework: str | None = None
    remarks: str | None = None
    version: int = 0


@dataclass(frozen=True)
class DraftNote:
    period: CasePeriod
    lesson_title: str = ""
    content: str = ""
    homework: str = ""
    remarks: str = ""
    version: int = 0

    def empty(self) -> bool:
        return not (self.lesson_title or self.content or self.homework or self.remarks)


@dataclass(frozen=True)
class Draft:
    case: Case
    notes: list[DraftNote]
    unassigned: list[str] = field(default_factory=list)
    source: str = "manual"
    warning: str | None = None


def is_editable_period(p: CasePeriod, today: date) -> bool:
    return p.period is not None and p.date >= today and p.status != pf.DONE


def note_periods(session: Session, case: Case) -> list[CasePeriod]:
    return [p for p in periods.list_periods(session, case) if p.period is not None]


def write_denial(case: Case, user: CurrentUser) -> str | None:
    if user.id != case.requester_id:
        return "Chỉ người xin nghỉ được bàn giao bài dạy của đơn này"
    if case.state in EDITABLE_STATES:
        return "Gửi đơn rồi mới bàn giao được bài dạy từng tiết"
    if case.state not in WRITABLE_STATES:
        return "Đơn đã kết thúc nên không sửa bàn giao được nữa"
    return None


def case_denial(session: Session, case: Case, user: CurrentUser) -> str | None:
    if (why := write_denial(case, user)) is not None:
        return why
    if not any(is_editable_period(p, clock.today()) for p in note_periods(session, case)):
        return (
            "Không còn tiết nào chưa diễn ra để bàn giao (đơn không có thời khóa biểu thì chưa bàn giao theo tiết được)"
        )
    return None


def _require_author(
    session: Session, user: CurrentUser, case_id: str, cfg: ApprovalConfig, *, lock: bool = False
) -> Case:
    case = case_svc.get_case(session, user, case_id, cfg)
    if lock:
        session.refresh(case, with_for_update=True)
    if (why := write_denial(case, user)) is not None:
        if user.id != case.requester_id:
            raise Forbidden(why)
        raise InvalidTransition(why)
    return case


def is_observer(session: Session, user: CurrentUser, case: Case, cfg: ApprovalConfig) -> bool:
    if user.role in cfg.deciding_roles or user.role in case_svc.EXTRA_VIEW_ALL_ROLES:
        return True
    if cfg.coordinator_scope(user.role) == "department" and user.department is not None:
        requester = session.get(User, case.requester_id)
        return requester is not None and requester.department == user.department
    return False


def visible_notes(session: Session, user: CurrentUser, case: Case, cfg: ApprovalConfig) -> list[LessonHandover]:
    rows = list(
        session.scalars(
            select(LessonHandover).where(LessonHandover.case_id == case.id, LessonHandover.tenant_id == case.tenant_id)
        )
    )
    if user.id == case.requester_id or is_observer(session, user, case, cfg):
        keep = rows
    elif case.state not in SUBSTITUTE_VISIBLE_STATES:
        keep = []
    else:
        mine = {
            p.case_period_id
            for p in session.scalars(
                select(SubstituteProposal).where(
                    SubstituteProposal.case_id == case.id,
                    SubstituteProposal.teacher_id == user.id,
                    SubstituteProposal.status.in_(("assigned", "exemption_requested", "done")),
                )
            )
        }
        keep = [n for n in rows if n.case_period_id in mine]
    order = {p.id: (p.date, p.period or 0) for p in periods.list_periods(session, case)}
    return sorted(keep, key=lambda n: order.get(n.case_period_id, (date.max, 0)))


def notes_for_period(
    session: Session, user: CurrentUser, tenant_id: str, period_id: str, cfg: ApprovalConfig
) -> LessonHandover | None:
    note = session.scalars(
        select(LessonHandover).where(LessonHandover.case_period_id == period_id, LessonHandover.tenant_id == tenant_id)
    ).first()
    if note is None:
        return None
    try:
        case = case_svc.get_case(session, user, note.case_id, cfg)
    except NotFound:
        return None
    return next((n for n in visible_notes(session, user, case, cfg) if n.id == note.id), None)


def clean(value: str | None, name: str) -> str:
    return (value or "").strip()[: FIELD_LIMITS[name]].strip()


def _catalog(rows: list[CasePeriod]) -> dict[str, CasePeriod]:
    return {f"p{i}": p for i, p in enumerate(rows, 1)}


def period_label(p: CasePeriod) -> str:
    cls = f" lớp {p.class_id}" if p.class_id else ""
    subj = f" môn {p.subject}" if p.subject else ""
    return f"Tiết {p.period} ngày {fmt_date(p.date)}{cls}{subj}"


def _llm_prompt(text: str, catalog: dict[str, CasePeriod]) -> str:
    from src.agents.prompts import load_prompt

    listing = "\n".join(f"{k}: {period_label(p)}" for k, p in catalog.items())
    return load_prompt("handover_extract.md").replace("{{catalog}}", listing).replace("{{text}}", text)


def llm_extract(text: str, catalog: dict[str, CasePeriod]) -> LLMHandover:
    from src.services.llm import get_structured_llm

    result = get_structured_llm("generate", LLMHandover).invoke(_llm_prompt(text, catalog))
    if isinstance(result, dict):
        result = LLMHandover.model_validate(result)
    return result


def build_draft(
    case: Case,
    editable: list[CasePeriod],
    extraction: LLMHandover,
    existing: dict[str, LessonHandover],
    *,
    source: str,
    warning: str | None = None,
) -> Draft:
    catalog = _catalog(editable)
    unassigned = [u.strip() for u in extraction.unassigned if u and u.strip()]
    merged: dict[str, dict[str, str]] = {}
    for n in extraction.notes:
        period = catalog.get(n.period_key.strip().lower())
        values = {name: clean(getattr(n, name), name) for name in FIELDS}
        if period is None:
            unassigned.extend(
                v for v in (values["lesson_title"], values["content"], values["homework"], values["remarks"]) if v
            )
            continue
        if not any(values.values()):
            continue
        cur = merged.setdefault(period.id, {name: "" for name in FIELDS})
        for name in FIELDS:
            cur[name] = clean(
                f"{cur[name]}\n{values[name]}" if cur[name] and values[name] else cur[name] or values[name], name
            )
    notes = [
        DraftNote(p, **merged[p.id], version=existing[p.id].version if p.id in existing else 0)
        for p in editable
        if p.id in merged
    ]
    return Draft(case, notes, unassigned[:MAX_UNASSIGNED], source=source, warning=warning)


def draft_from_text(
    session: Session,
    user: CurrentUser,
    case_id: str,
    text: str,
    cfg: ApprovalConfig,
    *,
    extractor=None,
    use_llm: bool | None = None,
) -> Draft:
    from src.services.llm import llm_enabled

    case = _require_author(session, user, case_id, cfg)
    text = (text or "").strip()
    if not text:
        raise ValidationFailed("Hãy dán giáo án hoặc gõ nội dung cần bàn giao", fields=["text"])
    if len(text) > MAX_TEXT:
        raise ValidationFailed(f"Giáo án dài quá {MAX_TEXT} ký tự; hãy chia nhỏ", fields=["text"])
    today = clock.today()
    editable = [p for p in note_periods(session, case) if is_editable_period(p, today)]
    if not editable:
        raise InvalidTransition(case_denial(session, case, user) or "Không còn tiết nào để bàn giao")
    if extractor is None and not (llm_enabled() if use_llm is None else use_llm):
        return _manual_draft(case, text, MANUAL_NO_LLM)
    try:
        extraction = (extractor or llm_extract)(text, _catalog(editable))
    except Exception:
        return _manual_draft(case, text, MANUAL_LLM_FAILED)
    existing = {
        n.case_period_id: n for n in session.scalars(select(LessonHandover).where(LessonHandover.case_id == case.id))
    }
    draft = build_draft(case, editable, extraction, existing, source="llm")
    if not draft.notes and not draft.unassigned:
        draft = _manual_draft(case, text, None)
    return draft


MANUAL_NO_LLM = "Trợ lý chưa được cấu hình nên không tách giáo án theo tiết; hãy nhập tay ghi chú từng tiết"
MANUAL_LLM_FAILED = "Trợ lý chưa đọc được giáo án lúc này; hãy nhập tay ghi chú từng tiết hoặc thử lại sau"


def _manual_draft(case: Case, text: str, warning: str | None) -> Draft:
    return Draft(case, [], [p for p in (s.strip() for s in text.split("\n\n")) if p][:MAX_UNASSIGNED], "manual", warning)


def save_notes(
    session: Session,
    user: CurrentUser,
    case_id: str,
    items: list[NoteInput],
    cfg: ApprovalConfig,
    *,
    source: str = "manual",
) -> list[LessonHandover]:
    if source not in SOURCES:
        raise ValidationFailed("Nguồn ghi chú không hợp lệ", fields=["source"])
    case = _require_author(session, user, case_id, cfg, lock=True)
    if not items:
        raise ValidationFailed("Không có ghi chú nào để lưu", fields=["notes"])
    seen: set[str] = set()
    by_id = {p.id: p for p in note_periods(session, case)}
    existing = {
        n.case_period_id: n for n in session.scalars(select(LessonHandover).where(LessonHandover.case_id == case.id))
    }
    today = clock.today()
    planned: list[tuple[CasePeriod, dict[str, str], LessonHandover | None, int]] = []
    for it in items:
        p = by_id.get(it.period_id)
        if p is None:
            raise ValidationFailed("Tiết không thuộc đơn này, hoặc là tiết đại diện cả ca", fields=["period_id"])
        if it.period_id in seen:
            raise ValidationFailed("Mỗi tiết chỉ gửi một ghi chú", fields=["period_id"])
        seen.add(it.period_id)
        if not is_editable_period(p, today):
            raise InvalidTransition(f"{period_label(p)} đã diễn ra hoặc đã báo xong nên không sửa ghi chú được")
        values = {name: clean(getattr(it, name), name) for name in FIELDS}
        if not any(values.values()):
            raise ValidationFailed(f"Ghi chú của {period_label(p)} đang trống", fields=["lesson_title", "content"])
        cur = existing.get(p.id)
        if (cur.version if cur else 0) != it.version:
            have = cur.version if cur else 0
            raise VersionConflict(
                f"Ghi chú của {period_label(p)} đã đổi (hiện tại {have}, bạn gửi {it.version}); tải lại rồi thử lại"
            )
        planned.append((p, values, cur, it.version))
    now = clock.now()
    saved: list[LessonHandover] = []
    for _p, _values, cur, version in planned:
        if cur is None:
            continue
        claimed = session.execute(
            update(LessonHandover)
            .where(LessonHandover.id == cur.id, LessonHandover.version == version)
            .values(version=version + 1)
        )
        if claimed.rowcount != 1:
            session.rollback()
            raise VersionConflict("Ghi chú vừa được người khác lưu; tải lại rồi thử lại")
        session.refresh(cur)
    for p, values, cur, _version in planned:
        if cur is None:
            cur = LessonHandover(
                id=str(uuid.uuid4()),
                tenant_id=case.tenant_id,
                case_id=case.id,
                case_period_id=p.id,
                version=1,
                created_by=user.id,
                created_at=now,
            )
            session.add(cur)
        for name, value in values.items():
            setattr(cur, name, value or None)
        cur.source, cur.updated_by, cur.updated_at = source, user.id, now
        saved.append(cur)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise VersionConflict("Ghi chú vừa được người khác lưu; tải lại rồi thử lại") from None
    record_audit(
        session,
        tenant_id=case.tenant_id,
        action=AUDIT_SAVE,
        actor_id=user.id,
        case_id=case.id,
        tool_result={
            "periods": [{"period_id": n.case_period_id, "version": n.version, "source": source} for n in saved]
        },
    )
    return saved
