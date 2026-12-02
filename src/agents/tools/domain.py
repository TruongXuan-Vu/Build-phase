from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select

from src.agents.tools.context import ToolContext
from src.core import clock
from src.core.errors import NotFound
from src.core.labels import (
    DRAFT_FIELD_LABELS,
    case_state_label,
    fmt_date,
    fmt_range,
    period_status_label,
    weekday_label,
)
from src.db.models import Case, CasePeriod, SubstituteProposal, User
from src.services import calendar, cover, leave_balance, periods, policy
from src.services import cases as case_svc
from src.services.calendar import leave_working_days as working_days
from src.services.timetable_import import fold

MAX_CASES = 5


@dataclass
class ToolResult:
    text: str
    card_refs: list[str] = field(default_factory=list)
    citations: list[dict[str, Any]] = field(default_factory=list)
    draft: dict[str, Any] | None = None
    ok: bool = True


@dataclass
class Confirmation:
    question: str
    args: dict[str, Any]
    action: str | None = None


DEFAULT_CONFIRM_QUESTION = "Bạn có đồng ý cho trợ lý thực hiện hành động này không?"


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class CaseArgs(_Args):
    case_id: str = Field(min_length=1, max_length=64)


class PolicyArgs(_Args):
    # LLM hay đặt tên tham số là "query"/"q": nhận cả hai, vẫn lưu ở `question`
    question: str = Field(min_length=1, max_length=500, validation_alias=AliasChoices("question", "query", "q"))


class BalanceArgs(_Args):
    leave_type: str | None = Field(default=None, max_length=500)
    date_from: date | None = None
    date_to: date | None = None


class DaysArgs(_Args):
    date_from: date
    date_to: date | None = None


class DraftArgs(_Args):
    leave_type: str | None = Field(
        default=None, max_length=500, description="một loại nghỉ của trường, suy từ lý do; không suy được thì bỏ trống"
    )
    date_from: date | None = None
    date_to: date | None = None
    reason: str | None = Field(default=None, max_length=2000)
    urgent: bool = False


@dataclass(frozen=True)
class DomainTool:
    name: str
    description: str
    args: type[_Args]
    fn: Callable[[ToolContext, Any], ToolResult]
    read_only: bool = True
    needs_ctx: bool = True
    confirm: Callable[[ToolContext, Any], Confirmation | ToolResult] | None = None

    def signature(self) -> str:
        parts = []
        for name, f in self.args.model_fields.items():
            kind = (getattr(f.annotation, "__name__", None) or str(f.annotation)).replace("typing.", "").replace("datetime.", "")
            need = "bắt buộc" if f.is_required() else "tùy chọn"
            parts.append(f"{name}: {kind} ({need}{', ' + f.description if f.description else ''})")
        return ", ".join(parts) or "không có tham số"

    def run(self, ctx: ToolContext | None, raw_args: dict) -> ToolResult:
        if ctx is None and self.needs_ctx:
            return ToolResult("Không xác định được người hỏi (chưa đăng nhập), không tra cứu được.", ok=False)
        try:
            parsed = self.args.model_validate(raw_args or {})
        except ValidationError as exc:
            fields = ", ".join(".".join(str(p) for p in e["loc"]) for e in exc.errors()) or "tham số"
            return ToolResult(f"Tham số không hợp lệ: {fields}", ok=False)
        return self.fn(ctx, parsed)

    def ask(self, ctx: ToolContext | None, raw_args: dict) -> Confirmation | ToolResult:
        if ctx is None and self.needs_ctx:
            return ToolResult("Không xác định được người hỏi (chưa đăng nhập), không làm được.", ok=False)
        try:
            parsed = self.args.model_validate(raw_args or {})
        except ValidationError as exc:
            fields = ", ".join(".".join(str(p) for p in e["loc"]) for e in exc.errors()) or "tham số"
            return ToolResult(f"Tham số không hợp lệ: {fields}", ok=False)
        if self.confirm is None:
            return Confirmation(DEFAULT_CONFIRM_QUESTION, parsed.model_dump(mode="json", exclude_none=True))
        return self.confirm(ctx, parsed)


def _case_line(case, leave_names: dict[str, str]) -> str:
    return (
        f"{leave_names.get(case.leave_type, case.leave_type)} {fmt_range(case.date_from, case.date_to)}: "
        f"{case_state_label(case.state)} (mã {case.id})"
    )


