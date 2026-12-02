"""Tool theo VAI TRÒ của Trợ lý (chỉ đọc): đơn chờ người hỏi duyệt, và việc trong ngày của người hỏi.

Vì sao tồn tại: `list_my_cases` chỉ xét đơn do chính người hỏi tạo, nên tổ trưởng hỏi "có đơn nào hôm nay" hay "đơn nào
cần tôi duyệt" nhận câu "bạn chưa có đơn" dù trong tổ có ca cần bố trí. Hai tool này đọc phạm vi xem như API
(`case_svc.list_cases`) rồi trả lời theo đúng quyền của vai trò:

- Ban Giám hiệu (hiệu trưởng, phó hiệu trưởng): đơn đang chờ CHÍNH họ duyệt (kiểm bằng luật duyệt của FSM);
- vai trò không duyệt (tổ trưởng, giáo viên, điều phối viên): nói rõ ai duyệt, rồi chỉ sang việc của vai trò đó;
- người điều phối (tổ trưởng cùng tổ; lãnh đạo dự phòng): ca trong phạm vi và số tiết chưa có người dạy.

`absences_in_range` trả lời "ai nghỉ tuần này / từ ngày X đến Y" bằng MỘT lần gọi (tuần do code tính, thứ 2 đến chủ nhật).

Mọi con số do code đếm; câu chữ tiếng Việt, ngày dd/mm/yyyy, không in mã trạng thái hay tên tool.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from pydantic import Field
from sqlalchemy import select

from src.agents.tools.context import ToolContext
from src.agents.tools.domain import MAX_CASES, DomainTool, NoArgs, ToolResult, _Args, _leave_names
from src.core import clock, fsm
from src.core import period_fsm as pf
from src.core.errors import Forbidden
from src.core.labels import case_state_label, fmt_date, fmt_range, weekday_label
from src.db.models import CasePeriod, SubstituteProposal, User
from src.services import cases as case_svc

_HIDDEN_STATES = frozenset({fsm.DRAFT, fsm.CANCELLED})  # nháp chưa gửi và đơn đã hủy không phải "việc"


def _approver_text(ctx: ToolContext) -> str:
    cfg = ctx.cfg
    return " hoặc ".join(cfg.role_label(r) for r in cfg.deciding_roles)


def describe_asker(ctx: ToolContext | None) -> str:
    """Một câu mô tả người hỏi cho prompt của LLM: vai trò, có duyệt đơn không, có điều phối người thay không."""
    if ctx is None:
        return "(không rõ người hỏi)"
    cfg, user = ctx.cfg, ctx.user
    parts = [cfg.role_label(user.role) + (f" (tổ {user.department})" if user.department else "")]
    if user.role in cfg.deciding_roles:
        parts.append("duyệt đơn nghỉ của cả trường (cùng quyền với người còn lại trong Ban Giám hiệu)")
    else:
        parts.append(f"KHÔNG duyệt đơn nghỉ (đơn do {_approver_text(ctx)} duyệt)")
    scope = cfg.coordinator_scope(user.role)
    if scope == "department":
        parts.append("bố trí người dạy thay cho các ca của người cùng tổ")
    elif scope == "tenant":
        parts.append("chỉ bố trí người dạy thay dự phòng (khi tổ không có tổ trưởng, hoặc tổ trưởng là người nghỉ)")
    else:
        parts.append("không bố trí người dạy thay")
    return "; ".join(parts)


def _requester_name(s, case) -> str:
    user = s.get(User, case.requester_id)
    return user.name if user else "một giáo viên"


def _approvable(s, ctx: ToolContext) -> list:
    """Đơn đang chờ duyệt mà CHÍNH người hỏi duyệt được (đúng luật duyệt của FSM: không tự duyệt)."""
    actor = case_svc._actor(s, ctx.user, ctx.cfg)
    out = []
    for case in case_svc.list_cases(s, ctx.user, state=fsm.AWAITING_APPROVAL, config=ctx.cfg):
        try:
            fsm._approval_authority(case_svc._facts(s, case, ctx.cfg), actor, ctx.cfg)
        except Forbidden:
            continue
        out.append(case)
    return out


def _cancel_requests(s, ctx: ToolContext) -> list:
    """Đơn đã duyệt có yêu cầu xin hủy nghỉ đang chờ mà CHÍNH người hỏi quyết định được (đúng luật của FSM)."""
    actor = case_svc._actor(s, ctx.user, ctx.cfg)
    out = []
    for case in case_svc.list_cases(s, ctx.user, config=ctx.cfg):
        if case.cancel_requested_at is None or case.state not in fsm.CANCEL_REQUESTABLE_STATES:
            continue
        try:
            fsm._approval_authority(case_svc._facts(s, case, ctx.cfg), actor, ctx.cfg)
        except Forbidden:
            continue
        out.append(case)
    return out


def _open_periods_i_coordinate(s, ctx: ToolContext, day: date | None = None) -> list[tuple]:
    """(ca, [tiết chưa có người]) cho các ca người hỏi ĐƯỢC bố trí (đúng quyền như nút trên thẻ)."""
    if ctx.cfg.coordinator_scope(ctx.user.role) is None:
        return []
    actor = case_svc._actor(s, ctx.user, ctx.cfg)
    out = []
    for case in case_svc.list_cases(s, ctx.user, config=ctx.cfg):
        if case.state not in pf.POST_APPROVAL_STATES:
            continue
        try:
            fsm.coordinator_authority(case_svc._facts(s, case, ctx.cfg), actor, ctx.cfg)
        except Forbidden:
            continue
        rows = [p for p, _ in case_svc.period_views(s, case) if p.status == pf.OPEN and (day is None or p.date == day)]
        if rows:
            out.append((case, rows))
    return out


def _case_brief(s, case, names: dict[str, str], *, with_name: bool) -> str:
    who = f"{_requester_name(s, case)}, " if with_name else ""
    return (
        f"{who}{names.get(case.leave_type, case.leave_type)} {fmt_range(case.date_from, case.date_to)}: "
        f"{case_state_label(case.state)}"
    )


def cases_to_approve(ctx: ToolContext, _: NoArgs) -> ToolResult:
    cfg, user = ctx.cfg, ctx.user
    label = cfg.role_label(user.role)
    with ctx.read_only_session() as s:
        if user.role not in cfg.deciding_roles:
            text = f"{label} không duyệt đơn nghỉ; đơn do {_approver_text(ctx)} duyệt."
            todo = _open_periods_i_coordinate(s, ctx)
            if cfg.coordinator_scope(user.role) is not None:
                n = sum(len(rows) for _, rows in todo)
                text += (
                    f" Việc của {label.lower()} là bố trí người dạy thay cho các ca đã duyệt: hiện có {n} tiết chưa có "
                    f"người dạy trong {len(todo)} ca bạn điều phối."
                    if todo
                    else f" Việc của {label.lower()} là bố trí người dạy thay cho các ca đã duyệt: hiện không có tiết "
                    "nào chờ bố trí trong các ca bạn điều phối."
                )
            return ToolResult(text, card_refs=[f"case:{c.id}" for c, _ in todo[:MAX_CASES]])
        cases = _approvable(s, ctx)
        cancels = _cancel_requests(s, ctx)
        if not cases and not cancels:
            return ToolResult("Hiện không có đơn nào chờ bạn duyệt.")
        names = _leave_names(ctx)
        parts: list[str] = []
        shown = cases[:MAX_CASES]
        if cases:
            more = f" (và {len(cases) - len(shown)} đơn khác)" if len(cases) > len(shown) else ""
            lines = [_case_brief(s, c, names, with_name=True) for c in shown]
            parts.append(
                f"Có {len(cases)} đơn chờ bạn duyệt{more}; duyệt bằng nút trên thẻ của từng đơn:\n- " + "\n- ".join(lines)
            )
        shown_cancels = cancels[: max(MAX_CASES - len(shown), 0)]
        if cancels:
            lines = [_case_brief(s, c, names, with_name=True) for c in shown_cancels]
            parts.append(
                f"Có {len(cancels)} yêu cầu xin hủy nghỉ chờ bạn quyết định (đồng ý hoặc không, bằng nút trên thẻ)"
                + (":\n- " + "\n- ".join(lines) if lines else ".")
            )
        return ToolResult("\n".join(parts), card_refs=[f"case:{c.id}" for c in [*shown, *shown_cancels]])


class DayArgs(_Args):
    day: date | None = Field(default=None, description="ngày cần xem (YYYY-MM-DD); trống = hôm nay")


def my_work_overview(ctx: ToolContext, args: DayArgs) -> ToolResult:
    cfg, user = ctx.cfg, ctx.user
    day = args.day or clock.today()
    when = "hôm nay" if day == clock.today() else f"ngày {fmt_date(day)}"
    names = _leave_names(ctx)
    sections: list[str] = []
    refs: list[str] = []

    def ref(case_id: str) -> None:
        if f"case:{case_id}" not in refs:
            refs.append(f"case:{case_id}")

    with ctx.read_only_session() as s:
        visible = [
            c
            for c in case_svc.list_cases(s, user, date_from=day, date_to=day, config=cfg)
            if c.state not in _HIDDEN_STATES or c.requester_id == user.id
        ]
        mine = [c for c in visible if c.requester_id == user.id]
        if mine:
            sections.append(
                f"Đơn nghỉ của bạn có {when}:\n- " + "\n- ".join(_case_brief(s, c, names, with_name=False) for c in mine)
            )
            for c in mine:
                ref(c.id)

        q = (
            select(CasePeriod)
            .join(SubstituteProposal, SubstituteProposal.case_period_id == CasePeriod.id)
            .where(
                SubstituteProposal.tenant_id == user.tenant_id,
                SubstituteProposal.teacher_id == user.id,
                SubstituteProposal.status.in_(("assigned", "exemption_requested")),
                CasePeriod.date == day,
            )
            .order_by(CasePeriod.period)
        )
        periods = list(s.scalars(q))
        if periods:
            lines = [
                (f"tiết {p.period} lớp {p.class_id}" if p.period else "cả ca") + (f" môn {p.subject}" if p.subject else "")
                for p in periods
            ]
            sections.append(f"Tiết bạn dạy thay {when}:\n- " + "\n- ".join(lines))
            for p in periods:
                ref(p.case_id)

        if user.role in cfg.deciding_roles:
            pending = _approvable(s, ctx)
            if pending:
                sections.append(f"Đơn chờ bạn duyệt (mọi ngày): {len(pending)} đơn.")
                for c in pending[:MAX_CASES]:
                    ref(c.id)

        todo = _open_periods_i_coordinate(s, ctx, day)
        if todo:
            n = sum(len(rows) for _, rows in todo)
            lines = [f"{_requester_name(s, c)}: {len(rows)} tiết" for c, rows in todo]
            sections.append(f"Tiết chưa có người dạy {when} trong các ca bạn điều phối ({n} tiết):\n- " + "\n- ".join(lines))
            for c, _ in todo:
                ref(c.id)

        others = [c for c in visible if c.requester_id != user.id and c.state not in _HIDDEN_STATES]
        coordinator = cfg.coordinator_scope(user.role) is not None
        if others and (coordinator or user.role == cfg.approver_role or user.role in case_svc.EXTRA_VIEW_ALL_ROLES):
            shown = others[:MAX_CASES]
            more = f" (và {len(others) - len(shown)} ca khác)" if len(others) > len(shown) else ""
            sections.append(
                f"Ca nghỉ có {when} trong phạm vi bạn xem{more}:\n- "
                + "\n- ".join(_case_brief(s, c, names, with_name=True) for c in shown)
            )
            for c in shown:
                ref(c.id)

    if not sections:
        text = f"{when.capitalize()} bạn không có đơn nghỉ, tiết dạy thay hay việc nào cần xử lý."
        if user.role not in cfg.deciding_roles and cfg.coordinator_scope(user.role) is not None:
            text += f" ({cfg.role_label(user.role)} không duyệt đơn; việc của bạn là bố trí người dạy thay khi có ca.)"
        return ToolResult(text)
    return ToolResult("\n".join(sections), card_refs=refs[:MAX_CASES])


MAX_RANGE_DAYS = 31
MAX_ABSENCE_LINES = 20
_NOT_ABSENT = frozenset({fsm.DRAFT, fsm.CANCELLED, fsm.REJECTED})  # chưa gửi, đã hủy, bị từ chối: người đó không nghỉ
_WEEK_OFFSET = {"this": 0, "next": 7, "previous": -7}


class RangeArgs(_Args):
    week: Literal["this", "next", "previous"] | None = Field(
        default=None, description='"this" = tuần này, "next" = tuần sau, "previous" = tuần trước (thứ 2 đến chủ nhật)'
    )
    date_from: date | None = Field(default=None, description="ngày đầu YYYY-MM-DD (thay cho week)")
    date_to: date | None = Field(default=None, description="ngày cuối YYYY-MM-DD; trống = bằng date_from")


def week_range(week: str, today: date) -> tuple[date, date]:
    """Tuần chứa `today` (thứ 2 đến chủ nhật), dịch theo `week`. Chủ nhật 22/11/2026: tuần này là 16/11 đến 22/11."""
    monday = today - timedelta(days=today.weekday()) + timedelta(days=_WEEK_OFFSET[week])
    return monday, monday + timedelta(days=6)


def absences_in_range(ctx: ToolContext, args: RangeArgs) -> ToolResult:
    """Ai nghỉ trong một tuần hay khoảng ngày, trong phạm vi người hỏi được xem; một lần gọi thay cho gọi từng ngày.

    Đơn giống hệt nhau (cùng người, loại nghỉ, ngày và trạng thái) gộp thành một dòng có số đơn, để không lẫn "5 đơn đã bố
    trí" với một đơn còn chờ bố trí cùng ngày (test tay MT-08)."""
    cfg, user = ctx.cfg, ctx.user
    if args.date_from:
        start, end = args.date_from, args.date_to or args.date_from
    else:
        start, end = week_range(args.week or "this", clock.today())
    if end < start:
        return ToolResult("Ngày cuối phải sau ngày đầu.", ok=False)
    if (end - start).days + 1 > MAX_RANGE_DAYS:
        return ToolResult(f"Khoảng ngày quá dài: tối đa {MAX_RANGE_DAYS} ngày mỗi lần.", ok=False)
    span = f"từ {weekday_label(start).lower()} {fmt_date(start)} đến {weekday_label(end).lower()} {fmt_date(end)}"
    names = _leave_names(ctx)
    see_others = (
        cfg.coordinator_scope(user.role) is not None
        or user.role == cfg.approver_role
        or user.role in cfg.deciding_roles
        or user.role in case_svc.EXTRA_VIEW_ALL_ROLES
    )
    with ctx.read_only_session() as s:
        cases = [
            c
            for c in case_svc.list_cases(s, user, date_from=start, date_to=end, config=cfg)
            if c.state not in _NOT_ABSENT and (see_others or c.requester_id == user.id)
        ]
        cases.sort(key=lambda c: (c.date_from, c.date_to, _requester_name(s, c)))
        groups: dict[str, list[str]] = {}  # dòng -> id các ca (đọc hết trong phiên, sau đó đối tượng ORM hết hạn)
        for c in cases:
            groups.setdefault(_case_brief(s, c, names, with_name=see_others), []).append(c.id)
        total, people = len(cases), len({c.requester_id for c in cases})
    scope = "trong phạm vi bạn xem" if see_others else "của bạn (vai trò của bạn chỉ xem được đơn của chính mình)"
    if not total:
        return ToolResult(f"Không có ca nghỉ nào {span} {scope}.")
    lines = [line + (f" ({len(ids)} đơn)" if len(ids) > 1 else "") for line, ids in groups.items()]
    shown = lines[:MAX_ABSENCE_LINES]
    more = f"\n- và {len(lines) - len(shown)} dòng khác" if len(lines) > len(shown) else ""
    head = f"Ca nghỉ {span} {scope}: {total} đơn của {people} người."
    refs = [f"case:{ids[0]}" for ids in groups.values()][:MAX_CASES]
    return ToolResult(head + "\n- " + "\n- ".join(shown) + more, card_refs=refs)


