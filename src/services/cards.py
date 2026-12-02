"""Card builder: dựng THẺ và LUỒNG từ trạng thái ca/tiết + vai trò người xem (docs/card-schema.md).

Thẻ không lưu trong DB. Nút của thẻ (`actions`) SINH TỪ DỮ LIỆU, không do LLM viết, nên vẫn bấm được khi LLM lỗi, và không
có luật mới ở đây: mỗi nút hỏi lại ĐÚNG engine mà endpoint dùng (src/core/fsm.py, src/core/period_fsm.py) và luật vai trò
của route (src/core/role_rules.py). Engine trả lỗi thì nút khóa kèm `disabled_reason` là chính thông điệp đó; engine cho
qua thì nút bấm được và endpoint thật phải chấp nhận (có test đối chiếu từng nút với endpoint).

Phần thuần (không đụng DB): `build_case_cards`, `summarize_case_thread`. Đã bỏ ủy quyền duyệt (02/12/2026): không còn
luồng/thẻ ủy quyền; trường `delegation_id` của thẻ/luồng giữ cho đúng hợp đồng, luôn null.
Phần nạp dữ liệu: `load_case_input`, `cards_for_case`, `list_threads`, `get_thread`.
"""

from __future__ import annotations

import dataclasses
import re
from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core import clock
from src.core import period_fsm as pf
from src.core import role_rules as rules
from src.core.approval_config import ApprovalConfig
from src.core.auth import CurrentUser
from src.core.errors import Forbidden, InvalidTransition, NotFound
from src.core.fsm import (
    AWAITING_APPROVAL,
    CANCEL_REQUESTABLE_STATES,
    CANCELLED,
    CHANGES_REQUESTED,
    COMPLETED,
    EDITABLE_STATES,
    REJECTED,
    RETURNED,
    TERMINAL_STATES,
    Action,
    Actor,
    CaseFacts,
    apply_action,
    coordinator_authority,
)
from src.core.labels import (
    CASE_STATE_TONES,
    case_state_label,
    fmt_date,
    fmt_day_month,
    fmt_range,
    fmt_time,
    period_status_label,
)
from src.db.models import (
    ApprovalStep,
    AuditLog,
    Campus,
    Case,
    CasePeriod,
    LessonHandover,
    SubstituteProposal,
    User,
)
from src.models.cards import (
    ActionConfirm,
    ActionInput,
    ActionOption,
    Badge,
    Block,
    Card,
    CardAction,
    CheckItem,
    ChecksBlock,
    CitationBlock,
    Fact,
    FactsBlock,
    ImpactNote,
    ImpactNotesBlock,
    PeriodRow,
    PeriodRowsBlock,
    PersonRef,
    Proposal,
    Stamp,
    StatusRef,
    ThreadDetail,
    ThreadSummary,
    TimelineBlock,
    TimelineEvent,
)
from src.services import calendar, cover, periods, substitutes, suggestions
from src.services import cases as case_svc
from src.services import handover as handover_svc
from src.services.audit import list_audit
from src.services.calendar import leave_working_days as working_days
from src.services.handover import DraftNote

API = "/api/v1"
POST_APPROVAL_STATES = pf.POST_APPROVAL_STATES | {COMPLETED}
DONE_THREAD_DAYS = 14  # luồng đã đóng chỉ hiện ở sidebar trong ngần ấy ngày sau lần thay đổi cuối
MAX_THREADS = 200  # số luồng tối đa trả về
MAX_LOADED_CASES = 2000  # số ca tối đa nạp để dựng luồng (mới nhất trước)


# ---------- dữ liệu vào của builder (thuần) ----------


@dataclass(frozen=True)
class Person:
    id: str
    name: str
    role: str
    department: str | None = None
    roles: tuple[str, ...] = ()  # mọi vai trò (chính và phụ); trống thì coi như chỉ có `role`
    campus_id: str | None = None


@dataclass(frozen=True)
class Extras:
    """Dữ liệu phụ do tầng khác cấp (gợi ý người thay, bằng chứng quy chế). Mặc định rỗng: thẻ vẫn dựng đủ và nút vẫn đúng."""

    suggestions: Mapping[str, Proposal] = field(default_factory=dict)  # {period_id: đề xuất}
    checks: tuple[CheckItem, ...] = ()
    citations: tuple[CitationBlock, ...] = ()
    impact: tuple[ImpactNote, ...] = ()  # hệ quả của phương án ở thẻ period_plan
    replan_impact: tuple[ImpactNote, ...] = ()  # hệ quả của việc đổi người ở thẻ replan
    # {period_id: ghi chú bàn giao bài dạy} ĐÃ lọc theo quyền xem của người xem (handover.visible_notes)
    handovers: Mapping[str, LessonHandover] = field(default_factory=dict)


@dataclass(frozen=True)
class CaseCardInput:
    case: Case
    periods: list[tuple[CasePeriod, SubstituteProposal | None]]
    steps: list[ApprovalStep]
    audit: list[AuditLog]
    people: Mapping[str, Person]
    viewer: CurrentUser
    cfg: ApprovalConfig
    today: date
    exemptions_left: int | None  # số lần xin miễn còn lại của người xem trong ca (None = không giới hạn)
    campus_names: Mapping[str, str] = field(default_factory=dict)
    leave_type_names: Mapping[str, str] = field(default_factory=dict)
    extras: Extras = field(default_factory=Extras)
    # C-04: các đơn ĐÃ GỬI khác của cùng người trùng ngày với đơn này ("23/11 – 24/11 (mã …)"); chỉ cảnh báo, không chặn
    overlaps: tuple[str, ...] = ()
    # Ngày lễ trong khoảng nghỉ (T-022), để người đọc hiểu vì sao số ngày làm việc ít hơn số ngày lịch
    holidays: tuple[str, ...] = ()
    # Tổ của người xin nghỉ còn tổ trưởng khác không (hiệu trưởng/BGH chỉ điều phối dự phòng, xác nhận 18/11)
    department_head_available: bool = False
    # {period_id: phương án dự kiến (`planned`)} tổ trưởng chuẩn bị trước duyệt; chỉ thẻ của BGH/tổ trưởng dùng
    planned: Mapping[str, SubstituteProposal] = field(default_factory=dict)
    # Tiết người xem còn hạn xác nhận / từ chối phân công (cover.reply_open lúc dựng thẻ); xin miễn bị chặn ở các tiết này
    reply_open: frozenset[str] = frozenset()


def _picker_campus(inp: CaseCardInput) -> str | None:
    """Ô chọn người thay chỉ hiện người cùng cơ sở với đơn khi pack bật same_campus (server cũng chặn khi bố trí).
    Đơn không có cơ sở thì lấy cơ sở của người xin nghỉ, như cases.substitute_campus."""
    if not inp.cfg.substitute_same_campus:
        return None
    requester = inp.people.get(inp.case.requester_id)
    return inp.case.campus_id or (requester.campus_id if requester else None)


# ---------- tiện ích chung ----------


def case_thread_id(case_id: str) -> str:
    return f"case:{case_id}"


def _name(inp: CaseCardInput, user_id: str | None) -> str:
    person = inp.people.get(user_id or "")
    return person.name if person else "một người dùng"


_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")


def vi_dates(text: str) -> str:
    """Đổi ngày YYYY-MM-DD trong thông điệp của engine thành dd/mm/yyyy cho người Việt đọc."""
    return _ISO_DATE.sub(lambda m: f"{m.group(3)}/{m.group(2)}/{m.group(1)}", text)


def _try(fn: Callable[[], object]) -> str | None:
    """Chạy một kiểm tra của engine; trả thông điệp lỗi (ngày dd/mm/yyyy) nếu engine từ chối, None nếu cho qua."""
    try:
        fn()
    except (Forbidden, InvalidTransition) as exc:
        return vi_dates(exc.message)
    return None


def _aware(at: datetime) -> datetime:
    return at if at.tzinfo else at.replace(tzinfo=UTC)


def _case_facts(inp: CaseCardInput) -> CaseFacts:
    requester = inp.people.get(inp.case.requester_id)
    return CaseFacts(
        state=inp.case.state,
        requester_id=inp.case.requester_id,
        requester_role=requester.role if requester else "",
        requester_department=requester.department if requester else None,
        department_head_available=inp.department_head_available,
        requester_roles=requester.roles if requester else (),
        cancel_requested=inp.case.cancel_requested_at is not None,
        any_period_done=any(p.status == pf.DONE for p, _ in inp.periods),
    )


def _actor(inp: CaseCardInput) -> Actor:
    v = inp.viewer
    return Actor(v.id, v.role, v.department)


def _holder(prop: SubstituteProposal | None) -> str | None:
    return prop.teacher_id if prop is not None and prop.status in substitutes.ACTIVE_STATUSES else None


def _period_error(
    inp: CaseCardInput, p: CasePeriod, prop: SubstituteProposal | None, action: Action, option: str | None = None
) -> str | None:
    facts = pf.PeriodFacts(p.status, _holder(prop), p.date, periods.period_label(p))
    return _try(
        lambda: pf.apply_period_action(
            _case_facts(inp), facts, action, _actor(inp), inp.cfg, option=option, today=inp.today
        )
    )


def _period_action_state(
    inp: CaseCardInput,
    rows: list[tuple[CasePeriod, SubstituteProposal | None]],
    action: Action,
    option: str | None = None,
) -> tuple[list[tuple[CasePeriod, SubstituteProposal | None]], str | None]:
    """(các tiết engine cho phép, lý do khóa). Có ít nhất một tiết qua thì nút bấm được (endpoint chạy trên các tiết qua)."""
    ok: list[tuple[CasePeriod, SubstituteProposal | None]] = []
    first_error: str | None = None
    for p, prop in rows:
        err = _period_error(inp, p, prop, action, option)
        if err is None:
            ok.append((p, prop))
        elif first_error is None:
            first_error = err
    return ok, (None if ok else first_error or "Không có tiết nào áp dụng được")


def _route_denial(inp: CaseCardInput, allowed: tuple[str, ...], denied: Mapping[str, str] | None = None) -> str | None:
    return rules.role_denial(inp.viewer.role, allowed, denied)


def _action(
    inp: CaseCardInput,
    action_id: str,
    label: str,
    kind: str,
    *,
    path: str,
    method: str = "POST",
    body: dict[str, Any] | None = None,
    inputs: list[ActionInput] | None = None,
    confirm: ActionConfirm | None = None,
    headers: dict[str, str] | None = None,
    disabled_reason: str | None = None,
) -> CardAction:
    return CardAction(
        id=action_id,
        label=label,
        kind=kind,  # type: ignore[arg-type]
        method=method,  # type: ignore[arg-type]
        path=f"{API}{path}",
        headers=headers,
        body_template=body,
        inputs=inputs or [],
        confirm=confirm,
        disabled_reason=disabled_reason,
    )


def _period_options(rows: list[tuple[CasePeriod, SubstituteProposal | None]]) -> list[ActionOption]:
    return [ActionOption(value=p.id, label=_period_text(p)) for p, _ in rows]


def _period_text(p: CasePeriod) -> str:
    if p.period is None:
        return f"Ngày {fmt_date(p.date)}"
    cls = f" lớp {p.class_id}" if p.class_id else ""
    return f"Tiết {p.period} ngày {fmt_day_month(p.date)}{cls}"


def _selection_input(
    ok: list[tuple[CasePeriod, SubstituteProposal | None]],
    label: str,
    all_rows: list[tuple[CasePeriod, SubstituteProposal | None]] | None = None,
) -> ActionInput:
    """Chọn tiết cho nút: `options` và `default` chỉ gồm các tiết engine CHO PHÉP làm hành động này (`ok`), và luôn gửi
    `period_ids` tường minh (bắt buộc), KHÔNG để trống: endpoint hiểu "trống" là mọi tiết hợp lệ của người gọi, nên người
    vừa điều phối vừa dạy thay có thể bị tính nhầm sang tiết dạy bù (hoặc ngược lại). Nút khóa (không tiết nào qua) thì
    liệt kê mọi tiết để xem, không có mặc định."""
    rows = ok or all_rows or []
    return ActionInput(
        name="period_ids",
        kind="period_selection",
        label=label,
        required=True,
        default=[p.id for p, _ in ok] or None,
        options=_period_options(rows),
    )


