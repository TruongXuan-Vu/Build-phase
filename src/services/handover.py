"""Bàn giao bài dạy từ giáo án: bản nháp theo từng tiết (Trợ lý) và ghi chú đã xác nhận (`LessonHandover`).

Nguồn nội dung là GIÁO ÁN / LỜI của người xin nghỉ, không phải chương trình hay SGK (không RAG). Luật:

- Trợ lý chỉ ĐỀ XUẤT: `draft_from_text` không ghi gì. Chỉ `save_notes` (nút xác nhận do server sinh, có `version`) mới ghi,
  và ghi một dòng `audit_log` (`handover.save`) chỉ chứa id tiết, KHÔNG chứa nội dung giáo án. Không log nội dung.
- Lớp, môn, tiết, ngày LẤY TỪ DB (bảng `case_periods`); LLM chỉ được trả về KHÓA tiết ("p1", "p2"...) và chữ. Khóa lạ
  hoặc câu không khớp tiết nào thì vào mục "chưa gán tiết"; LLM không tự tính hay bịa tiết.
- Không có LLM (hoặc LLM lỗi): bản nháp trống kèm lời nhắc, người nghỉ nhập tay từng tiết (nguồn `manual`).
- Quyền: chỉ người xin nghỉ ghi/sửa, và chỉ tiết chưa diễn ra (ngày >= hôm nay) và chưa báo xong. Đọc: người xin nghỉ
  (mọi tiết), người điều phối/duyệt của ca (mọi tiết), người thay hiện tại của tiết (chỉ tiết của mình, và chỉ khi đơn
  đang ở trạng thái đã duyệt: đơn bị hủy sau duyệt thì người thay không còn thấy).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core import clock
from src.core import period_fsm as pf
from src.core.approval_config import ApprovalConfig
from src.core.auth import CurrentUser
from src.core.errors import Forbidden, InvalidTransition, NotFound, ValidationFailed, VersionConflict
from src.core.labels import fmt_date
from src.db.models import Case, CasePeriod, LessonHandover, SubstituteProposal, User
from src.services import cases as case_svc
from src.services import periods
from src.services.audit import record_audit

MAX_TEXT = 20000  # độ dài tối đa của giáo án dán vào
FIELDS = ("lesson_title", "content", "homework", "remarks")
FIELD_LIMITS = {"lesson_title": 300, "content": 4000, "homework": 2000, "remarks": 2000}
MAX_UNASSIGNED = 20
SOURCES = ("llm", "manual")  # dòng cũ trong DB có thể còn "offline" (bộ tách bằng luật đã bỏ): chỉ đọc
AUDIT_SAVE = "handover.save"
# Người dạy thay chỉ thấy ghi chú sau khi đơn được duyệt (docs/ui-v2.md): các trạng thái sau duyệt, kể cả đã hoàn thành
SUBSTITUTE_VISIBLE_STATES = pf.POST_APPROVAL_STATES | {pf.COMPLETED}


# ---------- schema output của LLM ----------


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


# ---------- kiểu dữ liệu ----------


@dataclass(frozen=True)
class NoteInput:
    """Một ghi chú người dùng gửi lên để lưu. `version` = 0: tiết chưa có ghi chú; khác 0: phải bằng version hiện tại."""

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
    version: int = 0  # version của ghi chú hiện có của tiết này (0 = chưa có); gửi lại khi xác nhận

    def empty(self) -> bool:
        return not (self.lesson_title or self.content or self.homework or self.remarks)


@dataclass(frozen=True)
class Draft:
    case: Case
    notes: list[DraftNote]  # chỉ các tiết có nội dung
    unassigned: list[str] = field(default_factory=list)
    source: str = "manual"  # llm | manual
    warning: str | None = None  # vd LLM lỗi hay chưa cấu hình: nhắc nhập tay


# ---------- quyền và tiết ----------


def is_editable_period(p: CasePeriod, today: date) -> bool:
    """Tiết nhận ghi chú: có số tiết thật (không phải tiết đại diện cả ca), chưa diễn ra, chưa báo xong."""
    return p.period is not None and p.date >= today and p.status != pf.DONE


def note_periods(session: Session, case: Case) -> list[CasePeriod]:
    return [p for p in periods.list_periods(session, case) if p.period is not None]


def write_denial(case: Case, user: CurrentUser) -> str | None:
    """Lý do KHÔNG ghi được ở cấp ca (None = được). Nút trên thẻ dùng đúng hàm này nên không lệch với endpoint."""
    if user.id != case.requester_id:
        return "Chỉ người xin nghỉ được bàn giao bài dạy của đơn này"
    if case.state not in pf.POST_APPROVAL_STATES:
        return "Đơn chưa được duyệt nên chưa có tiết để bàn giao"
    return None


def case_denial(session: Session, case: Case, user: CurrentUser) -> str | None:
    """Như `write_denial` nhưng xét thêm: còn tiết nào ghi được không."""
    if (why := write_denial(case, user)) is not None:
        return why
    if not any(is_editable_period(p, clock.today()) for p in note_periods(session, case)):
        return (
            "Không còn tiết nào chưa diễn ra để bàn giao (đơn không có thời khóa biểu thì chưa bàn giao theo tiết được)"
        )
    return None


def _require_author(session: Session, user: CurrentUser, case_id: str, cfg: ApprovalConfig) -> Case:
    case = case_svc.get_case(session, user, case_id, cfg)
    if (why := write_denial(case, user)) is not None:
        if user.id != case.requester_id:
            raise Forbidden(why)
        raise InvalidTransition(why)
    return case


def is_observer(session: Session, user: CurrentUser, case: Case, cfg: ApprovalConfig) -> bool:
    """Người duyệt/điều phối CỦA CA NÀY (cùng phạm vi với `cards.is_observer`): Ban Giám hiệu, quản trị, tổ trưởng cùng
    tổ với người xin nghỉ."""
    if user.role in cfg.deciding_roles or user.role in case_svc.EXTRA_VIEW_ALL_ROLES:
        return True
    if cfg.coordinator_scope(user.role) == "department" and user.department is not None:
        requester = session.get(User, case.requester_id)
        return requester is not None and requester.department == user.department
    return False


def visible_notes(session: Session, user: CurrentUser, case: Case, cfg: ApprovalConfig) -> list[LessonHandover]:
    """Ghi chú của ca như `user` được thấy (ca phải nằm trong phạm vi xem của họ)."""
    rows = list(
        session.scalars(
            select(LessonHandover).where(LessonHandover.case_id == case.id, LessonHandover.tenant_id == case.tenant_id)
        )
    )
    if user.id == case.requester_id or is_observer(session, user, case, cfg):
        keep = rows
    elif case.state not in SUBSTITUTE_VISIBLE_STATES:
        keep = []  # người dạy thay chỉ thấy ghi chú khi đơn đang ở trạng thái đã duyệt (không còn khi đơn bị hủy)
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
    """Ghi chú của MỘT tiết nếu `user` được xem (dùng cho công cụ chỉ đọc)."""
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


# ---------- làm sạch ----------


def clean(value: str | None, name: str) -> str:
    """Gọn khoảng trắng đầu/cuối, cắt theo giới hạn của trường."""
    return (value or "").strip()[: FIELD_LIMITS[name]].strip()


def _catalog(rows: list[CasePeriod]) -> dict[str, CasePeriod]:
    return {f"p{i}": p for i, p in enumerate(rows, 1)}


def period_label(p: CasePeriod) -> str:
    """ "Tiết 3 ngày 24/11/2026 lớp 8A môn Toán": toàn bộ lấy từ DB."""
    cls = f" lớp {p.class_id}" if p.class_id else ""
    subj = f" môn {p.subject}" if p.subject else ""
    return f"Tiết {p.period} ngày {fmt_date(p.date)}{cls}{subj}"


# ---------- tách giáo án: LLM ----------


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


# ---------- chuẩn hóa kết quả tách -> bản nháp ----------


def build_draft(
    case: Case,
    editable: list[CasePeriod],
    extraction: LLMHandover,
    existing: dict[str, LessonHandover],
    *,
    source: str,
    warning: str | None = None,
) -> Draft:
    """Gắn kết quả tách vào CÁC TIẾT CÓ THẬT trong DB. Khóa lạ, tiết không nhận được ghi chú, ghi chú trống: không bịa
    tiết mới, mà đưa chữ vào "chưa gán tiết". Hai ghi chú cùng một tiết thì gộp (nối nội dung)."""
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
    """Bản nháp ghi chú theo tiết từ giáo án dán vào. KHÔNG ghi DB. `extractor(text, catalog)` thay được bộ tách (test)."""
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
    except Exception:  # noqa: BLE001 - LLM lỗi/trả sai schema: nhắc nhập tay, KHÔNG log nội dung giáo án
        return _manual_draft(case, text, MANUAL_LLM_FAILED)
    existing = {
        n.case_period_id: n for n in session.scalars(select(LessonHandover).where(LessonHandover.case_id == case.id))
    }
    draft = build_draft(case, editable, extraction, existing, source="llm")
    if not draft.notes and not draft.unassigned:  # không tách được gì: giữ chữ gốc để người dùng tự nhập từng tiết
        draft = _manual_draft(case, text, None)
    return draft


MANUAL_NO_LLM = "Trợ lý chưa được cấu hình nên không tách giáo án theo tiết; hãy nhập tay ghi chú từng tiết"
MANUAL_LLM_FAILED = "Trợ lý chưa đọc được giáo án lúc này; hãy nhập tay ghi chú từng tiết hoặc thử lại sau"


def _manual_draft(case: Case, text: str, warning: str | None) -> Draft:
    """Bản nháp không có ghi chú nào: chữ gốc theo đoạn nằm ở "chưa gán tiết" để người dùng chép vào từng tiết."""
    return Draft(case, [], [p for p in (s.strip() for s in text.split("\n\n")) if p][:MAX_UNASSIGNED], "manual", warning)


# ---------- ghi ----------


def save_notes(
    session: Session,
    user: CurrentUser,
    case_id: str,
    items: list[NoteInput],
    cfg: ApprovalConfig,
    *,
    source: str = "manual",
) -> list[LessonHandover]:
    """Lưu (thêm hoặc sửa) ghi chú sau khi người xin nghỉ xác nhận. Kiểm hết rồi mới ghi: một mục sai thì không ghi mục nào.
    Chỉ flush; tầng gọi commit. Audit không chứa nội dung."""
    if source not in SOURCES:
        raise ValidationFailed("Nguồn ghi chú không hợp lệ", fields=["source"])
    case = _require_author(session, user, case_id, cfg)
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
    for p, values, cur, _v in planned:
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
        else:
            cur.version += 1
        for name, value in values.items():
            setattr(cur, name, value or None)
        cur.source, cur.updated_by, cur.updated_at = source, user.id, now
        saved.append(cur)
    try:
        session.flush()
    except IntegrityError:  # hai yêu cầu cùng tạo ghi chú của một tiết: yêu cầu sau coi như lệch version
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
