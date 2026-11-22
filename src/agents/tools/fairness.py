"""Tool giải trình công bằng dạy thay (hướng A): CHỈ ĐỌC, mọi con số do code tính, LLM không tự tính.

- `my_substitute_summary`: số tiết dạy thay CỦA CHÍNH người hỏi từ đầu năm học (theo tháng) so với trung bình/trung vị của tổ
  và định mức (src/services/workload_stats.py). Hỏi số của người khác thì bị từ chối; số tổng hợp của tổ ẩn danh (tổ dưới
  `MIN_GROUP` người thì không công bố).
- `explain_assignment`: vì sao một tiết được bố trí cho người này. Gọi lại ĐÚNG engine xếp hạng (src/core/ranking.py qua
  src/services/suggestions.py) để nêu tiêu chí, số người bị loại và vì sao, vị trí trong danh sách; kèm lý do người điều phối
  đã ghi khi chọn lệch gợi ý và bản ghi nhật ký làm bằng chứng. Giáo viên chỉ giải trình được phân công của chính mình; người
  điều phối của ca (đúng quyền như nút bố trí) giải trình được cho một người thay cụ thể trong ca của mình.

Không tool nào ghi DB; phạm vi xem dùng đúng hàm của service (`list_cases`, `coordinator_authority`), nên Trợ lý không thấy gì hơn
người hỏi. Câu trả lời tiếng Việt, ngày dd/mm/yyyy, không in mã trạng thái.
"""

from __future__ import annotations

from datetime import date

from pydantic import Field
from sqlalchemy import select

from src.agents.tools.context import ToolContext
from src.agents.tools.domain import DomainTool, ToolResult, _Args
from src.core import clock, ranking
from src.core.errors import Forbidden
from src.core.fsm import coordinator_authority
from src.core.labels import fmt_date, fmt_time
from src.core.ranking import CRITERIA_LABELS
from src.db.models import Case, CasePeriod, SubstituteProposal, User
from src.services import cases as case_svc
from src.services import policy, substitutes, suggestions, workload_stats
from src.services.audit import list_audit
from src.services.timetable_import import fold

RANKING_CITE = "PACK-SUBSTITUTE-RANKING"
OTHERS_REFUSAL = (
    "Bạn chỉ xem được số tiết dạy thay của chính mình và số tổng hợp ẩn danh của tổ. Số của từng đồng nghiệp không được "
    "chia sẻ qua Trợ lý; người điều phối xem ở bảng thống kê dạy thay của tổ."
)
MAX_LISTED = 5


class SummaryArgs(_Args):
    teacher_name: str | None = Field(
        default=None,
        max_length=100,
        description="chỉ điền khi câu hỏi nhắc tên người khác (tool sẽ từ chối); bỏ trống = chính người hỏi",
    )


class ExplainArgs(_Args):
    case_id: str | None = Field(default=None, max_length=64, description="mã ca nghỉ; trống = tìm trong phân công")
    day: date | None = Field(default=None, description="ngày của tiết YYYY-MM-DD, nếu người hỏi nhắc")
    period: int | None = Field(default=None, ge=1, le=15, description="số tiết trong ngày, nếu người hỏi nhắc")
    teacher_name: str | None = Field(
        default=None,
        max_length=100,
        description="tên người thay cần giải trình (chỉ người điều phối của ca); bỏ trống = chính người hỏi",
    )


def _num(x: float) -> str:
    """Số kiểu Việt Nam: dấu phẩy thập phân, bỏ ".0"."""
    return str(int(x)) if float(x).is_integer() else f"{x:.1f}".replace(".", ",")


def _is_self(user_name: str, asked: str) -> bool:
    """Tên được hỏi là của chính người hỏi: mọi từ trong tên được hỏi đều nằm trong tên người hỏi (không dấu)."""
    want = set(fold(asked).split())
    return bool(want) and want <= set(fold(user_name).split())


def _citations(ctx: ToolContext, ids: tuple[str, ...]) -> list[dict]:
    out = []
    for i in ids:
        snippet = policy.by_id(ctx.pack, i)
        if snippet:
            out.append(policy.cite(ctx.pack, snippet))
    return out


# ---------- my_substitute_summary ----------