# ---------- dấu "ai làm gì lúc nào" và dòng thời gian ----------

_ACTOR_FREE = {"case.create", "case.update"}


def _audit_phrase(entry: AuditLog) -> str:
    """Việc đã làm, không kèm chủ ngữ (vd "duyệt đơn"). Không bao giờ lộ mã hay tên công cụ."""
    detail = entry.tool_result or {}
    entries = detail.get("periods") or []
    n = len(entries)
    match entry.action:
        case "case.create":
            return "tạo đơn"
        case "case.update":
            return "sửa đơn"
        case "case.submit":
            return "gửi đơn chờ duyệt"
        case "case.approve":
            return "duyệt một phần, giữ lại tiết ngoại lệ" if detail.get("partial") else "duyệt đơn"
        case "case.reject":
            return "từ chối đơn"
        case "case.request_changes":
            return "yêu cầu sửa đơn"
        case "case.cancel":
            return "rút đơn"
        case "case.return":
            return "trả gói cho tổ trưởng bố trí lại"
        case "case.resubmit":
            return "gửi lại gói chờ duyệt"
        case "case.plan":
            return f"chuẩn bị phương án {n} tiết" if n else "chuẩn bị phương án"
        case "case.request_cancel":
            return "xin hủy nghỉ"
        case "case.approve_cancel":
            return "đồng ý hủy nghỉ"
        case "case.deny_cancel":
            return "không đồng ý hủy nghỉ"
        case "case.assign":
            m = sum(1 for e in entries if e.get("to") == "assigned") or n
            return f"bố trí người dạy thay {m} tiết"
        case "case.schedule_makeup":
            return f"xếp {n} tiết dạy bù" if n else "xếp dạy bù"
        case "case.request_exemption":
            return f"xin miễn {n} tiết" if n else "xin miễn"
        case "case.resolve_exemption":
            return {
                "keep": "giữ nguyên người thay",
                "replace": "đổi người thay",
                "makeup": "chuyển sang dạy bù",
            }.get(detail.get("option"), "xử lý xin miễn")
        case "cover.confirm":
            return "xác nhận dạy thay"
        case "cover.decline":
            return "từ chối dạy thay"  # không nêu lý do: thẻ có thể hiện cho người xin nghỉ
        case "cover.no_show":
            return "báo người dạy thay vắng"
        case "case.auto_done":
            return f"tự ghi đã dạy {n} tiết" if n else "tự ghi đã dạy"
        case "case.makeup_slot":
            return "hẹn giờ dạy bù"
        case "handover.save":
            return f"lưu ghi chú bàn giao {n} tiết" if n else "lưu ghi chú bàn giao"
        case "case.report_done":
            made_up = [e for e in entries if e.get("from") == "makeup"]
            if made_up and len(made_up) == n:
                return f"xác nhận đã dạy bù {n} tiết"
            return f"báo đã dạy xong {n} tiết" if n else "báo hoàn thành"
    return "cập nhật ca"


def _who(inp: CaseCardInput, actor_id: str | None) -> str:
    return "Bạn" if actor_id == inp.viewer.id else _name(inp, actor_id)


def _sentence(inp: CaseCardInput, entry: AuditLog) -> str:
    return f"{_who(inp, entry.actor_id)} đã {_audit_phrase(entry)}"


def _stamp(
    inp: CaseCardInput, actions: set[str], *, predicate: Callable[[AuditLog], bool] | None = None
) -> Stamp | None:
    """Dấu của lần thay đổi gần nhất thuộc nhóm `actions` (có thể do người khác làm trước người xem)."""
    for entry in reversed(inp.audit):
        if entry.action in actions and (predicate is None or predicate(entry)):
            at = _aware(entry.at)
            return Stamp(text=f"{_sentence(inp, entry)} lúc {fmt_time(at)}", at=at, actor_id=entry.actor_id)
    return None


def _timeline(inp: CaseCardInput, limit: int = 12) -> TimelineBlock | None:
    private = {"case.plan"} if inp.viewer.id == inp.case.requester_id else set()  # phương án dự kiến chưa báo ai
    events = [
        TimelineEvent(text=_sentence(inp, e), at=_aware(e.at), actor_id=e.actor_id)
        for e in inp.audit
        if e.at is not None and e.action not in private
    ]
    if not events:
        return None
    return TimelineBlock(title="Diễn biến", events=events[-limit:])


# ---------- khối dùng chung ----------


def _badge(state: str) -> Badge:
    return Badge(label=case_state_label(state), tone=CASE_STATE_TONES.get(state, "neutral"))  # type: ignore[arg-type]


def _campus(inp: CaseCardInput) -> str | None:
    return inp.campus_names.get(inp.case.campus_id or "")


def _leave(inp: CaseCardInput) -> str:
    return inp.leave_type_names.get(inp.case.leave_type, "Nghỉ phép")


def _case_facts_block(inp: CaseCardInput, *, with_requester: bool) -> FactsBlock:
    c = inp.case
    rows: list[Fact] = []
    if with_requester:
        requester = inp.people.get(c.requester_id)
        role = f" ({inp.cfg.role_label(requester.role)})" if requester else ""
        rows.append(Fact(label="Người xin nghỉ", value=f"{_name(inp, c.requester_id)}{role}"))
    if _campus(inp):
        rows.append(Fact(label="Cơ sở", value=_campus(inp) or ""))
    rows.append(Fact(label="Loại nghỉ", value=_leave(inp)))
    days = working_days(c.date_from, c.date_to)
    rows.append(
        Fact(label="Thời gian", value=f"{fmt_date(c.date_from)} – {fmt_date(c.date_to)} ({days} ngày làm việc)")
    )
    if inp.holidays:
        rows.append(
            Fact(label="Ngày lễ trong khoảng", value="; ".join(inp.holidays) + " (không tính là ngày làm việc)")
        )
    if c.urgent:
        rows.append(Fact(label="Mức độ", value="Nghỉ đột xuất, cần xử lý sớm"))
    rows.append(Fact(label="Lý do", value=c.reason))
    if inp.overlaps:
        rows.append(Fact(label="Trùng ngày", value="Trùng với đơn đã gửi: " + "; ".join(inp.overlaps)))
    return FactsBlock(rows=rows)


def _case_title(inp: CaseCardInput, *, mine: bool) -> str:
    c = inp.case
    span = fmt_range(c.date_from, c.date_to)
    return f"Đơn xin nghỉ {span}" if mine else f"{_name(inp, c.requester_id)} xin nghỉ {span}"


def _period_row(
    inp: CaseCardInput,
    p: CasePeriod,
    prop: SubstituteProposal | None,
    *,
    editable: bool,
    show_reason: bool,
    done_error: str | None = None,
    show_plan: bool = False,
) -> PeriodRow:
    """`show_plan`: chỉ thẻ của BGH/tổ trưởng: hiện người dự kiến (trước duyệt) và dấu tiết bị giữ lại."""
    holder = _holder(prop) or (prop.teacher_id if prop is not None and prop.status == substitutes.DONE else None)
    planned = inp.planned.get(p.id) if show_plan and holder is None and p.status == pf.OPEN else None
    suggestion = inp.extras.suggestions.get(p.id)
    tag: StatusRef | None = None
    if show_plan and p.held and p.status == pf.OPEN:
        tag = StatusRef(code="held", label="BGH giữ lại, chờ tổ trưởng chốt")
    elif planned is not None:
        tag = StatusRef(code="planned", label=f"Dự kiến: {_name(inp, planned.teacher_id)}")
    elif p.status == pf.MAKEUP:
        tag = StatusRef(code="makeup", label="Dạy bù")
    elif suggestion is not None and "exam_scheduled_in_affected_slot" in suggestion.warnings:
        tag = StatusRef(code="exam", label="Có kiểm tra")
    elif p.status in (pf.OPEN, pf.EXEMPTION_REQUESTED_PERIOD):
        tag = StatusRef(code="check", label="Kiểm tra")
    return PeriodRow(
        period_id=p.id,
        date=p.date,
        period=p.period,
        class_name=p.class_id,
        subject=p.subject,
        status=StatusRef(code=p.status, label=period_status_label(p.status)),
        current_teacher=PersonRef(id=holder, name=_name(inp, holder)) if holder else None,
        proposal=suggestion,
        makeup_date=p.makeup_date,
        exemption_reason=prop.exemption_reason
        if show_reason and prop and p.status == pf.EXEMPTION_REQUESTED_PERIOD
        else None,
        tag=tag,
        editable=editable,
        done_disabled_reason=done_error,
    )


def _extras_blocks(inp: CaseCardInput, *, checks: bool = False, impact: bool = False) -> list[Block]:
    blocks: list[Block] = []
    if checks and inp.extras.checks:
        blocks.append(ChecksBlock(title="Đã kiểm tra", items=list(inp.extras.checks)))
    if checks:
        blocks.extend(inp.extras.citations)
    if impact and inp.extras.impact:
        blocks.append(ImpactNotesBlock(title="Hệ quả nếu áp dụng", items=list(inp.extras.impact)))
    return blocks


# ---------- bàn giao bài dạy từ giáo án (hướng B) ----------

HANDOVER_FIELD_LABELS = (
    ("lesson_title", "Tên bài (ghi sổ đầu bài)"),
    ("content", "Nội dung"),
    ("homework", "Bài tập"),
    ("remarks", "Lưu ý"),
)


def _note_block(p: CasePeriod, note: LessonHandover | DraftNote | None, *, title: str | None = None) -> FactsBlock:
    """Ghi chú của một tiết dưới dạng khối `facts` (không cần khối mới): tiêu đề là tiết (lấy từ DB), mỗi dòng một trường."""
    rows = [Fact(label=label, value=v) for name, label in HANDOVER_FIELD_LABELS if note and (v := getattr(note, name))]
    return FactsBlock(
        title=title or f"{_period_text(p)}{' · ' + p.subject if p.subject else ''}",
        rows=rows or [Fact(label="Ghi chú", value="Chưa có")],
    )


def _lc(text: str) -> str:
    """Hạ chữ đầu câu (giữ nguyên tên lớp "8A")."""
    return text[:1].lower() + text[1:]


def _handover_rows(inp: CaseCardInput) -> list[CasePeriod]:
    return [p for p, _ in inp.periods if p.period is not None]


def _handover_denial(inp: CaseCardInput) -> str | None:
    """Vì sao người xem chưa bàn giao được (None = được). Cùng luật với endpoint: vai trò (route) + handover.write_denial."""
    if (why := _route_denial(inp, rules.requester_roles(inp.cfg), rules.requester_denied(inp.cfg))) is not None:
        return why
    if (why := handover_svc.write_denial(inp.case, inp.viewer)) is not None:
        return why
    if not any(handover_svc.is_editable_period(p, inp.today) for p in _handover_rows(inp)):
        return "Không còn tiết nào chưa diễn ra để bàn giao"
    return None