def _leave_names(ctx: ToolContext) -> dict[str, str]:
    return {lt.code: lt.name for lt in ctx.pack.leave_types}


def list_my_cases(ctx: ToolContext, _: NoArgs) -> ToolResult:
    with ctx.read_only_session() as s:
        cases = [c for c in case_svc.list_cases(s, ctx.user, config=ctx.cfg) if c.requester_id == ctx.user.id]
        names = _leave_names(ctx)
        if not cases:
            return ToolResult("Bạn chưa có đơn nghỉ nào.")
        shown = cases[:MAX_CASES]
        lines = [_case_line(c, names) for c in shown]
        more = f" (và {len(cases) - len(shown)} đơn cũ hơn)" if len(cases) > len(shown) else ""
        return ToolResult(
            "Đơn nghỉ của bạn, mới nhất trước" + more + ":\n- " + "\n- ".join(lines),
            card_refs=[f"case:{c.id}" for c in shown],
        )


def get_case_status(ctx: ToolContext, args: CaseArgs) -> ToolResult:
    with ctx.read_only_session() as s:
        try:
            case = case_svc.get_case(s, ctx.user, args.case_id, ctx.cfg)
        except NotFound:
            return ToolResult("Không tìm thấy đơn này trong phạm vi bạn được xem.", ok=False)
        rows = case_svc.period_views(s, case)
        counts: dict[str, int] = {}
        for p, _prop in rows:
            counts[period_status_label(p.status)] = counts.get(period_status_label(p.status), 0) + 1
        tail = ("; tiết: " + ", ".join(f"{k} {v}" for k, v in counts.items())) if rows else ""
        return ToolResult(_case_line(case, _leave_names(ctx)) + tail, card_refs=[f"case:{case.id}"])


def _reply_state(p: CasePeriod, prop: SubstituteProposal, now: datetime, leaves: list[Case]) -> str:
    if p.status != "assigned":
        return period_status_label(p.status)
    if periods.on_pending_leave(p, leaves):
        return "trùng đơn nghỉ đang chờ duyệt của bạn; đơn được duyệt thì tiết tự về tổ trưởng"
    if cover.reply_open(prop, now):
        by = prop.respond_by if prop.respond_by.tzinfo else prop.respond_by.replace(tzinfo=UTC)
        return f"chờ bạn trả lời trước {by.astimezone(clock.VN_TZ):%H:%M %d/%m}, không trả lời thì coi như nhận"
    return "bạn đã nhận"


def list_my_substitute_periods(ctx: ToolContext, _: NoArgs) -> ToolResult:
    with ctx.read_only_session() as s:
        q = (
            select(CasePeriod, SubstituteProposal)
            .join(SubstituteProposal, SubstituteProposal.case_period_id == CasePeriod.id)
            .where(
                SubstituteProposal.tenant_id == ctx.user.tenant_id,
                SubstituteProposal.teacher_id == ctx.user.id,
                SubstituteProposal.status.in_(("assigned", "exemption_requested")),
            )
            .order_by(CasePeriod.date, CasePeriod.period)
        )
        rows = list(s.execute(q).all())
        if not rows:
            return ToolResult("Hiện bạn không có tiết dạy thay nào đang chờ.")
        lines, refs = [], []
        now = clock.now()
        leaves = periods.pending_leaves(s, ctx.user.tenant_id, ctx.user.id)
        for p, prop in rows[:20]:
            where = f"tiết {p.period} lớp {p.class_id}" if p.period else "cả ca"
            lines.append(
                f"{fmt_date(p.date)} {where}{' môn ' + p.subject if p.subject else ''}: {_reply_state(p, prop, now, leaves)}"
            )
            ref = f"case:{p.case_id}"
            if ref not in refs:
                refs.append(ref)
        return ToolResult("Các tiết bạn được bố trí dạy thay:\n- " + "\n- ".join(lines), card_refs=refs[:MAX_CASES])


class SuggestArgs(_Args):
    case_id: str | None = Field(default=None, max_length=64, description="mã ca; trống = các ca đang chờ bố trí")