OVERVIEW_TOOLS: dict[str, DomainTool] = {
    t.name: t
    for t in (
        DomainTool(
            "cases_to_approve",
            "Đơn nghỉ đang chờ CHÍNH người hỏi duyệt; nếu vai trò của người hỏi không duyệt đơn thì cho biết ai duyệt và "
            "việc của vai trò đó (dùng cho 'đơn nào cần tôi duyệt')",
            NoArgs,
            cases_to_approve,
        ),
        DomainTool(
            "my_work_overview",
            "Việc trong một ngày theo vai trò người hỏi (day YYYY-MM-DD, trống = hôm nay): đơn của mình, tiết mình dạy "
            "thay, đơn chờ mình duyệt, tiết chưa có người dạy trong các ca mình điều phối, các ca nghỉ trong phạm vi "
            "mình xem (dùng cho 'có đơn nào hôm nay', 'việc của tôi hôm nay')",
            DayArgs,
            my_work_overview,
        ),
        DomainTool(
            "absences_in_range",
            "Ai nghỉ trong một tuần hoặc khoảng ngày, trong phạm vi người hỏi được xem (week: this | next | previous, tuần "
            "tính từ thứ 2 đến chủ nhật do code tính; hoặc date_from/date_to YYYY-MM-DD, tối đa 31 ngày). Dùng cho 'ai nghỉ "
            "tuần này', 'tuần sau những ai nghỉ', 'ai nghỉ từ 23/11 đến 27/11': gọi MỘT lần, không gọi my_work_overview "
            "từng ngày",
            RangeArgs,
            absences_in_range,
        ),
    )
}