def _handover_notes_card(inp: CaseCardInput) -> Card | None:
    """Thẻ "Ghi chú bàn giao" cho người xin nghỉ (có nút nhập/sửa từng tiết, dùng được khi không có LLM) và cho người điều
    phối/duyệt (chỉ xem). Người thay thấy ghi chú ngay trên thẻ "Bạn được bố trí" của mình, không có thẻ này."""
    c, v = inp.case, inp.viewer
    rows = _handover_rows(inp)
    notes = inp.extras.handovers
    mine = v.id == c.requester_id
    if not rows or c.state not in POST_APPROVAL_STATES or (not mine and not notes):
        return None
    editable = [p for p in rows if handover_svc.is_editable_period(p, inp.today)]
    if mine and not editable and not notes:
        return None
    blocks: list[Block] = [_note_block(p, notes.get(p.id)) for p in rows if mine or p.id in notes]
    actions: list[CardAction] = []
    if mine:
        role_err = _handover_denial(inp)
        for p in editable:
            cur = notes.get(p.id)
            actions.append(
                _action(
                    inp,
                    f"handover_edit_{p.id}",
                    f"{'Sửa' if cur else 'Nhập'} ghi chú {_lc(_period_text(p))}",
                    "secondary",
                    method="PATCH",
                    path=f"/cases/{c.id}/handover/{p.id}",
                    body={"version": cur.version if cur else 0, **{n: "{{" + n + "}}" for n, _ in HANDOVER_FIELD_LABELS}},
                    inputs=[
                        ActionInput(
                            name=n, kind="note", label=label, required=n == "lesson_title", default=getattr(cur, n, None)
                        )
                        for n, label in HANDOVER_FIELD_LABELS
                    ],
                    disabled_reason=role_err,
                )
            )
    done = sum(1 for p in rows if p.id in notes)
    badge = (
        Badge(label=f"Đã ghi {done}/{len(rows)} tiết", tone="success" if done == len(rows) else "info")
        if done
        else Badge(label="Chưa bàn giao", tone="neutral")
    )
    return Card(
        id=f"{case_thread_id(c.id)}/handover_notes",
        type="handover_notes",
        thread_id=case_thread_id(c.id),
        case_id=c.id,
        version=c.version,
        title="Ghi chú bàn giao bài dạy",
        subtitle="Người dạy thay của từng tiết chỉ thấy ghi chú tiết của mình"
        if mine
        else f"Của {_name(inp, c.requester_id)}, theo từng tiết",
        badge=badge,
        blocks=blocks,
        actions=actions,
    )


# ---------- thẻ 1: own_request ----------


def _own_request(inp: CaseCardInput) -> Card:
    c, cfg = inp.case, inp.cfg
    facts = _case_facts(inp)
    actor = _actor(inp)
    role_err = _route_denial(inp, rules.requester_roles(cfg), rules.requester_denied(cfg))
    path = f"/cases/{c.id}"
    actions: list[CardAction] = []

    def engine(act: Action) -> str | None:
        return role_err or _try(lambda: apply_action(facts, act, actor, cfg))

    if c.state in EDITABLE_STATES:
        actions.append(
            _action(
                inp,
                "submit",
                "Gửi duyệt",
                "primary",
                path=f"{path}/submit",
                body={"version": c.version},
                disabled_reason=engine(Action.SUBMIT),
            )
        )
        # Đổi được cả loại nghỉ (chọn nhầm không phải hủy làm lại); chỉ khi pack có loại của đơn để ô chọn luôn có giá trị
        can_pick_type = c.leave_type in inp.leave_type_names
        actions.append(
            _action(
                inp,
                "edit",
                "Sửa đơn",
                "secondary",
                method="PATCH",
                path=path,
                body={"version": c.version}
                | ({"leave_type": "{{leave_type}}"} if can_pick_type else {})
                | {"date_from": "{{date_from}}", "date_to": "{{date_to}}", "reason": "{{reason}}"},
                inputs=([_leave_type_input(inp.leave_type_names, c.leave_type)] if can_pick_type else [])
                + [
                    ActionInput(name="date_from", kind="date", label="Từ ngày", required=True, default=c.date_from),
                    ActionInput(name="date_to", kind="date", label="Đến ngày", required=True, default=c.date_to),
                    ActionInput(name="reason", kind="note", label="Lý do", required=True, default=c.reason),
                ],
                disabled_reason=role_err,
            )
        )
    elif c.state == AWAITING_APPROVAL:
        actions.append(
            _action(
                inp,
                "edit",
                "Sửa đơn",
                "secondary",
                method="PATCH",
                path=path,
                body={"version": c.version, "reason": "{{reason}}"},
                inputs=[ActionInput(name="reason", kind="note", label="Lý do", required=True, default=c.reason)],
                disabled_reason="Đơn đang chờ duyệt nên chưa sửa được; người duyệt có thể yêu cầu sửa",
            )
        )
    if c.state in POST_APPROVAL_STATES and _handover_rows(inp):
        actions.append(
            _action(
                inp,
                "handover",
                "Bàn giao bài dạy",
                "secondary",
                path=f"/cases/{c.id}/handover/draft",
                body={"text": "{{text}}"},
                inputs=[
                    ActionInput(
                        name="text",
                        kind="note",
                        label="Dán giáo án hoặc gõ đại khái bài dạy từng tiết (Trợ lý tách theo tiết, bạn kiểm tra rồi mới lưu)",
                        required=True,
                    )
                ],
                disabled_reason=_handover_denial(inp),
            )
        )
    if c.state in CANCEL_REQUESTABLE_STATES:
        actions.append(
            _action(
                inp,
                "request_cancel",
                "Xin hủy nghỉ",
                "secondary",
                path=f"{path}/cancel-request",
                body={"version": c.version, "reason": "{{reason}}"},
                inputs=[ActionInput(name="reason", kind="note", label="Lý do xin hủy nghỉ", required=True)],
                confirm=ActionConfirm(
                    title="Gửi yêu cầu xin hủy nghỉ?",
                    consequence="Ban Giám hiệu đồng ý thì đơn bị hủy và người dạy thay được báo không cần dạy nữa.",
                    irreversible=False,
                ),
                disabled_reason=engine(Action.REQUEST_CANCEL),
            )
        )
    if c.state not in TERMINAL_STATES and c.state not in CANCEL_REQUESTABLE_STATES:  # đã duyệt: dùng xin hủy nghỉ
        actions.append(
            _action(
                inp,
                "cancel",
                "Hủy đơn",
                "danger",
                method="DELETE",
                path=path,
                headers={"If-Match": str(c.version)},
                confirm=ActionConfirm(
                    title="Hủy đơn xin nghỉ?",
                    consequence="Đơn chuyển sang Đã hủy và không mở lại được.",
                    irreversible=True,
                ),
                disabled_reason=engine(Action.CANCEL),
            )
        )

    blocks: list[Block] = [_case_facts_block(inp, with_requester=False)]
    decision = next((s for s in reversed(inp.steps) if s.decision in ("request_changes", "reject")), None)
    if decision and decision.note and c.state in (CHANGES_REQUESTED, REJECTED):
        label = "Ghi chú của người duyệt" if c.state == CHANGES_REQUESTED else "Lý do từ chối"
        blocks.append(FactsBlock(rows=[Fact(label=label, value=decision.note)]))
    if c.cancel_requested_at is not None and c.state in CANCEL_REQUESTABLE_STATES:
        blocks.append(FactsBlock(rows=[Fact(label="Xin hủy nghỉ", value="Đang chờ Ban Giám hiệu quyết định")]))
    if inp.periods and c.state in POST_APPROVAL_STATES:
        # Tiết BGH giữ lại chưa chốt: chưa báo giáo viên (chỉ một thông báo cho mỗi tiết, khi tổ trưởng chốt)
        rows = [
            _period_row(inp, p, prop, editable=False, show_reason=False)
            for p, prop in inp.periods
            if not (p.held and p.status == pf.OPEN)
        ]
        if rows:
            blocks.append(PeriodRowsBlock(title="Các tiết dạy thay", rows=rows))
        if len(rows) < len(inp.periods):
            blocks.append(
                FactsBlock(rows=[Fact(label="Còn lại", value="Một số tiết đang được tổ trưởng bố trí, sẽ báo sau")])
            )
    timeline = _timeline(inp)
    if timeline:
        blocks.append(timeline)
    subtitle = f"{_leave(inp)} · {working_days(c.date_from, c.date_to)} ngày làm việc"
    return Card(
        id=f"{case_thread_id(c.id)}/own_request",
        type="own_request",
        thread_id=case_thread_id(c.id),
        case_id=c.id,
        version=c.version,
        title=_case_title(inp, mine=True),
        subtitle=subtitle,
        badge=_badge(c.state),
        blocks=blocks,
        actions=actions,
        stamp=_stamp(inp, {a.action for a in inp.audit if a.action.startswith("case.")}),
    )


# ---------- thẻ 2: pending_approval ----------