def suggest_substitutes(ctx: ToolContext, args: SuggestArgs) -> ToolResult:
    from src.core import period_fsm as pf
    from src.core.errors import Forbidden
    from src.core.fsm import coordinator_authority
    from src.services import suggestions

    if ctx.cfg.coordinator_scope(ctx.user.role) is None:
        own = list_my_substitute_periods(ctx, NoArgs())
        return ToolResult(
            f"{ctx.cfg.role_label(ctx.user.role)} không sắp xếp người dạy thay nên không có gợi ý để xem. {own.text}",
            card_refs=own.card_refs,
        )
    with ctx.read_only_session() as s:
        if args.case_id:
            try:
                cases = [case_svc.get_case(s, ctx.user, args.case_id, ctx.cfg)]
            except NotFound:
                return ToolResult("Không tìm thấy ca này trong phạm vi bạn được xem.", ok=False)
        else:
            cases = [c for c in case_svc.list_cases(s, ctx.user, config=ctx.cfg) if c.state in pf.POST_APPROVAL_STATES]
        actor = case_svc._actor(s, ctx.user, ctx.cfg)
        blocks, refs, refused = [], [], []
        todo = []
        for case in cases:
            open_rows = [p for p, _ in case_svc.period_views(s, case) if p.status == pf.OPEN]
            if not open_rows:
                continue
            try:
                coordinator_authority(case_svc._facts(s, case, ctx.cfg), actor, ctx.cfg)
            except Forbidden as exc:
                refused.append((case, open_rows, str(exc).rstrip(".")))
                continue
            todo.append((case, open_rows))
        for case, open_rows in todo[:MAX_CASES]:
            plan = suggestions.suggest_for_periods(s, case, open_rows, ctx.cfg, ctx.pack)
            lines = []
            for p in open_rows:
                prop = plan.suggestions.get(p.id)
                where = f"{fmt_date(p.date)} tiết {p.period} lớp {p.class_id}" if p.period else f"{fmt_date(p.date)} cả ca"
                if prop is None:
                    lines.append(f"{where}: chưa gợi ý được")
                elif prop.teacher is not None:
                    lines.append(f"{where}: đề xuất {prop.teacher.name} ({prop.reason})")
                else:
                    lines.append(f"{where}: {prop.reason}")
            requester = s.get(User, case.requester_id)
            who = requester.name if requester else "một giáo viên"
            blocks.append(f"Ca của {who} ({fmt_range(case.date_from, case.date_to)}):\n- " + "\n- ".join(lines))
            refs.append(f"case:{case.id}")
        others = _others_text(s, refused)
        refused_refs = [f"case:{c.id}" for c, _, _ in refused[:MAX_CASES]]  # đọc id khi phiên DB còn mở
    if not blocks:
        if not refused:
            return ToolResult("Không có tiết nào đang chờ bố trí trong các ca bạn điều phối.")
        return ToolResult(others, card_refs=refused_refs)
    text = "Gợi ý người dạy thay (hệ thống chỉ gợi ý, bạn chốt bằng nút trên thẻ của ca):\n" + "\n".join(blocks)
    return ToolResult(text + ("\n" + others if refused else ""), card_refs=refs)


def _others_text(s, refused: list) -> str:
    if not refused:
        return ""
    n_periods = sum(len(rows) for _, rows, _ in refused)
    lines = []
    for case, rows, _ in refused[:MAX_CASES]:
        requester = s.get(User, case.requester_id)
        who = requester.name if requester else "một giáo viên"
        dept = f"tổ trưởng tổ {requester.department}" if requester and requester.department else "tổ trưởng cùng tổ"
        where = ", ".join(f"tiết {p.period} lớp {p.class_id}" if p.period else "cả ca" for p in rows)
        lines.append(f"Ca của {who} ({fmt_range(case.date_from, case.date_to)}): {where}; do {dept} điều phối")
    more = f" (và {len(refused) - MAX_CASES} ca khác)" if len(refused) > MAX_CASES else ""
    return (
        f"Có {n_periods} tiết chưa có người dạy trong {len(refused)} ca bạn xem được{more}, nhưng không cần bạn bố trí "
        f"({refused[0][2]}):\n- " + "\n- ".join(lines)
    )


def lookup_policy(ctx: ToolContext, args: PolicyArgs) -> ToolResult:
    hits = policy.search(ctx.pack, args.question)
    if not hits:
        return ToolResult("Không tìm thấy quy định liên quan trong quy chế đã nạp.", ok=False)
    cites = [policy.cite(ctx.pack, h) for h in hits]
    return ToolResult("\n".join(f"[{h.id}] {h.title}: {h.text}" for h in hits), citations=cites)