def my_substitute_summary(ctx: ToolContext, args: SummaryArgs) -> ToolResult:
    with ctx.read_only_session() as s:
        me = s.get(User, ctx.user.id)
        if args.teacher_name and (me is None or not _is_self(me.name, args.teacher_name)):
            return ToolResult(OTHERS_REFUSAL, ok=False)
        if me is None or not case_svc.is_substitute(me, ctx.cfg):
            return ToolResult(
                f"{ctx.cfg.role_label(ctx.user.role)} không được bố trí dạy thay nên không có số tiết dạy thay.", ok=False
            )
        sm = workload_stats.my_summary(s, ctx.user, ctx.cfg, ctx.pack)
    lines = [
        f"Từ đầu năm học ({fmt_date(sm.year_from)}) đến nay bạn có {sm.total} tiết dạy thay: {sm.done} tiết đã báo xong, "
        f"{sm.pending} tiết đang được bố trí.",
        "Theo tháng: " + "; ".join(f"tháng {m.month}/{m.year} {n} tiết" for m, n in sm.by_month) + ".",
    ]
    if sm.group_mean is not None and sm.group_median is not None:
        diff = sm.total - sm.group_median
        vs = "bằng trung vị" if diff == 0 else f"{'nhiều' if diff > 0 else 'ít'} hơn trung vị {_num(abs(diff))} tiết"
        lines.append(
            f"So với {sm.group_label} ({sm.group_size} người có thể dạy thay): trung bình {_num(sm.group_mean)} tiết, "
            f"trung vị {_num(sm.group_median)} tiết; bạn {vs}."
        )
    else:
        lines.append(
            f"{sm.group_label[0].upper()}{sm.group_label[1:]} có ít hơn {workload_stats.MIN_GROUP} người nên không công bố trung bình "
            "hay trung vị, để không lộ số của đồng nghiệp."
        )
    if sm.standard_per_year and sm.percent_of_year_standard is not None:
        lines.append(
            f"Định mức {sm.standard_per_week} tiết mỗi tuần, {sm.standard_per_year} tiết mỗi năm học; số tiết dạy thay của "
            f"bạn bằng {_num(sm.percent_of_year_standard)}% định mức năm. Định mức chỉ để thống kê, không dùng để loại "
            "người dạy thay."
        )
    lines.append("Số liệu tính từ các phân công trong hệ thống (đã xong và đang bố trí), không phải ước lượng.")
    return ToolResult("\n".join(lines), citations=_citations(ctx, (RANKING_CITE,)))


# ---------- explain_assignment ----------


def _where(p: CasePeriod) -> str:
    cls = f" lớp {p.class_id}" if p.class_id else ""
    subj = f" môn {p.subject}" if p.subject else ""
    return f"tiết {p.period}{cls}{subj} ngày {fmt_date(p.date)}" if p.period else f"ngày {fmt_date(p.date)} (cả ca)"


def _find_audit(s, case: Case, period: CasePeriod, prop: SubstituteProposal):
    """Dòng nhật ký bố trí MỚI NHẤT của đúng người này cho tiết này, và mục `periods` tương ứng."""
    for entry in reversed(list_audit(s, tenant_id=case.tenant_id, case_id=case.id)):
        if entry.action not in ("case.assign", "case.resolve_exemption") or not isinstance(entry.tool_result, dict):
            continue
        for item in entry.tool_result.get("periods", []):
            if item.get("period_id") == period.id and item.get("to") == "assigned" and item.get("teacher_id") == prop.teacher_id:
                return entry, item
    return None, None