def _pending_approval(inp: CaseCardInput) -> Card:
    c, cfg = inp.case, inp.cfg
    facts = _case_facts(inp)
    actor = _actor(inp)
    role_err = _route_denial(inp, rules.deciding_roles(cfg), rules.decider_denied(cfg))
    actions: list[CardAction] = []
    path = f"/cases/{c.id}/decision"
    if c.state == AWAITING_APPROVAL:

        def decide(act: Action) -> str | None:
            return role_err or _try(lambda: apply_action(facts, act, actor, cfg))

        actions = [
            _action(
                inp,
                "approve",
                "Duyệt đơn",
                "primary",
                path=path,
                body={"action": "approve", "version": c.version},
                confirm=ActionConfirm(
                    title="Duyệt đơn này?",
                    consequence="Đơn được duyệt và hệ thống tạo các tiết cần dạy thay. Không hoàn tác được.",
                    irreversible=True,
                ),
                disabled_reason=decide(Action.APPROVE),
            ),
            _action(
                inp,
                "request_changes",
                "Yêu cầu sửa",
                "secondary",
                path=path,
                body={"action": "request_changes", "note": "{{note}}", "version": c.version},
                inputs=[ActionInput(name="note", kind="note", label="Cần sửa gì", required=True)],
                disabled_reason=decide(Action.REQUEST_CHANGES),
            ),
            _action(
                inp,
                "reject",
                "Từ chối",
                "danger",
                path=path,
                body={"action": "reject", "note": "{{note}}", "version": c.version},
                inputs=[ActionInput(name="note", kind="note", label="Lý do từ chối", required=False)],
                confirm=ActionConfirm(
                    title="Từ chối đơn này?",
                    consequence="Đơn chuyển sang Bị từ chối và đóng lại. Không hoàn tác được.",
                    irreversible=True,
                ),
                disabled_reason=decide(Action.REJECT),
            ),
        ]
        if rules.coordinator_roles(cfg):  # có tổ trưởng điều phối (pack bo07 thì không): giữ tiết, trả gói
            extra = [
                _action(
                    inp,
                    "approve_partial",
                    "Duyệt phần đã ổn, giữ lại tiết ngoại lệ",
                    "secondary",
                    path=path,
                    body={
                        "action": "approve",
                        "version": c.version,
                        "hold_period_ids": "{{hold_period_ids}}",
                        "partial": True,  # server từ chối nếu không chọn tiết nào (không ngầm duyệt cả gói)
                    },
                    inputs=[
                        ActionInput(
                            name="hold_period_ids",
                            kind="period_selection",
                            label="Các tiết giữ lại cho tổ trưởng chốt (chưa báo giáo viên)",
                            required=True,
                            options=_period_options(inp.periods),
                        )
                    ],
                    confirm=ActionConfirm(
                        title="Duyệt một phần?",
                        consequence="Các tiết không giữ lại được chốt theo phương án và báo người dạy thay; tiết giữ lại "
                        "chuyển cho tổ trưởng chốt. Không hoàn tác được.",
                        irreversible=True,
                    ),
                    disabled_reason=decide(Action.APPROVE),
                ),
                _action(
                    inp,
                    "return",
                    "Trả lại cho tổ trưởng",
                    "secondary",
                    path=path,
                    body={"action": "return", "note": "{{note}}", "version": c.version},
                    inputs=[ActionInput(name="note", kind="note", label="Lý do trả lại (tổ trưởng sẽ thấy)", required=True)],
                    disabled_reason=decide(Action.RETURN),
                ),
            ]
            if len(inp.periods) < 2:  # một tiết thì không có gì để duyệt một phần
                extra = [a for a in extra if a.id != "approve_partial"]
            actions[1:1] = extra
    cancel_pending = c.cancel_requested_at is not None and c.state in CANCEL_REQUESTABLE_STATES
    if cancel_pending:
        cancel_path = f"/cases/{c.id}/cancel-request/decision"

        def decide_cancel(act: Action) -> str | None:
            return role_err or _try(lambda: apply_action(facts, act, actor, cfg))

        actions = [
            _action(
                inp,
                "approve_cancel",
                "Đồng ý hủy nghỉ",
                "primary",
                path=cancel_path,
                body={"action": "approve", "version": c.version, "note": "{{note}}"},
                inputs=[ActionInput(name="note", kind="note", label="Ghi chú", required=False)],
                confirm=ActionConfirm(
                    title="Đồng ý hủy nghỉ?",
                    consequence="Đơn bị hủy, người dạy thay được giải phóng. Không hoàn tác được.",
                    irreversible=True,
                ),
                disabled_reason=decide_cancel(Action.APPROVE_CANCEL),
            ),
            _action(
                inp,
                "deny_cancel",
                "Không đồng ý hủy nghỉ",
                "secondary",
                path=cancel_path,
                body={"action": "reject", "version": c.version, "note": "{{note}}"},
                inputs=[ActionInput(name="note", kind="note", label="Lý do", required=False)],
                disabled_reason=decide_cancel(Action.DENY_CANCEL),
            ),
        ]

    blocks: list[Block] = [_case_facts_block(inp, with_requester=True)]
    if cancel_pending:
        blocks.append(FactsBlock(rows=[Fact(label="Xin hủy nghỉ", value=c.cancel_reason or "(không ghi lý do)")]))
    if c.state == AWAITING_APPROVAL and inp.periods:  # gói phương án tổ trưởng đã chuẩn bị, để duyệt cả gói hay một phần
        rows = [_period_row(inp, p, prop, editable=False, show_reason=False, show_plan=True) for p, prop in inp.periods]
        blocks.append(PeriodRowsBlock(title="Gói phương án theo tiết", rows=rows))
        n_unplanned = unplanned_count(inp) if rules.coordinator_roles(cfg) else 0  # pack không có tổ trưởng: không có gói
        if n_unplanned:  # gói chưa đủ: duyệt cả gói thì các tiết này chưa có ai, tổ trưởng bố trí sau
            blocks.append(
                FactsBlock(
                    rows=[
                        Fact(
                            label="Gói chưa đủ",
                            value=f"Còn {n_unplanned}/{len(inp.periods)} tiết chưa có phương án: duyệt thì các tiết này "
                            "chưa có người dạy thay, tổ trưởng bố trí sau",
                        )
                    ]
                )
            )
    blocks.extend(_extras_blocks(inp, checks=True))
    stamp = _stamp(
        inp,
        {
            "case.approve",
            "case.reject",
            "case.request_changes",
            "case.return",
            "case.cancel",
            "case.approve_cancel",
            "case.deny_cancel",
        },
    ) or _stamp(inp, {"case.submit"})
    waiting = c.state == AWAITING_APPROVAL or cancel_pending
    if cancel_pending:
        stamp = _stamp(inp, {"case.request_cancel"}) or stamp
    if stamp and not waiting and stamp.actor_id != inp.viewer.id and c.state != CANCELLED:
        stamp = Stamp(
            text=f"{stamp.text}. Đơn đã được xử lý, bạn không cần làm gì thêm", at=stamp.at, actor_id=stamp.actor_id
        )
    return Card(
        id=f"{case_thread_id(c.id)}/pending_approval",
        type="pending_approval",
        thread_id=case_thread_id(c.id),
        case_id=c.id,
        version=c.version,
        title=_case_title(inp, mine=False),
        subtitle=f"{_leave(inp)} · {_campus(inp) or 'toàn trường'}",
        badge=_badge(c.state),
        blocks=blocks,
        actions=actions,
        stamp=stamp,
    )


# ---------- thẻ 3: period_plan ----------

# Chọn người khác gợi ý đứng đầu thì server bắt buộc có lý do (400 nếu thiếu); nút không thể biết trước nên để required=False
OFF_TOP_NOTE_LABEL = "Lý do chọn người này (bắt buộc nếu khác gợi ý đứng đầu)"