def check_leave_balance(ctx: ToolContext, args: BalanceArgs) -> ToolResult:
    if ctx.user.role not in ctx.cfg.requester_roles:
        return ToolResult(
            f"{ctx.cfg.role_label(ctx.user.role)} không tạo đơn nghỉ trong hệ thống nên không có số dư phép.", ok=False
        )
    code = _match_leave_type(ctx, args.leave_type)
    codes = [code] if code else [lt.code for lt in ctx.pack.leave_types]
    requested = None
    if args.date_from:
        date_to = args.date_to or args.date_from
        if date_to < args.date_from:
            return ToolResult("Ngày kết thúc sớm hơn ngày bắt đầu.", ok=False)
        requested = (args.date_from, date_to)
    year = (args.date_from or clock.today()).year
    with ctx.read_only_session() as s:
        rows = [
            leave_balance.balance_for(
                s,
                tenant_id=ctx.user.tenant_id,
                user_id=ctx.user.id,
                leave_type=c,
                pack=ctx.pack,
                year=year,
                requested=requested,
            )
            for c in codes
        ]
    cites = []
    for b in rows:
        snippet = policy.by_id(ctx.pack, f"PACK-LEAVE-{b.leave_type.upper()}")
        if snippet:
            cites.append(policy.cite(ctx.pack, snippet))
    text = "\n".join(f"- {b.summary()}" for b in rows)
    return ToolResult("Số dư phép của bạn (tính từ đơn trong hệ thống, đã trừ ngày lễ):\n" + text, citations=cites)


def count_working_days(ctx: ToolContext, args: DaysArgs) -> ToolResult:
    date_to = args.date_to or args.date_from
    if date_to < args.date_from:
        return ToolResult("Ngày kết thúc sớm hơn ngày bắt đầu.", ok=False)
    n = working_days(args.date_from, date_to, ctx.pack)
    hol = calendar.holidays_in(args.date_from, date_to, ctx.pack)
    text = f"{fmt_range(args.date_from, date_to)}: {n} ngày làm việc"
    if hol:
        text += " (đã trừ " + "; ".join(f"{fmt_date(h.day)} {h.name}" for h in hol) + ")"
    return ToolResult(text + ".")


def _match_leave_type(ctx: ToolContext, raw: str | None) -> str | None:
    if not raw:
        return None
    key = fold(raw)
    for lt in ctx.pack.leave_types:
        if key == lt.code or key == fold(lt.name):
            return lt.code
    said = set(key.split())
    scored = []
    for lt in ctx.pack.leave_types:
        words = [w for w in fold(lt.name).split() if w != "nghi"]
        hit = sum(1 for w in words if w in said)
        if hit:
            scored.append((hit, lt.code))
    scored.sort(reverse=True)
    if scored and (len(scored) == 1 or scored[0][0] > scored[1][0]):
        return scored[0][1]
    return None


def _spoken_range(date_from: date, date_to: date) -> str:
    first = f"{weekday_label(date_from)} {fmt_date(date_from)}"
    return first if date_from == date_to else f"{first} đến {weekday_label(date_to)} {fmt_date(date_to)}"


def _not_a_working_day(ctx: ToolContext, date_from: date, date_to: date) -> str:
    holidays = "; ".join(f"{fmt_date(h.day)} {h.name}" for h in calendar.holidays_in(date_from, date_to, ctx.pack))
    return (
        f"{_spoken_range(date_from, date_to)} không có ngày làm việc nào{f' ({holidays})' if holidays else ''}, nên không cần "
        "xin nghỉ và chưa soạn đơn. Nếu người hỏi muốn nghỉ ngày khác thì cần cho biết ngày đó."
    )