def explain_assignment(ctx: ToolContext, args: ExplainArgs) -> ToolResult:
    me_ref = ctx.user
    coordinator = ctx.cfg.coordinator_scope(me_ref.role) is not None
    with ctx.read_only_session() as s:
        me = s.get(User, me_ref.id)
        asked_other = bool(args.teacher_name) and (me is None or not _is_self(me.name, args.teacher_name or ""))
        if asked_other and not coordinator:
            return ToolResult(
                "Bạn chỉ xem được lý do phân công của chính mình. Lý do phân công của người khác do người điều phối của "
                "ca giải trình.",
                ok=False,
            )
        visible = {c.id: c for c in case_svc.list_cases(s, me_ref, config=ctx.cfg)}
        q = (
            select(SubstituteProposal, CasePeriod)
            .join(CasePeriod, CasePeriod.id == SubstituteProposal.case_period_id)
            .where(
                SubstituteProposal.tenant_id == me_ref.tenant_id,
                SubstituteProposal.status.in_((*substitutes.ACTIVE_STATUSES, substitutes.DONE)),
                SubstituteProposal.case_id.in_(list(visible)) if visible else SubstituteProposal.case_id == "",
            )
            .order_by(CasePeriod.date, CasePeriod.period)
        )
        if args.case_id:
            q = q.where(SubstituteProposal.case_id == args.case_id)
        if args.day:
            q = q.where(CasePeriod.date == args.day)
        if args.period:
            q = q.where(CasePeriod.period == args.period)
        rows = list(s.execute(q).all())
        if asked_other:
            names = {u.id: u.name for u in s.scalars(select(User).where(User.id.in_({p.teacher_id for p, _ in rows} or {""})))}
            want = set(fold(args.teacher_name or "").split())
            rows = [(p, c) for p, c in rows if want <= set(fold(names.get(p.teacher_id, "")).split())]
            actor = case_svc._actor(s, me_ref, ctx.cfg)
            allowed = []
            for prop, period in rows:  # quyền đúng như nút bố trí: người điều phối của ca đó
                try:
                    coordinator_authority(case_svc._facts(s, visible[prop.case_id], ctx.cfg), actor, ctx.cfg)
                except Forbidden:
                    continue
                allowed.append((prop, period))
            if rows and not allowed:
                return ToolResult("Bạn không phải người điều phối của ca này nên không xem được lý do phân công.", ok=False)
            rows = allowed
        else:
            rows = [(p, c) for p, c in rows if p.teacher_id == me_ref.id]
        if not rows:
            return ToolResult(
                "Không tìm thấy phân công dạy thay nào khớp"
                + (" của người đó" if asked_other else " của bạn")
                + " trong phạm vi bạn được xem. Nêu thêm ngày hoặc tiết nếu có.",
                ok=False,
            )
        today = clock.today()
        upcoming = [r for r in rows if r[1].date >= today]
        prop, period = (upcoming or rows[-1:])[0]  # tiết sắp tới gần nhất; không còn thì tiết mới nhất
        others = len(rows) - 1
        case = visible[prop.case_id]
        case_id = case.id  # dùng sau khi đóng phiên
        teacher = s.get(User, prop.teacher_id)
        requester = s.get(User, case.requester_id)
        teacher_name = teacher.name if teacher else "người thay"
        subject = teacher_name if asked_other else "bạn"
        counted = prop.status in (*substitutes.ACTIVE_STATUSES, substitutes.DONE)
        replay = suggestions.replay_for_period(s, case, period, prop.teacher_id, counted, ctx.cfg, ctx.pack)
        entry, item = _find_audit(s, case, period, prop)
        suggested_id = (item or {}).get("suggested_teacher_id")
        suggested_makeup = bool((item or {}).get("suggested_makeup"))
        suggested = s.get(User, suggested_id) if suggested_id else None
        actor_user = s.get(User, entry.actor_id) if entry and entry.actor_id else None

        pos: int | None = None
        # Người dạy thay và người bố trí ở HAI dòng riêng, có nhãn rõ: gộp "Người được bố trí: X, do Y bố trí" thì LLM đọc
        # nhầm X là người bố trí (test tay MT-02). Người hỏi là chính người dạy thay thì gọi là "bạn", không lặp tên.
        if entry and actor_user:
            by = "bạn" if actor_user.id == me_ref.id else actor_user.name
            assigner = f"Người bố trí (người điều phối): {by}, lúc {fmt_time(entry.at)}."
        else:
            assigner = "Người bố trí: không có bản ghi nhật ký của lần bố trí này."
        lines = [
            f"Giải trình phân công: {_where(period)}, dạy thay cho {requester.name if requester else 'người xin nghỉ'}.",
            f"Người dạy thay: {subject}.",
            assigner,
        ]
        if replay is None:
            lines.append("Tiết này chưa có dữ liệu để xếp hạng lại (không có số tiết hoặc trường chưa cấu hình gợi ý).")
        else:
            if replay.criteria:
                steps = "; ".join(f"{i}) {CRITERIA_LABELS[c]}" for i, c in enumerate(replay.criteria, 1))
                lines.append(f"Tiêu chí của trường, theo thứ tự ưu tiên: {steps}. Trước đó, hệ thống loại người không đủ điều kiện.")
            else:
                lines.append("Trường chưa bật xếp hạng: hệ thống chỉ lọc điều kiện cứng, thứ tự các ứng viên chỉ để dễ đọc.")
            ids = [c.teacher.id for c in replay.ranked]
            if prop.teacher_id in ids:
                pos = ids.index(prop.teacher_id)
                choice = replay.ranked[pos]
                lines.append(f"Tiêu chí phù hợp với {subject}: " + "; ".join(choice.reasons) + ".")
                lines.append(
                    f"Khi tính lại theo dữ liệu hiện tại (không kể chính phân công này), {subject} đứng thứ {pos + 1} trong "
                    f"{len(ids)} người đủ điều kiện."
                )
            else:
                lines.append(
                    f"Khi tính lại, {subject} không nằm trong danh sách gợi ý của hệ thống cho tiết này (có thể do tiết được "
                    "xếp dạy bù theo gợi ý, hoặc người điều phối chọn tay)."
                )
            if replay.excluded:
                lines.append("Người bị loại và lý do: " + ranking.explain_excluded(replay.excluded) + ".")
        reason = prop.reason or (item or {}).get("reason")
        if suggested_id and suggested_id != prop.teacher_id:
            top = (suggested.name if suggested else "một người khác") if coordinator else "một người khác trong tổ"
            lines.append(
                f"Lúc bố trí, gợi ý đứng đầu của hệ thống là {top}; người điều phối chọn {subject}"
                + (f" và ghi lý do: {reason}" if reason else " nhưng chưa ghi lý do")
                + "."
            )
        elif suggested_makeup:
            lines.append(
                "Lúc bố trí, hệ thống đề xuất dạy bù vì không có giáo viên cùng môn trống tiết; người điều phối chọn "
                f"{subject}" + (f" và ghi lý do: {reason}" if reason else " nhưng chưa ghi lý do") + "."
            )
        elif reason:
            lines.append(f"Người điều phối ghi chú: {reason}.")
        elif pos == 0:
            lines.append(f"{subject.capitalize() if subject == 'bạn' else subject} là người đứng đầu gợi ý nên không cần lý do riêng.")
        elif pos is not None:
            lines.append("Hệ thống không có lý do ghi kèm lần bố trí này.")
        if others > 0:
            lines.append(f"Còn {others} phân công khác khớp; nêu ngày hoặc tiết để xem cụ thể.")
        cites = _citations(ctx, (RANKING_CITE,))
        has_audit = entry is not None
        if entry is not None:
            cites.append(
                {
                    "id": f"NHATKY-{entry.id}",
                    "source": "Nhật ký hệ thống (chỉ thêm, không sửa)",
                    "title": f"Bố trí dạy thay lúc {fmt_time(entry.at)}",
                    "text": (
                        f"{actor_user.name if actor_user else 'Hệ thống'} bố trí {teacher_name} dạy {_where(period)}"
                        + (f"; lý do: {reason}" if reason else "")
                    ),
                    "verified": True,
                    "url": None,
                }
            )
    lines.append(
        ("Giải trình dựa trên bản ghi nhật ký và " if has_audit else "Giải trình ")
        + "tính lại bằng đúng bộ gợi ý của trường từ dữ liệu hiện tại; không phải ý kiến của Trợ lý."
    )
    return ToolResult("\n".join(lines), card_refs=[f"case:{case_id}"], citations=cites)


FAIRNESS_TOOLS: dict[str, DomainTool] = {
    t.name: t
    for t in (
        DomainTool(
            "my_substitute_summary",
            "Số tiết dạy thay của CHÍNH người hỏi từ đầu năm học, theo tháng, so với trung bình/trung vị của tổ và định mức "
            "(teacher_name chỉ điền khi câu hỏi nhắc tên người khác: tool sẽ từ chối)",
            SummaryArgs,
            my_substitute_summary,
        ),
        DomainTool(
            "explain_assignment",
            "Giải trình vì sao một tiết dạy thay được bố trí cho người hỏi (hoặc cho một người thay, nếu người hỏi là người "
            "điều phối của ca): tiêu chí, người bị loại, lý do người điều phối ghi, bản ghi nhật ký. Tham số không bắt buộc: "
            "case_id, day (YYYY-MM-DD), period, teacher_name",
            ExplainArgs,
            explain_assignment,
        ),
    )
}