def _plan_assignments(
    inp: CaseCardInput, open_rows: list[tuple[CasePeriod, SubstituteProposal | None]]
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for p, _ in open_rows:
        s = inp.extras.suggestions.get(p.id)
        if s is None or (
            s.teacher is None and s.makeup_date is None
        ):  # chưa gợi ý được (vd tiết đại diện): không đưa vào
            continue
        if s.teacher is not None:
            out.append({"period_id": p.id, "teacher_id": s.teacher.id})
        else:
            item: dict[str, Any] = {"period_id": p.id}
            if s.makeup_date is not None:
                item["makeup_date"] = s.makeup_date.isoformat()
            if s.supervisor is not None:
                item["note"] = f"{s.supervisor.name} trông lớp (trống tiết), dạy bù sau"
            out.append(item)
    return out


def _period_plan(inp: CaseCardInput) -> Card:
    c = inp.case
    path = f"/cases/{c.id}"
    role_err = _route_denial(inp, rules.coordinator_roles(inp.cfg))
    open_rows = [(p, prop) for p, prop in inp.periods if p.status == pf.OPEN]
    actions: list[CardAction] = []
    can_assign = False
    if open_rows:
        _, engine_err = _period_action_state(inp, open_rows, Action.ASSIGN)
        assign_err = role_err or engine_err
        can_assign = assign_err is None
        _, makeup_engine_err = _period_action_state(inp, open_rows, Action.SCHEDULE_MAKEUP)
        makeup_err = role_err or makeup_engine_err
        planned = _plan_assignments(inp, open_rows)
        # Mục có người thay chạy ASSIGN, mục dạy bù chạy SCHEDULE_MAKEUP: kiểm đúng loại có trong phương án
        by_id = {p.id: (p, prop) for p, prop in open_rows}
        with_teacher = [by_id[a["period_id"]] for a in planned if "teacher_id" in a]
        as_makeup = [by_id[a["period_id"]] for a in planned if "teacher_id" not in a]
        plan_err = role_err
        if plan_err is None and with_teacher:
            plan_err = _period_action_state(inp, with_teacher, Action.ASSIGN)[1]
        if plan_err is None and as_makeup:
            plan_err = _period_action_state(inp, as_makeup, Action.SCHEDULE_MAKEUP)[1]
        if plan_err is None and not planned:
            plan_err = "Chưa có đề xuất cho tiết nào; hãy chọn người thay"
        actions = [
            _action(
                inp,
                "assign_plan",
                "Bố trí cả phương án",
                "primary",
                path=f"{path}/assignment",
                body={"version": c.version, "assignments": planned},
                confirm=ActionConfirm(
                    title="Bố trí theo phương án này?",
                    consequence="Các tiết được giao cho người thay như đề xuất; họ sẽ thấy việc này trong luồng của mình.",
                    irreversible=False,
                ),
                disabled_reason=plan_err,
            ),
            _action(
                inp,
                "assign_one",
                "Chọn một người thay cho các tiết còn trống",
                "secondary" if planned else "primary",  # chưa có đề xuất thì đây là đường bố trí chính
                path=f"{path}/assignment",
                body={"version": c.version, "teacher_id": "{{teacher_id}}", "note": "{{note}}"},
                inputs=[
                    ActionInput(
                        name="teacher_id",
                        kind="teacher_picker",
                        label="Người dạy thay",
                        required=True,
                        campus_id=_picker_campus(inp),
                        substitute_roles=list(inp.cfg.substitute_roles),
                    ),
                    ActionInput(name="note", kind="note", label=OFF_TOP_NOTE_LABEL, required=False),
                ],
                disabled_reason=assign_err,
            ),
            _action(
                inp,
                "makeup_all",
                "Chuyển các tiết còn trống sang dạy bù",
                "secondary",
                path=f"{path}/makeup",
                body={"version": c.version, "note": "{{note}}", "makeup_date": "{{makeup_date}}"},
                inputs=[
                    ActionInput(name="note", kind="note", label="Ghi chú", required=False),
                    ActionInput(
                        name="makeup_date",
                        kind="date",
                        label="Ngày dạy bù (nếu đã chọn)",
                        required=False,
                        min=c.date_from,
                    ),
                ],
                confirm=ActionConfirm(
                    title="Chuyển sang dạy bù?",
                    consequence="Các tiết còn trống không có người thay mà sẽ được dạy bù sau; cần xác nhận khi dạy xong.",
                    irreversible=False,
                ),
                disabled_reason=makeup_err,
            ),
        ]
    rows = [
        _period_row(inp, p, prop, editable=can_assign and p.status == pf.OPEN, show_reason=True, show_plan=True)
        for p, prop in inp.periods
    ]
    blocks: list[Block] = [PeriodRowsBlock(title="Phương án theo tiết", rows=rows)]
    n_held = held_open_count(inp)
    if n_held:
        blocks.append(
            ImpactNotesBlock(
                items=[
                    ImpactNote(
                        text=f"Ban Giám hiệu giữ lại {n_held} tiết ngoại lệ: tổ trưởng chốt người thay hoặc dạy bù; "
                        "giáo viên chỉ được báo khi chốt xong",
                        tone="warning",
                    )
                ]
            )
        )
    blocks.extend(_extras_blocks(inp, impact=True))
    n_open = len(open_rows)
    sub = f"{len(inp.periods)} tiết" + (f", còn {n_open} tiết chưa có người" if n_open else ", đã bố trí hết")
    if n_held:
        sub += f" ({n_held} tiết BGH giữ lại)"
    return Card(
        id=f"{case_thread_id(c.id)}/period_plan",
        type="period_plan",
        thread_id=case_thread_id(c.id),
        case_id=c.id,
        version=c.version,
        title=f"Phương án dạy thay: {_name(inp, c.requester_id)} nghỉ {fmt_range(c.date_from, c.date_to)}",
        subtitle=sub,
        badge=_badge(c.state),
        blocks=blocks,
        actions=actions,
        stamp=_stamp(inp, {"case.assign", "case.schedule_makeup"}),
    )


def held_open_count(inp: CaseCardInput) -> int:
    """Số tiết BGH giữ lại khi duyệt một phần mà tổ trưởng chưa chốt."""
    return sum(1 for p, _ in inp.periods if p.held and p.status == pf.OPEN)


def unplanned_count(inp: CaseCardInput) -> int:
    """Số tiết của đơn chờ duyệt chưa có phương án dự kiến."""
    return sum(1 for p, _ in inp.periods if p.id not in inp.planned and p.status == pf.OPEN)


def _prep_plan(inp: CaseCardInput) -> Card:
    """Thẻ tổ trưởng chuẩn bị gói phương án TRƯỚC khi Ban Giám hiệu duyệt (đơn chờ duyệt hoặc bị trả lại). Người được dự
    kiến chưa được báo; BGH duyệt thì phương án của tiết không bị giữ thành phân công."""
    c, cfg = inp.case, inp.cfg
    path = f"/cases/{c.id}"
    facts, actor = _case_facts(inp), _actor(inp)
    role_err = _route_denial(inp, rules.coordinator_roles(cfg))
    authority_err = role_err or _try(lambda: coordinator_authority(facts, actor, cfg))
    unplanned = [(p, prop) for p, prop in inp.periods if p.id not in inp.planned]
    suggested = [
        {"period_id": p.id, "teacher_id": s.teacher.id}
        for p, _ in unplanned
        if (s := inp.extras.suggestions.get(p.id)) is not None and s.teacher is not None
    ]
    # Còn tiết chưa có phương án khi đơn chờ duyệt: chuẩn bị gói là việc của tổ trưởng (nút chính, luồng "Cần làm")
    needs_prep = c.state == AWAITING_APPROVAL and bool(unplanned)
    actions: list[CardAction] = [
        _action(
            inp,
            "plan_save",
            "Dùng gợi ý cho các tiết chưa có phương án",
            "primary" if needs_prep and suggested else "secondary",
            path=f"{path}/plan",
            body={"version": c.version, "assignments": suggested},
            disabled_reason=authority_err
            or (None if suggested else "Chưa có gợi ý cho tiết nào còn trống; hãy chọn người"),
        ),
        _action(
            inp,
            "plan_pick",
            "Chọn người dự kiến",
            "primary" if needs_prep and not suggested else "secondary",
            path=f"{path}/plan",
            body={"version": c.version, "teacher_id": "{{teacher_id}}", "period_ids": "{{period_ids}}", "note": "{{note}}"},
            inputs=[
                ActionInput(
                    name="teacher_id",
                    kind="teacher_picker",
                    label="Người dạy thay dự kiến",
                    required=True,
                    campus_id=_picker_campus(inp),
                    substitute_roles=list(cfg.substitute_roles),
                ),
                ActionInput(
                    name="period_ids",
                    kind="period_selection",
                    label="Cho các tiết",
                    required=True,
                    default=[p.id for p, _ in unplanned] or None,
                    options=_period_options(inp.periods),
                ),
                ActionInput(name="note", kind="note", label=OFF_TOP_NOTE_LABEL, required=False),
            ],
            disabled_reason=authority_err or (None if inp.periods else "Đơn chưa có tiết nào"),
        ),
    ]
    if c.state == RETURNED:
        actions.insert(
            0,
            _action(
                inp,
                "resubmit",
                "Gửi lại cho Ban Giám hiệu",
                "primary",
                path=f"{path}/resubmit",
                body={"version": c.version, "note": "{{note}}"},
                inputs=[ActionInput(name="note", kind="note", label="Đã sửa gì (không bắt buộc)", required=False)],
                disabled_reason=role_err or _try(lambda: apply_action(facts, Action.RESUBMIT, actor, cfg)),
            ),
        )
    blocks: list[Block] = []
    returned = next((s for s in reversed(inp.steps) if s.decision == "return"), None)
    if c.state == RETURNED and returned is not None:
        blocks.append(
            FactsBlock(
                rows=[
                    Fact(label="Ban Giám hiệu trả lại", value=f"{_name(inp, returned.approver_id)}: {returned.note or ''}")
                ]
            )
        )
    rows = [_period_row(inp, p, prop, editable=False, show_reason=False, show_plan=True) for p, prop in inp.periods]
    blocks.append(PeriodRowsBlock(title="Gói phương án (chưa báo giáo viên)", rows=rows))
    n_planned = len(inp.periods) - len(unplanned)
    return Card(
        id=f"{case_thread_id(c.id)}/period_plan",
        type="period_plan",
        thread_id=case_thread_id(c.id),
        case_id=c.id,
        version=c.version,
        title=f"Chuẩn bị phương án: {_name(inp, c.requester_id)} nghỉ {fmt_range(c.date_from, c.date_to)}",
        subtitle=f"{len(inp.periods)} tiết, đã có phương án {n_planned} tiết",
        badge=_badge(c.state),
        blocks=blocks,
        actions=actions,
        stamp=_stamp(inp, {"case.plan", "case.return"}),
    )


# ---------- thẻ 4: replan ----------


def _replan(inp: CaseCardInput) -> Card:
    c = inp.case
    path = f"/cases/{c.id}/exemption/resolve"
    role_err = _route_denial(inp, rules.coordinator_roles(inp.cfg))
    pending = [(p, prop) for p, prop in inp.periods if p.status == pf.EXEMPTION_REQUESTED_PERIOD]

    def check(option: str):
        ok, err = _period_action_state(inp, pending, Action.RESOLVE_EXEMPTION, option)
        return ([] if role_err else ok), (role_err or err)

    def state(option: str) -> str | None:
        return check(option)[1]

    def selection(option: str) -> ActionInput:
        return _selection_input(check(option)[0], "Xử lý các tiết này", pending)

    suggestion_teacher = next(
        (s.teacher for p, _ in pending if (s := inp.extras.suggestions.get(p.id)) and s.teacher), None
    )
    actions = [
        _action(
            inp,
            "resolve_replace",
            "Đổi sang người khác",
            "primary",
            path=path,
            body={
                "option": "replace",
                "teacher_id": "{{teacher_id}}",
                "note": "{{note}}",
                "period_ids": "{{period_ids}}",
                "version": c.version,
            },
            inputs=[
                ActionInput(
                    name="teacher_id",
                    kind="teacher_picker",
                    label="Người thay mới",
                    required=True,
                    default=suggestion_teacher.id if suggestion_teacher else None,
                    campus_id=_picker_campus(inp),
                    substitute_roles=list(inp.cfg.substitute_roles),
                ),
                ActionInput(name="note", kind="note", label=OFF_TOP_NOTE_LABEL, required=False),
                selection("replace"),
            ],
            confirm=ActionConfirm(
                title="Đổi người dạy thay?",
                consequence="Người đang xin miễn được miễn các tiết này; người mới sẽ thấy việc trong luồng của mình.",
                irreversible=False,
            ),
            disabled_reason=state("replace"),
        ),
        _action(
            inp,
            "resolve_keep",
            "Giữ nguyên người thay",
            "secondary",
            path=path,
            body={"option": "keep", "period_ids": "{{period_ids}}", "version": c.version},
            inputs=[selection("keep")],
            confirm=ActionConfirm(
                title="Giữ nguyên người thay?",
                consequence="Người thay vẫn dạy các tiết này và đã dùng một lượt xin miễn.",
                irreversible=False,
            ),
            disabled_reason=state("keep"),
        ),
        _action(
            inp,
            "resolve_makeup",
            "Chuyển sang dạy bù",
            "secondary",
            path=path,
            body={
                "option": "makeup",
                "makeup_date": "{{makeup_date}}",
                "period_ids": "{{period_ids}}",
                "version": c.version,
            },
            inputs=[
                ActionInput(
                    name="makeup_date", kind="date", label="Ngày dạy bù (nếu đã chọn)", required=False, min=c.date_from
                ),
                selection("makeup"),
            ],
            confirm=ActionConfirm(
                title="Chuyển sang dạy bù?",
                consequence="Người thay được miễn các tiết này; các tiết sẽ dạy bù sau và cần xác nhận khi dạy xong.",
                irreversible=False,
            ),
            disabled_reason=state("makeup"),
        ),
    ]
    rows = [_period_row(inp, p, prop, editable=state("replace") is None, show_reason=True) for p, prop in pending]
    people = sorted({prop.teacher_id for _, prop in pending if prop})
    facts = FactsBlock(
        rows=[
            Fact(label="Người xin miễn", value=", ".join(_name(inp, t) for t in people) or "—"),
            Fact(label="Ca nghỉ", value=f"{_name(inp, c.requester_id)}, {fmt_range(c.date_from, c.date_to)}"),
        ]
    )
    blocks: list[Block] = [facts, PeriodRowsBlock(title="Các tiết xin miễn", rows=rows)]
    if inp.extras.replan_impact:
        blocks.append(ImpactNotesBlock(title="Hệ quả nếu đổi người", items=list(inp.extras.replan_impact)))
    return Card(
        id=f"{case_thread_id(c.id)}/replan",
        type="replan",
        thread_id=case_thread_id(c.id),
        case_id=c.id,
        version=c.version,
        title="Lập lại phương án: có người xin miễn",
        subtitle=f"{len(pending)} tiết đang chờ bạn xử lý",
        badge=Badge(label=case_state_label("exemption_requested"), tone="warning"),
        blocks=blocks,
        actions=actions,
        stamp=_stamp(inp, {"case.request_exemption"}),
    )


# ---------- thẻ 5: assigned_to_me ----------


COVER_CONFIRM, COVER_DECLINE = "cover_confirm_", "cover_decline_"  # + period_id: mỗi tiết còn hạn trả lời một cặp nút


def _reply_actions(inp: CaseCardInput, rows: list[tuple[CasePeriod, SubstituteProposal]]) -> list[CardAction]:
    """Tiết còn hạn trả lời phân công: xác nhận, hoặc từ chối kèm lý do (bắt buộc). Endpoint theo tiết (src/api/cover.py)."""
    actions: list[CardAction] = []
    for p, prop in rows:
        text = _lc(_period_text(p))
        deadline = f"{_aware(prop.respond_by).astimezone(clock.VN_TZ):%H:%M %d/%m}"
        path = f"/cover/periods/{p.id}"
        actions += [
            _action(
                inp,
                f"{COVER_CONFIRM}{p.id}",
                f"Xác nhận dạy {text}",
                "primary",
                path=f"{path}/confirm",
                confirm=ActionConfirm(
                    title="Xác nhận dạy thay?",
                    consequence=f"Bạn nhận dạy {text}. Đã xác nhận thì không từ chối được nữa; có việc đột xuất thì xin miễn.",
                    irreversible=True,
                ),
            ),
            _action(
                inp,
                f"{COVER_DECLINE}{p.id}",
                f"Từ chối {text} kèm lý do",
                "secondary",
                path=f"{path}/decline",
                body={"reason": "{{reason}}"},
                inputs=[ActionInput(name="reason", kind="note", label="Lý do từ chối", required=True)],
                confirm=ActionConfirm(
                    title="Từ chối dạy thay?",
                    consequence=f"Tiết quay lại cho tổ trưởng phân công người khác; chỉ người điều phối thấy lý do. "
                    f"Hạn trả lời: {deadline}.",
                    irreversible=True,
                ),
            ),
        ]
    return actions


def _assigned_to_me(inp: CaseCardInput, mine: list[tuple[CasePeriod, SubstituteProposal | None]]) -> Card:
    c = inp.case
    assigned = [(p, prop) for p, prop in mine if p.status == pf.ASSIGNED]
    replying = [(p, prop) for p, prop in assigned if p.id in inp.reply_open and prop is not None]
    exemptable = [(p, prop) for p, prop in assigned if p.id not in inp.reply_open]  # còn hạn trả lời: xin miễn bị 409
    actions = _reply_actions(inp, replying)
    if assigned:
        ok, err = _period_action_state(inp, assigned, Action.REPORT_DONE)
        actions.append(
            _action(
                inp,
                "report_done",
                "Báo đã dạy xong",
                "primary",
                path=f"/cases/{c.id}/report-done",
                body={"version": c.version, "period_ids": "{{period_ids}}"},
                inputs=[_selection_input(ok, "Báo xong các tiết này (chỉ tiết đã tới ngày dạy)", assigned)],
                confirm=ActionConfirm(
                    title="Báo đã dạy xong?",
                    consequence="Các tiết được ghi là đã dạy. Không hoàn tác được.",
                    irreversible=True,
                ),
                disabled_reason=err,
            )
        )
        if exemptable and (inp.exemptions_left is None or inp.exemptions_left > 0):  # hết lượt thì ẩn nút
            ex_ok, ex_err = _period_action_state(inp, exemptable, Action.REQUEST_EXEMPTION)
            left = "" if inp.exemptions_left is None else f" Bạn còn {inp.exemptions_left} lượt xin miễn trong ca này."
            actions.append(
                _action(
                    inp,
                    "request_exemption",
                    "Xin miễn kèm lý do",
                    "secondary",
                    path=f"/cases/{c.id}/exemption",
                    body={"reason": "{{reason}}", "period_ids": "{{period_ids}}", "version": c.version},
                    inputs=[
                        ActionInput(name="reason", kind="note", label="Lý do chính đáng", required=True),
                        _selection_input(ex_ok, "Xin miễn các tiết này", exemptable),
                    ],
                    confirm=ActionConfirm(
                        title="Gửi xin miễn?",
                        consequence="Người điều phối sẽ giữ nguyên, đổi người hoặc chuyển sang dạy bù." + left,
                        irreversible=True,
                    ),
                    disabled_reason=ex_err,
                )
            )
    done_errors = {p.id: _period_error(inp, p, prop, Action.REPORT_DONE) for p, prop in assigned}
    rows = [
        _period_row(inp, p, prop, editable=False, show_reason=True, done_error=done_errors.get(p.id))
        for p, prop in mine
    ]
    facts_rows = [Fact(label="Người xin nghỉ", value=_name(inp, c.requester_id))]
    if inp.exemptions_left is not None:
        facts_rows.append(Fact(label="Lượt xin miễn còn lại", value=str(inp.exemptions_left)))
    blocks: list[Block] = [FactsBlock(rows=facts_rows), PeriodRowsBlock(title="Các tiết bạn dạy", rows=rows)]
    if any(p.status == pf.EXEMPTION_REQUESTED_PERIOD for p, _ in mine):
        blocks.append(
            ImpactNotesBlock(
                items=[ImpactNote(text="Bạn đã xin miễn một số tiết; đang chờ người điều phối xử lý", tone="warning")]
            )
        )
    mine_ids = {p.id for p, _ in mine}
    for p, _ in mine:  # ghi chú bàn giao của người nghỉ (chỉ tiết của chính người thay; service đã lọc quyền xem)
        if (note := inp.extras.handovers.get(p.id)) is not None:
            blocks.append(_note_block(p, note, title=f"Bài dạy {_lc(_period_text(p))}, người nghỉ dặn"))

    def assigned_me(entry: AuditLog) -> bool:
        return any(
            e.get("teacher_id") == inp.viewer.id and e.get("period_id") in mine_ids
            for e in (entry.tool_result or {}).get("periods", [])
        )

    stamp = _stamp(inp, {"case.assign", "case.resolve_exemption", "case.approve"}, predicate=assigned_me)
    if stamp is not None:
        stamp = Stamp(
            text=stamp.text.replace(" đã bố trí người dạy thay", " đã bố trí bạn dạy thay").replace(
                " đã duyệt đơn", " đã duyệt phương án có bạn dạy thay"
            ),
            at=stamp.at,
            actor_id=stamp.actor_id,
        )
    n_assigned = sum(1 for p, _ in mine if p.status in (pf.ASSIGNED, pf.EXEMPTION_REQUESTED_PERIOD))
    badge = (
        Badge(label="Đã dạy xong", tone="success")
        if all(p.status == pf.DONE for p, _ in mine)
        else Badge(label="Bạn được bố trí", tone="info")
    )
    return Card(
        id=f"{case_thread_id(c.id)}/assigned_to_me",
        type="assigned_to_me",
        thread_id=case_thread_id(c.id),
        case_id=c.id,
        version=c.version,
        title=f"Bạn được bố trí dạy thay cho {_name(inp, c.requester_id)}",
        subtitle=f"{len(mine)} tiết, còn {n_assigned} tiết chưa báo xong" if n_assigned else f"{len(mine)} tiết",
        badge=badge,
        blocks=blocks,
        actions=actions,
        stamp=stamp,
    )


# ---------- thẻ 6: makeup_pending ----------


def _makeup_pending(inp: CaseCardInput) -> Card:
    c = inp.case
    role_err = _route_denial(inp, rules.coordinator_roles(inp.cfg))
    rows_db = [(p, prop) for p, prop in inp.periods if p.status == pf.MAKEUP]
    ok, engine_err = _period_action_state(inp, rows_db, Action.REPORT_DONE)
    need_date = any(p.makeup_date is None for p, _ in (ok or rows_db))
    latest = max((p.date for p, _ in rows_db), default=c.date_from)
    actions = [
        _action(
            inp,
            "confirm_makeup",
            "Xác nhận đã dạy bù",
            "primary",
            path=f"/cases/{c.id}/report-done",
            body={"version": c.version, "makeup_date": "{{makeup_date}}", "period_ids": "{{period_ids}}"},
            inputs=[
                ActionInput(name="makeup_date", kind="date", label="Ngày đã dạy bù", required=need_date, min=latest),
                _selection_input(ok, "Xác nhận đã dạy bù các tiết này", rows_db),
            ],
            confirm=ActionConfirm(
                title="Xác nhận đã dạy bù?",
                consequence="Các tiết được ghi là đã dạy bù. Không hoàn tác được.",
                irreversible=True,
            ),
            disabled_reason=role_err or engine_err,
        )
    ]
    rows = [_period_row(inp, p, prop, editable=False, show_reason=True) for p, prop in rows_db]
    return Card(
        id=f"{case_thread_id(c.id)}/makeup_pending",
        type="makeup_pending",
        thread_id=case_thread_id(c.id),
        case_id=c.id,
        version=c.version,
        title=f"Chờ dạy bù: {_name(inp, c.requester_id)} nghỉ {fmt_range(c.date_from, c.date_to)}",
        subtitle=f"{len(rows_db)} tiết cần dạy bù",
        badge=Badge(label=case_state_label("makeup_pending"), tone="warning"),
        blocks=[PeriodRowsBlock(title="Các tiết dạy bù", rows=rows)],
        actions=actions,
        stamp=_stamp(inp, {"case.schedule_makeup", "case.resolve_exemption"}),
    )


# ---------- ghép thẻ của một ca ----------


def was_submitted(audit: list[AuditLog]) -> bool:
    return any(a.action == "case.submit" for a in audit)


def is_observer(inp: CaseCardInput) -> bool:
    """Người xem có phải người duyệt/điều phối (hoặc quản trị chỉ xem) CỦA CA NÀY không: theo phạm vi, không chỉ theo vai trò.

    Giống phạm vi xem của vai trò trong `cases._scoped_cases`: Ban Giám hiệu và quản trị (cả trường); tổ trưởng khi cùng
    tổ với người xin nghỉ. Người chỉ là người thay của ca (kể
    cả là tổ trưởng của tổ khác) KHÔNG phải: họ chỉ nhận thẻ `assigned_to_me`, không thấy lý do xin miễn của người khác."""
    v, cfg, c = inp.viewer, inp.cfg, inp.case
    if v.role in cfg.deciding_roles or v.role in case_svc.EXTRA_VIEW_ALL_ROLES:
        return True
    if cfg.coordinator_scope(v.role) == "department":
        requester = inp.people.get(c.requester_id)
        return v.department is not None and requester is not None and v.department == requester.department
    return False


def build_case_cards(inp: CaseCardInput) -> list[Card]:
    """Các thẻ của ca dành cho người xem. Danh sách rỗng nghĩa là người này không có việc gì với ca."""
    c, v, cfg = inp.case, inp.viewer, inp.cfg
    if v.id == c.requester_id:
        return [x for x in (_own_request(inp), _handover_notes_card(inp)) if x is not None]
    if not was_submitted(inp.audit):  # nháp hoặc đơn hủy khi chưa gửi: chỉ người tạo thấy
        return []
    cards: list[Card] = []
    if is_observer(inp):
        cards.append(_pending_approval(inp))
        if c.state in (AWAITING_APPROVAL, RETURNED) and inp.periods and rules.coordinator_roles(cfg):
            # tổ trưởng (hoặc BGH điều phối dự phòng) chuẩn bị gói trước duyệt
            if _try(lambda: coordinator_authority(_case_facts(inp), _actor(inp), cfg)) is None:
                cards.append(_prep_plan(inp))
        if (
            c.state in POST_APPROVAL_STATES and inp.periods and rules.coordinator_roles(cfg)
        ):  # pack không có luồng bố trí (vd bo07): không có thẻ tiết
            statuses = {p.status for p, _ in inp.periods}
            if statuses & {pf.OPEN, pf.ASSIGNED, pf.DONE} or c.state == COMPLETED:
                cards.append(_period_plan(inp))
            if pf.EXEMPTION_REQUESTED_PERIOD in statuses:
                cards.append(_replan(inp))
            if pf.MAKEUP in statuses:
                cards.append(_makeup_pending(inp))
            if (notes_card := _handover_notes_card(inp)) is not None:
                cards.append(notes_card)
    mine = [
        (p, prop)
        for p, prop in inp.periods
        if prop is not None and prop.teacher_id == v.id and prop.status in substitutes.VISIBLE_STATUSES
    ]
    if mine:
        cards.append(_assigned_to_me(inp, mine))
    return cards


# ---------- tóm tắt luồng ----------

_NEED_HINTS = {
    "submit": "Cần gửi duyệt",
    "approve": "Cần bạn duyệt",
    "approve_cancel": "Cần quyết định xin hủy nghỉ",
    "resubmit": "Gói bị trả lại, cần bố trí lại rồi gửi lại",
    "plan_save": "Cần chuẩn bị phương án",
    "plan_pick": "Cần chuẩn bị phương án",
    "assign_plan": "Cần bố trí người thay",
    "assign_one": "Cần bố trí người thay",
    "resolve_replace": "Cần xử lý xin miễn",
    "confirm_makeup": "Cần xác nhận dạy bù",
    "report_done": "Cần báo đã dạy xong",
}


def _enabled_primary(cards: list[Card]) -> CardAction | None:
    for card in cards:
        for a in card.actions:
            if a.kind == "primary" and a.disabled_reason is None:
                return a
    return None


def summarize_case_thread(inp: CaseCardInput, cards: list[Card]) -> ThreadSummary:
    c = inp.case
    primary = _enabled_primary(cards)
    mine_only = bool(cards) and all(card.type == "assigned_to_me" for card in cards)
    finished_for_viewer = mine_only and all(
        p.status == pf.DONE for p, prop in inp.periods if prop is not None and prop.teacher_id == inp.viewer.id
    )
    if c.state in TERMINAL_STATES or finished_for_viewer:
        group = "done"
    elif primary is not None:
        group = "need_action"
    else:
        group = "waiting_others"
    state_label = case_state_label(c.state)
    hint = _NEED_HINTS.get(primary.id) if primary is not None else None
    if primary is not None and primary.id.startswith(COVER_CONFIRM):
        hint = "Cần trả lời phân công dạy thay"
    if hint and primary is not None and primary.id in ("assign_plan", "assign_one") and held_open_count(inp):
        hint = "Cần chốt tiết Ban Giám hiệu giữ lại"
    last = inp.audit[-1] if inp.audit else None
    updated = _aware(last.at) if last is not None else _aware(c.created_at)
    unread = group == "need_action" and (last is None or last.actor_id != inp.viewer.id)
    mine = inp.viewer.id == c.requester_id
    return ThreadSummary(
        id=case_thread_id(c.id),
        case_id=c.id,
        title=_case_title(inp, mine=mine),
        subtitle=f"{state_label} · {hint}" if hint else state_label,
        group=group,  # type: ignore[arg-type]
        unread=unread,
        updated_at=updated,
        urgent=bool(c.urgent),
    )


# ---------- nạp dữ liệu từ DB ----------


class _Loader:
    """Nạp dữ liệu cho builder; nhớ tên người và cơ sở để nhiều luồng không truy vấn lặp."""

    def __init__(self, session: Session, user: CurrentUser, cfg: ApprovalConfig, leave_type_names: Mapping[str, str]):
        self.session, self.user, self.cfg = session, user, cfg
        self.leave_type_names = dict(leave_type_names)
        self.today = clock.today()
        self._people: dict[str, Person] = {}
        self._campuses: dict[str, str] | None = None
        self._bundles: dict[str, tuple[list, list, list, dict]] = {}

    def people(self, ids: set[str]) -> dict[str, Person]:
        missing = {i for i in ids if i and i not in self._people}
        if missing:
            rows = self.session.scalars(select(User).where(User.tenant_id == self.user.tenant_id, User.id.in_(missing)))
            for u in rows:
                self._people[u.id] = Person(u.id, u.name, u.role, u.department, tuple(u.all_roles), u.campus_id)
        return {i: self._people[i] for i in ids if i in self._people}

    def campuses(self) -> dict[str, str]:
        if self._campuses is None:
            rows = self.session.scalars(select(Campus).where(Campus.tenant_id == self.user.tenant_id))
            self._campuses = {c.id: c.name for c in rows}
        return self._campuses

    def preload(self, cases: list[Case]) -> None:
        """Nạp tiết, bản ghi bố trí, bước duyệt và audit của nhiều ca bằng vài truy vấn theo lô (mỗi lô tối đa 500 ca)."""
        for start in range(0, len(cases), 500):
            batch = cases[start : start + 500]
            ids = [c.id for c in batch]
            tenant = self.user.tenant_id
            period_rows: dict[str, list[CasePeriod]] = defaultdict(list)
            for p in self.session.scalars(
                select(CasePeriod).where(CasePeriod.tenant_id == tenant, CasePeriod.case_id.in_(ids))
            ):
                period_rows[p.case_id].append(p)
            current: dict[str, SubstituteProposal] = {}
            keep = (*substitutes.ACTIVE_STATUSES, substitutes.DONE)
            proposals = self.session.scalars(
                select(SubstituteProposal).where(
                    SubstituteProposal.tenant_id == tenant, SubstituteProposal.case_id.in_(ids)
                )
            )
            planned: dict[str, SubstituteProposal] = {}
            for (
                prop
            ) in proposals:  # như periods.current_proposals: bản ghi còn hiệu lực hoặc đã xong, rank cao nhất của tiết
                bucket = current if prop.status in keep else planned if prop.status == substitutes.PLANNED else None
                if prop.case_period_id and bucket is not None:
                    best = bucket.get(prop.case_period_id)
                    if best is None or prop.rank > best.rank:
                        bucket[prop.case_period_id] = prop
            steps: dict[str, list[ApprovalStep]] = defaultdict(list)
            for st in self.session.scalars(
                select(ApprovalStep).where(ApprovalStep.case_id.in_(ids)).order_by(ApprovalStep.id)
            ):
                steps[st.case_id].append(st)
            audits: dict[str, list[AuditLog]] = defaultdict(list)
            for a in self.session.scalars(
                select(AuditLog).where(AuditLog.tenant_id == tenant, AuditLog.case_id.in_(ids)).order_by(AuditLog.id)
            ):
                audits[a.case_id or ""].append(a)
            for c in batch:
                ordered = sorted(
                    period_rows[c.id], key=lambda p: (p.date, p.period if p.period is not None else 10**6, p.id)
                )
                plan = {p.id: planned[p.id] for p in ordered if p.id in planned}
                self._bundles[c.id] = ([(p, current.get(p.id)) for p in ordered], steps[c.id], audits[c.id], plan)

    def _bundle(self, case: Case):
        if case.id not in self._bundles:
            self._bundles[case.id] = (
                case_svc.period_views(self.session, case),
                case_svc.list_steps(self.session, case),
                list(list_audit(self.session, tenant_id=case.tenant_id, case_id=case.id)),
                substitutes.planned_proposals(self.session, case),
            )
        return self._bundles[case.id]

    def _exemptions_left(self, case: Case, audit: list[AuditLog]) -> int | None:
        if self.cfg.max_exemption_requests is None:
            return None
        used = sum(1 for a in audit if a.action == "case.request_exemption" and a.actor_id == self.user.id)
        return max(self.cfg.max_exemption_requests - used, 0)

    def case_input(self, case: Case, extras: Extras | None = None) -> CaseCardInput:
        views, steps, audit, planned = self._bundle(case)
        ids = {case.requester_id, self.user.id}
        ids |= {prop.teacher_id for _, prop in views if prop is not None}
        ids |= {prop.teacher_id for prop in planned.values()}
        ids |= {a.actor_id for a in audit if a.actor_id}
        ids |= {s.approver_id for s in steps}
        return CaseCardInput(
            case=case,
            periods=views,
            steps=steps,
            audit=audit,
            people=self.people(ids),
            viewer=self.user,
            cfg=self.cfg,
            today=self.today,
            exemptions_left=self._exemptions_left(case, audit),
            campus_names=self.campuses(),
            leave_type_names=self.leave_type_names,
            extras=extras or Extras(),
            overlaps=self._overlaps(case),
            holidays=tuple(
                f"{fmt_date(h.day)} {h.name}".strip() for h in calendar.holidays_in(case.date_from, case.date_to)
            ),
            department_head_available=self._dept_head(case),
            planned=planned,
            reply_open=frozenset(
                p.id
                for p, prop in views
                if prop is not None and prop.teacher_id == self.user.id and cover.reply_open(prop, clock.now())
            ),
        )

    def _dept_head(self, case: Case) -> bool:
        """Chỉ tra khi người xem là Ban Giám hiệu (phạm vi trường) và pack bật điều phối dự phòng."""
        if not self.cfg.leadership_backup_only or self.cfg.coordinator_scope(self.user.role) != "tenant":
            return False
        requester = self.session.get(User, case.requester_id)
        key = (requester.department if requester else None, case.requester_id)
        cache = self.__dict__.setdefault("_dept_heads", {})
        if key not in cache:
            cache[key] = case_svc.department_head_available(self.session, case, requester, self.cfg)
        return cache[key]

    def _overlaps(self, case: Case) -> tuple[str, ...]:
        if case.state in (REJECTED, CANCELLED):
            return ()
        others = case_svc.overlapping_cases(
            self.session, case.tenant_id, case.requester_id, case.date_from, case.date_to, exclude_id=case.id
        )
        return tuple(f"{fmt_range(o.date_from, o.date_to)} (mã {o.id[:8]})" for o in others)

    def with_suggestions(self, inp: CaseCardInput) -> CaseCardInput:
        """Thêm gợi ý người thay tất định (src/services/suggestions.py) cho người điều phối của ca; người khác không cần."""
        states = POST_APPROVAL_STATES | {AWAITING_APPROVAL, RETURNED}  # cả lúc chuẩn bị gói trước duyệt
        if not (is_observer(inp) and inp.case.state in states and rules.coordinator_roles(self.cfg)):
            return inp
        from src.packs import get_pack

        pack = get_pack()
        open_rows = [p for p, _ in inp.periods if p.status == pf.OPEN]
        exempt_rows = [p for p, _ in inp.periods if p.status == pf.EXEMPTION_REQUESTED_PERIOD]
        if not open_rows and not exempt_rows:
            return inp
        plan = suggestions.suggest_for_periods(self.session, inp.case, open_rows, self.cfg, pack)
        replan = suggestions.suggest_for_periods(self.session, inp.case, exempt_rows, self.cfg, pack)
        extras = Extras(
            suggestions={**plan.suggestions, **replan.suggestions},
            impact=plan.impact,
            replan_impact=replan.impact,
        )
        return dataclasses.replace(inp, extras=extras)

    def with_evidence(self, inp: CaseCardInput) -> CaseCardInput:
        """Bằng chứng cho người duyệt ở thẻ pending_approval: số dư phép, giấy tờ, trích quy chế (citation, checks).

        Chỉ tính khi đơn đang chờ duyệt và người xem có vai trò duyệt (không phải người xin nghỉ)."""
        c = inp.case
        if c.state != AWAITING_APPROVAL or self.user.id == c.requester_id:
            return inp
        if self.user.role not in self.cfg.deciding_roles:
            return inp
        from src.packs import get_pack
        from src.services import leave_balance, policy

        pack = get_pack()
        lt = next((x for x in pack.leave_types if x.code == c.leave_type), None)
        if lt is None:
            return inp
        checks: list[CheckItem] = []
        bal = leave_balance.balance_for(
            self.session, tenant_id=c.tenant_id, user_id=c.requester_id, leave_type=c.leave_type, pack=pack,
            year=c.date_from.year,
        )  # fmt: skip
        checks.append(
            CheckItem(
                title="Số dư phép",
                result=bal.summary() + ("" if bal.sufficient else " Đơn này vượt hạn mức."),
                level="ok" if bal.sufficient else "warn",
            )
        )
        if lt.needs_attachment:
            checks.append(
                CheckItem(
                    title="Giấy tờ",
                    result=f"{lt.name} cần kèm giấy tờ. Hệ thống chưa nhận file đính kèm: kiểm tra bản giấy trước khi duyệt.",
                    level="warn",
                )
            )
        cites: list[CitationBlock] = []
        own = policy.by_id(pack, f"PACK-LEAVE-{lt.code.upper()}")
        if own is not None:
            cites.append(
                CitationBlock(source=own.source, quote=own.quote, verified=policy.verify_quote(pack, own.id, own.quote))
            )
        # Căn cứ pháp lý phải là văn bản gốc (verbatim): ghi chép của nhóm luôn "chưa đối chiếu", không làm căn cứ cho
        # người duyệt. Pack khai báo legal_basis thì dùng; không có thì tìm trong kho.
        declared = (policy.by_id(pack, i) for i in lt.legal_basis)
        legal = next((s for s in declared if s is not None and s.kind == "verbatim"), None)
        if legal is None:
            hits = policy.search(pack, f"{lt.name} người lao động được nghỉ")
            legal = next((h for h in hits if h.kind == "verbatim"), None)
        if legal is not None:
            cites.append(
                CitationBlock(
                    source=f"{legal.title}, {legal.source}",
                    quote=legal.quote,
                    verified=policy.verify_quote(pack, legal.id, legal.quote),
                )
            )
        extras = dataclasses.replace(inp.extras, checks=tuple(checks), citations=tuple(cites))
        return dataclasses.replace(inp, extras=extras)

    def with_handovers(self, inp: CaseCardInput) -> CaseCardInput:
        """Ghi chú bàn giao bài dạy mà người xem được thấy (người nghỉ, điều phối: mọi tiết; người thay: tiết của mình)."""
        if inp.case.state not in POST_APPROVAL_STATES:
            return inp
        notes = handover_svc.visible_notes(self.session, self.user, inp.case, self.cfg)
        if not notes:
            return inp
        extras = dataclasses.replace(inp.extras, handovers={n.case_period_id: n for n in notes})
        return dataclasses.replace(inp, extras=extras)

    def enrich(self, inp: CaseCardInput) -> CaseCardInput:
        """Dữ liệu phụ khi mở một ca: gợi ý người thay (người điều phối), bằng chứng (người duyệt), ghi chú bàn giao."""
        return self.with_handovers(self.with_evidence(self.with_suggestions(inp)))

def leave_type_names() -> dict[str, str]:
    """{mã loại nghỉ: tên tiếng Việt} từ pack đang dùng."""
    from src.packs import get_pack

    return {lt.code: lt.name for lt in get_pack().leave_types}


def _loader(session: Session, user: CurrentUser, cfg: ApprovalConfig) -> _Loader:
    return _Loader(session, user, cfg, leave_type_names())


def load_case_input(
    session: Session, user: CurrentUser, case: Case, cfg: ApprovalConfig, extras: Extras | None = None
) -> CaseCardInput:
    return _loader(session, user, cfg).case_input(case, extras)


def cards_for_case(session: Session, user: CurrentUser, case_id: str, cfg: ApprovalConfig) -> list[Card]:
    """Thẻ của ca như `user` được thấy. Không xem được ca, hoặc không có việc gì với ca: NotFound."""
    case = case_svc.get_case(session, user, case_id, cfg)
    loader = _loader(session, user, cfg)
    cards = build_case_cards(loader.enrich(loader.case_input(case)))
    if not cards:
        raise NotFound("Không tìm thấy ca nghỉ")
    return cards


def _case_thread(loader: _Loader, case: Case, *, with_suggestions: bool = False) -> ThreadDetail | None:
    """Luồng của ca. Gợi ý người thay chỉ tính khi mở một luồng (tốn truy vấn), không tính khi liệt kê sidebar: nhóm và gợi ý
    việc cần làm không phụ thuộc vào gợi ý."""
    inp = loader.case_input(case)
    if with_suggestions:
        inp = loader.enrich(inp)
    cards = build_case_cards(inp)
    if not cards:
        return None
    return ThreadDetail(thread=summarize_case_thread(inp, cards), cards=cards)


def list_threads(
    session: Session, user: CurrentUser, cfg: ApprovalConfig, *, group: str | None = None, limit: int = MAX_THREADS
) -> list[ThreadSummary]:
    """Luồng ở sidebar của người xem: mỗi ca liên quan là một luồng.

    Xếp theo nhóm (cần làm, chờ người khác, đã xong) rồi theo lần thay đổi gần nhất. Luồng đã xong chỉ hiện trong
    DONE_THREAD_DAYS ngày kể từ lần thay đổi cuối. Lọc theo nhóm, lọc luồng đã xong cũ và xếp thứ tự đều làm TRƯỚC khi
    cắt `limit`, nên ca cũ còn cần xử lý không bị đẩy khỏi sidebar bởi các ca mới hơn. An toàn: chỉ nạp tối đa
    MAX_LOADED_CASES ca (mới nhất)."""
    loader = _loader(session, user, cfg)
    out: list[ThreadSummary] = []
    cases = case_svc.list_cases(session, user, config=cfg)[:MAX_LOADED_CASES]
    loader.preload(cases)  # vài truy vấn theo lô cho mọi ca, không phải ~7 truy vấn mỗi ca
    for case in cases:
        thread = _case_thread(loader, case)
        if thread is not None:
            out.append(thread.thread)
    cutoff = clock.now() - timedelta(days=DONE_THREAD_DAYS)
    out = [t for t in out if t.group != "done" or t.updated_at >= cutoff]
    if group:
        out = [t for t in out if t.group == group]
    order = {"need_action": 0, "waiting_others": 1, "done": 2}
    from src.packs import get_pack

    pin = get_pack().approval.urgent.pin_to_top
    # C-15: đơn đột xuất cần làm lên trước trong nhóm "cần làm"; nhóm khác vẫn theo thời gian
    out.sort(
        key=lambda t: (order[t.group], not (pin and t.urgent and t.group == "need_action"), -t.updated_at.timestamp())
    )
    return out[:limit]


def get_thread(session: Session, user: CurrentUser, thread_id: str, cfg: ApprovalConfig) -> ThreadDetail:
    """Một luồng cùng các thẻ của nó. Không xem được: NotFound (như GET /cases/{id})."""
    kind, _, ident = thread_id.partition(":")
    loader = _loader(session, user, cfg)
    if kind == "case" and ident:
        thread = _case_thread(loader, case_svc.get_case(session, user, ident, cfg), with_suggestions=True)
        if thread is not None:
            return thread
    raise NotFound("Không tìm thấy luồng")


# ---------- thẻ 8: leave_draft (bản nháp đơn từ Trợ lý, chưa lưu) ----------


def chat_thread_id(session_id: str) -> str:
    return f"chat:{session_id}"


EDIT_DRAFT_LABEL = "Sửa rồi tạo đơn nháp"


def _leave_type_input(names: Mapping[str, str], current: str | None) -> ActionInput:
    """Ô chọn MỘT loại nghỉ trong các loại của pack; `current` lạ (không có trong pack) thì để trống cho người dùng chọn."""
    return ActionInput(
        name="leave_type",
        kind="choice",
        label="Loại nghỉ",
        required=True,
        default=current if current in names else None,
        options=[ActionOption(value=code, label=name) for code, name in names.items()],
    )


def leave_draft_card(user: CurrentUser, cfg: ApprovalConfig, draft: Mapping[str, Any], session_id: str) -> Card:
    """Thẻ bản nháp đơn do tool `draft_leave_request` soạn. Không có trong DB: chỉ phát trên /chat/stream.

    Nút "Tạo đơn nháp" gọi POST /cases (lưu ở trạng thái Nháp, chưa gửi); sau đó thẻ own_request của ca có nút Gửi duyệt.
    Thiếu trường hoặc dữ liệu sai thì nút đó khóa kèm lý do. Nút "Sửa rồi tạo đơn nháp" mở biểu mẫu điền sẵn bốn trường
    (loại nghỉ, từ ngày, đến ngày, lý do) để người dùng sửa ngay trên thẻ rồi lưu, không phải nhắn lại cho trợ lý;
    POST /cases vẫn kiểm tra lại mọi giá trị.
    """
    names = leave_type_names()
    lt = draft.get("leave_type")
    d_from = date.fromisoformat(draft["date_from"]) if draft.get("date_from") else None
    d_to = date.fromisoformat(draft["date_to"]) if draft.get("date_to") else None
    rows = [
        Fact(label="Loại nghỉ", value=names.get(lt, lt) if lt else "Chưa rõ"),
        Fact(label="Thời gian", value=fmt_range(d_from, d_to) if d_from and d_to else "Chưa rõ"),
        Fact(label="Lý do", value=draft.get("reason") or "Chưa rõ"),
    ]
    if d_from and d_to and d_to >= d_from:
        rows.insert(2, Fact(label="Số ngày làm việc", value=str(working_days(d_from, d_to))))
    if draft.get("urgent"):
        rows.append(Fact(label="Đột xuất", value="Có"))
    blocks: list[Block] = [FactsBlock(rows=rows)]
    checks = [CheckItem(title="Cần xem lại", result=p, level="warn") for p in draft.get("problems") or []]
    checks += [CheckItem(title="Lưu ý", result=w, level="warn") for w in draft.get("warnings") or []]
    if checks:
        blocks.append(ChecksBlock(title="Kiểm tra bản nháp", items=checks))
    missing = list(draft.get("missing_fields") or [])
    labels = {"leave_type": "loại nghỉ", "date_from": "ngày bắt đầu", "date_to": "ngày kết thúc", "reason": "lý do"}
    denied = rules.role_denial(user.role, rules.requester_roles(cfg), rules.requester_denied(cfg))
    reason = denied
    fix_hint = f'bấm "{EDIT_DRAFT_LABEL}" để sửa ngay trên thẻ, hoặc trả lời trợ lý'
    if reason is None and missing:
        reason = "Còn thiếu " + ", ".join(labels.get(m, m) for m in missing) + f"; {fix_hint}"
    if reason is None and draft.get("problems"):
        reason = f"Bản nháp có chỗ cần sửa; {fix_hint}"
    urgent = bool(draft.get("urgent"))
    body = {k: draft.get(k) for k in ("leave_type", "date_from", "date_to", "reason")} | {"urgent": urgent}
    action = CardAction(
        id="create_draft",
        label="Tạo đơn nháp",
        kind="primary",
        method="POST",
        path=f"{API}/cases",
        body_template=body,
        disabled_reason=reason,
    )
    # Sửa ngay trên thẻ: không khóa vì thiếu trường (biểu mẫu bắt buộc đủ bốn trường; POST /cases kiểm tra lại)
    edit = CardAction(
        id="edit_create_draft",
        label=EDIT_DRAFT_LABEL,
        kind="secondary",
        method="POST",
        path=f"{API}/cases",
        body_template={
            "leave_type": "{{leave_type}}",
            "date_from": "{{date_from}}",
            "date_to": "{{date_to}}",
            "reason": "{{reason}}",
            "urgent": urgent,
        },
        inputs=[
            _leave_type_input(names, lt),
            ActionInput(name="date_from", kind="date", label="Từ ngày", required=True, default=d_from),
            ActionInput(name="date_to", kind="date", label="Đến ngày", required=True, default=d_to),
            ActionInput(name="reason", kind="note", label="Lý do", required=True, default=draft.get("reason")),
        ],
        disabled_reason=denied,
    )
    return Card(
        id=f"{chat_thread_id(session_id)}/leave_draft",
        type="leave_draft",
        thread_id=chat_thread_id(session_id),
        title="Bản nháp đơn xin nghỉ",
        subtitle="Chưa lưu, chưa gửi. Kiểm tra rồi bấm Tạo đơn nháp.",
        badge=Badge(label="Bản nháp", tone="neutral"),
        blocks=blocks,
        actions=[action, edit],
    )


# ---------- thẻ 9: handover_draft (bản nháp ghi chú bàn giao, chưa lưu) ----------


def handover_draft_card(draft: handover_svc.Draft, user: CurrentUser, cfg: ApprovalConfig) -> Card:
    """Thẻ bản nháp do Trợ lý tách từ giáo án. KHÔNG có trong DB: là kết quả của POST /cases/{id}/handover/draft.

    Nút "Lưu ghi chú bàn giao" gọi POST /cases/{id}/handover với đúng nội dung đang hiển thị (nhúng trong `body_template`
    kèm `version` của từng ghi chú); bấm mới ghi. Lớp, môn, tiết, ngày trong tiêu đề từng khối lấy từ DB."""
    c = draft.case
    blocks: list[Block] = [_note_block(n.period, n) for n in draft.notes]
    if draft.warning:
        blocks.append(ImpactNotesBlock(items=[ImpactNote(text=draft.warning, tone="warning")]))
    if draft.unassigned:
        blocks.append(
            ImpactNotesBlock(
                title="Chưa gán tiết (không lưu; nhập vào tiết đúng ở thẻ Ghi chú bàn giao nếu cần)",
                items=[ImpactNote(text=u[:600], tone="warning") for u in draft.unassigned],
            )
        )
    if not draft.notes:
        blocks.insert(
            0,
            ImpactNotesBlock(
                items=[ImpactNote(text="Chưa tách được ghi chú nào theo tiết. Bạn nhập tay từng tiết ở thẻ Ghi chú bàn giao.", tone="warning")]
            ),
        )
    body = {
        "source": draft.source,
        "notes": [
            {
                "period_id": n.period.id,
                "lesson_title": n.lesson_title,
                "content": n.content,
                "homework": n.homework,
                "remarks": n.remarks,
                "version": n.version,
            }
            for n in draft.notes
        ],
    }
    replaced = sum(1 for n in draft.notes if n.version)
    consequence = "Ghi chú được lưu theo từng tiết; người dạy thay của tiết đó sẽ thấy."
    if replaced:
        consequence += f" {replaced} tiết đã có ghi chú sẽ được thay bằng nội dung này."
    if draft.notes:
        action = _plain_action(
            f"/cases/{c.id}/handover",
            "confirm_handover",
            "Lưu ghi chú bàn giao",
            body,
            ActionConfirm(title="Lưu ghi chú bàn giao?", consequence=consequence, irreversible=False),
            rules.role_denial(user.role, rules.requester_roles(cfg), rules.requester_denied(cfg)),
        )
        actions = [action]
    else:
        actions = []
    who = "Trợ lý" if draft.source == "llm" else "Hệ thống"
    return Card(
        id=f"case:{c.id}/handover_draft",
        type="handover_draft",
        thread_id=case_thread_id(c.id),
        case_id=c.id,
        version=c.version,
        title="Bản nháp bàn giao bài dạy",
        subtitle=f"{who} tách từ giáo án của bạn, chưa lưu. Kiểm tra từng tiết rồi bấm Lưu."
        if draft.notes
        else "Chưa lưu gì.",
        badge=Badge(label="Bản nháp", tone="neutral"),
        blocks=blocks,
        actions=actions,
    )


def _plain_action(
    path: str, action_id: str, label: str, body: dict[str, Any], confirm: ActionConfirm | None, disabled: str | None
) -> CardAction:
    return CardAction(
        id=action_id,
        label=label,
        kind="primary",
        method="POST",
        path=f"{API}{path}",
        body_template=body,
        confirm=confirm,
        disabled_reason=disabled,
    )