def draft_leave_request(ctx: ToolContext, args: DraftArgs) -> ToolResult:
    if ctx.user.role not in ctx.cfg.requester_roles:
        who = ctx.cfg.role_label(ctx.user.role)
        return ToolResult(f"{who} không tạo đơn nghỉ trong hệ thống.", ok=False)
    code = _match_leave_type(ctx, args.leave_type)
    date_to = args.date_to or args.date_from
    if args.date_from and date_to and args.date_from <= date_to and working_days(args.date_from, date_to) == 0:
        return ToolResult(_not_a_working_day(ctx, args.date_from, date_to))
    draft: dict[str, Any] = {
        "leave_type": code,
        "date_from": args.date_from.isoformat() if args.date_from else None,
        "date_to": date_to.isoformat() if date_to else None,
        "reason": (args.reason or "").strip() or None,
        "urgent": bool(args.urgent),
    }
    missing = [k for k in ("leave_type", "date_from", "date_to", "reason") if not draft[k]]
    problems: list[str] = []
    if args.leave_type and not code:
        names = ", ".join(lt.name for lt in ctx.pack.leave_types)
        problems.append(f'Không có loại nghỉ "{args.leave_type}"; các loại hiện có: {names}')
    if args.date_from and date_to:
        if date_to < args.date_from:
            problems.append("Ngày kết thúc sớm hơn ngày bắt đầu")
        else:
            draft["working_days"] = working_days(args.date_from, date_to)
    warnings: list[str] = []
    if (
        args.date_from
        and not args.urgent
        and args.date_from <= clock.today()
        and ctx.pack.approval.urgent.auto_flag_same_day
    ):
        draft["urgent"] = True
        warnings.append("Đơn bắt đầu từ hôm nay trở về trước nên được đánh dấu nghỉ đột xuất")
    if args.date_from and date_to:
        with ctx.read_only_session() as s:
            duties = periods.duties_on(s, ctx.user.tenant_id, ctx.user.id, args.date_from, date_to)
            if held := periods.duties_warning(duties):
                warnings.append(held)
    if code and args.date_from and date_to and not problems:
        with ctx.read_only_session() as s:
            bal = leave_balance.balance_for(
                s,
                tenant_id=ctx.user.tenant_id,
                user_id=ctx.user.id,
                leave_type=code,
                pack=ctx.pack,
                year=args.date_from.year,
                requested=(args.date_from, date_to),
            )
            clash = [
                fmt_range(c.date_from, c.date_to)
                for c in case_svc.overlapping_cases(s, ctx.user.tenant_id, ctx.user.id, args.date_from, date_to)
            ]
        if not bal.sufficient:
            warnings.append(bal.summary().rstrip("."))
        if clash:
            spans = ", ".join(clash)
            warnings.append(f"Trùng ngày với đơn đã gửi ({spans})")
    if args.date_from and args.date_from < clock.today():
        warnings.append("Ngày bắt đầu đã qua; kiểm tra lại nếu không phải đơn bổ sung")
    lt = next((x for x in ctx.pack.leave_types if x.code == code), None)
    if lt is not None and lt.needs_attachment:
        warnings.append(f"{lt.name} cần kèm giấy tờ theo quy chế")
    draft["missing_fields"] = missing
    draft["problems"] = problems
    draft["warnings"] = warnings
    cites = []
    if code:
        snippet = policy.by_id(ctx.pack, f"PACK-LEAVE-{code.upper()}")
        if snippet:
            cites.append(policy.cite(ctx.pack, snippet))
    if missing:
        ask = ", ".join(DRAFT_FIELD_LABELS[m] for m in missing)
        text = f"Đã soạn bản nháp đơn (chưa gửi, chưa lưu), còn thiếu: {ask}. Người hỏi điền ngay trên bản nháp hoặc trả lời ở đây."
    else:
        said = f"{next(x.name for x in ctx.pack.leave_types if x.code == code)}, {_spoken_range(args.date_from, date_to)}"
        text = (
            f"Đã soạn bản nháp đơn (chưa gửi, chưa lưu): {said}. Người hỏi mở bản nháp để xem, sửa nếu cần rồi bấm "
            '"Tạo đơn nháp" để lưu.'
        )
    if problems:
        text += " Cần xem lại: " + "; ".join(problems) + "."
    if warnings:
        text += " Lưu ý: " + "; ".join(warnings) + "."
    return ToolResult(text, citations=cites, draft=draft, ok=not problems)


class HandoverArgs(_Args):
    period: int | None = Field(default=None, ge=1, le=15, description="số tiết trong ngày")
    class_name: str | None = Field(default=None, max_length=32, description='tên lớp, vd "8A"')
    day: date | None = Field(default=None, description="ngày dạy (YYYY-MM-DD); trống = các tiết từ hôm nay trở đi")


def get_handover_note(ctx: ToolContext, args: HandoverArgs) -> ToolResult:
    from src.core import period_fsm as pf
    from src.services import handover as handover_svc

    today = clock.today()
    cls = (args.class_name or "").strip().lower().replace(" ", "")
    lines: list[str] = []
    refs: list[str] = []
    searched = 0
    with ctx.read_only_session() as s:
        for case in case_svc.list_cases(s, ctx.user, config=ctx.cfg):
            if case.state not in pf.POST_APPROVAL_STATES:
                continue
            notes = {n.case_period_id: n for n in handover_svc.visible_notes(s, ctx.user, case, ctx.cfg)}
            sees_all = case.requester_id == ctx.user.id or handover_svc.is_observer(s, ctx.user, case, ctx.cfg)
            for p, prop in case_svc.period_views(s, case):
                if not sees_all and (prop is None or prop.teacher_id != ctx.user.id):
                    continue
                if p.period is None or (args.period and p.period != args.period):
                    continue
                if cls and (p.class_id or "").lower().replace(" ", "") != cls:
                    continue
                if (args.day and p.date != args.day) or (not args.day and p.date < today):
                    continue
                searched += 1
                note = notes.get(p.id)
                where = f"{fmt_date(p.date)} tiết {p.period} lớp {p.class_id}" + (f" môn {p.subject}" if p.subject else "")
                if note is None:
                    lines.append(f"{where}: người nghỉ chưa để lại ghi chú bàn giao")
                    continue
                parts = [
                    f"{label}: {getattr(note, name)}"
                    for name, label in (
                        ("lesson_title", "Tên bài"),
                        ("content", "Nội dung"),
                        ("homework", "Bài tập"),
                        ("remarks", "Lưu ý"),
                    )
                    if getattr(note, name)
                ]
                lines.append(f"{where}: " + "; ".join(parts))
                refs.append(f"case:{case.id}")
    if not searched:
        return ToolResult("Không thấy tiết nào khớp trong các ca bạn được xem.", ok=False)
    return ToolResult(
        "Ghi chú bàn giao bài dạy (do người xin nghỉ viết, chưa qua chỉnh sửa):\n- " + "\n- ".join(lines[: MAX_CASES * 2]),
        card_refs=list(dict.fromkeys(refs))[:MAX_CASES],
    )


TOOLS: dict[str, DomainTool] = {
    t.name: t
    for t in (
        DomainTool("list_my_cases", "Liệt kê đơn nghỉ của chính người hỏi và trạng thái", NoArgs, list_my_cases),
        DomainTool("get_case_status", "Trạng thái một đơn nghỉ theo mã (case_id)", CaseArgs, get_case_status),
        DomainTool(
            "list_my_substitute_periods",
            "Các tiết người hỏi đang được bố trí dạy thay và còn phải trả lời hay không (giáo viên hỏi \"có tiết nào cần "
            "dạy thay\", \"tôi phải dạy thay tiết nào\")",
            NoArgs,
            list_my_substitute_periods,
        ),
        DomainTool(
            "get_handover_note",
            "Xem ghi chú bàn giao bài dạy (tên bài, nội dung, bài tập, lưu ý) của một tiết theo số tiết, lớp, ngày; chỉ "
            "đọc, chỉ tiết người hỏi được xem",
            HandoverArgs,
            get_handover_note,
        ),
        DomainTool(
            "suggest_substitutes",
            "Gợi ý người dạy thay cho các tiết chưa bố trí (chỉ người điều phối của ca; case_id không bắt buộc). Chỉ gợi "
            "ý, không bố trí",
            SuggestArgs,
            suggest_substitutes,
        ),
        DomainTool(
            "lookup_policy", "Tra quy chế nghỉ và dạy thay của trường, có mã trích dẫn", PolicyArgs, lookup_policy
        ),
        DomainTool(
            "check_leave_balance",
            "Số dư phép của chính người hỏi theo loại nghỉ (leave_type, không bắt buộc), có thể kèm khoảng định xin "
            "(date_from, date_to YYYY-MM-DD) để biết còn đủ không",
            BalanceArgs,
            check_leave_balance,
        ),
        DomainTool(
            "count_working_days",
            "Đếm số ngày làm việc của một khoảng ngày (date_from, date_to YYYY-MM-DD), đã trừ cuối tuần và ngày lễ",
            DaysArgs,
            count_working_days,
        ),
        DomainTool(
            "draft_leave_request",
            "Soạn NHÁP đơn nghỉ từ lời người hỏi (leave_type, date_from, date_to YYYY-MM-DD, reason, urgent); không lưu",
            DraftArgs,
            draft_leave_request,
        ),
    )
}
