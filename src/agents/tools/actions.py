"""Tool CÓ TÁC DỤNG PHỤ của Trợ lý: việc báo cho người khác (gửi đơn), luôn qua xác nhận HITL.

Luật (docs/ui-v2.md: "Việc báo cho người khác thì trợ lý hỏi xác nhận ngay trong chat"):
- Tool ở đây nằm trong `RISKY_TOOL_NAMES`: node act KHÔNG chạy, mà gọi `DomainTool.ask` để soạn câu hỏi xác nhận rồi
  dừng ở `interrupt()` (node human_review). Chỉ khi người dùng trả lời "approve" (POST /chat/resume) tool mới chạy.
- Không đủ điều kiện (không có đơn nháp, nhiều đơn mà không nêu mã, vai trò không gửi đơn) thì KHÔNG hỏi, trả lý do.
- Câu hỏi chốt `case_id` + `version` lúc hỏi: đơn đổi giữa lúc hỏi và lúc đồng ý thì không gửi (VersionConflict),
  báo người dùng xem lại. Ghi đi qua đúng hàm service của nút "Gửi duyệt" (FSM, audit), không có đường ghi riêng.
"""

from __future__ import annotations

from pydantic import Field

from src.agents.tools.context import ToolContext
from src.agents.tools.domain import Confirmation, DomainTool, ToolResult, _Args, _leave_names
from src.core.errors import ApiError, NotFound
from src.core.fsm import EDITABLE_STATES
from src.core.labels import fmt_range
from src.db.models import Case, User
from src.services import cases as case_svc
from src.services import periods


def _approvers(ctx: ToolContext) -> str:
    """Người duyệt đơn này theo cấu hình của trường (nhãn vai trò trong pack), không gõ cứng. Người xin nghỉ là một
    người duyệt (vd phó hiệu trưởng) thì không tự duyệt đơn của mình."""
    roles = [r for r in ctx.cfg.deciding_roles if r != ctx.user.role] or list(ctx.cfg.deciding_roles)
    return " hoặc ".join(ctx.cfg.role_label(r) for r in roles)


def _coordinators(ctx: ToolContext, session, case: Case) -> str:
    """Ai phân công dạy thay cho đơn này, cùng luật với quyền điều phối (fsm._coordinator_authority): tổ trưởng cùng tổ
    (khác người xin nghỉ); tổ không có tổ trưởng khác, hoặc người xin nghỉ là Ban Giám hiệu, thì Ban Giám hiệu điều phối
    dự phòng (leadership_backup_only). Nhãn vai trò lấy từ pack, không gõ cứng."""
    cfg = ctx.cfg
    dept = [r for r in cfg.coordinator_roles if cfg.coordinator_scope(r) == "department"]
    tenant = [r for r in cfg.coordinator_roles if cfg.coordinator_scope(r) == "tenant"]
    requester = session.get(User, case.requester_id)
    if dept and case_svc.department_head_available(session, case, requester, cfg):
        roles = dept
    elif cfg.leadership_backup_only:
        roles = tenant
    else:  # không dự phòng: tổ trưởng cùng tổ (nếu có) và Ban Giám hiệu đều điều phối được
        roles = (dept if requester is not None and requester.department else []) + tenant
    return " hoặc ".join(cfg.role_label(r) for r in roles) or "Người điều phối"


def _action_label(ctx: ToolContext) -> str:
    """Nhãn nút đồng ý: cùng nguồn người duyệt với câu hỏi xác nhận."""
    return f"Gửi đơn tới {_approvers(ctx)}"


class SubmitArgs(_Args):
    case_id: str | None = Field(default=None, max_length=64, description="mã đơn nháp; trống = đơn nháp duy nhất")
    version: int | None = Field(default=None, ge=1, description="do hệ thống điền khi hỏi xác nhận; không tự đặt")


def _submittable(ctx: ToolContext, session, case_id: str | None) -> Case | ToolResult:
    if ctx.user.role not in ctx.cfg.requester_roles:
        return ToolResult(f"{ctx.cfg.role_label(ctx.user.role)} không gửi đơn nghỉ trong hệ thống.", ok=False)
    if case_id:
        try:
            case = case_svc.get_case(session, ctx.user, case_id, ctx.cfg)
        except NotFound:
            return ToolResult("Không tìm thấy đơn này trong các đơn của bạn.", ok=False)
        if case.requester_id != ctx.user.id:
            return ToolResult("Chỉ người xin nghỉ được gửi đơn của mình.", ok=False)
        if case.state not in EDITABLE_STATES:
            return ToolResult("Đơn này đã gửi rồi (hoặc đã kết thúc), không cần gửi lại.", ok=False)
        return case
    drafts = [
        c for c in case_svc.list_cases(session, ctx.user, config=ctx.cfg)
        if c.requester_id == ctx.user.id and c.state in EDITABLE_STATES
    ]  # fmt: skip
    if not drafts:
        return ToolResult('Bạn chưa có đơn nháp nào để gửi. Hãy soạn đơn trước (ví dụ "xin nghỉ ốm ngày mai").', ok=False)
    if len(drafts) > 1:
        names = _leave_names(ctx)
        lines = "\n".join(f"- {names.get(c.leave_type, c.leave_type)} {fmt_range(c.date_from, c.date_to)} (mã {c.id})" for c in drafts)
        return ToolResult(f"Bạn có {len(drafts)} đơn nháp; hãy nói rõ gửi đơn nào:\n{lines}", ok=False)
    return drafts[0]


def _describe(ctx: ToolContext, session, case: Case) -> str:
    name = _leave_names(ctx).get(case.leave_type, case.leave_type)
    n = sum(1 for p in periods.list_periods(session, case) if p.period is not None)
    count = f" ({n} tiết)" if n else ""
    return f"đơn {name.lower()} {fmt_range(case.date_from, case.date_to)}{count}"


def confirm_submit(ctx: ToolContext, args: SubmitArgs) -> Confirmation | ToolResult:
    with ctx.read_only_session() as s:
        case = _submittable(ctx, s, args.case_id)
        if isinstance(case, ToolResult):
            return case
        what = _describe(ctx, s, case)
        # Gửi đơn sinh các tiết (cases._transition -> generate_for_case) để người điều phối chuẩn bị phân công trước
        # duyệt; phân công chỉ có hiệu lực khi đơn được duyệt
        question = (
            f"Gửi {what} tới {_approvers(ctx)}? {_coordinators(ctx, s, case)} sẽ chuẩn bị phân công dạy thay trong lúc "
            "chờ duyệt; bạn vẫn rút được khi chưa duyệt."
        )
        return Confirmation(question, {"case_id": case.id, "version": case.version}, action=_action_label(ctx))


def submit_my_leave(ctx: ToolContext, args: SubmitArgs) -> ToolResult:
    """Chạy SAU khi người dùng đồng ý (human_review). Phiên ghi riêng, commit tại đây."""
    if not args.case_id or args.version is None:
        return ToolResult("Thiếu đơn đã xác nhận; chưa gửi gì.", ok=False)
    session = ctx.session_factory()
    try:
        case = _submittable(ctx, session, args.case_id)
        if isinstance(case, ToolResult):
            return case
        what = _describe(ctx, session, case)
        try:
            case = case_svc.submit(session, ctx.user, case.id, args.version, ctx.cfg)
        except ApiError as exc:  # đổi version, sai trạng thái...: không gửi, nói rõ
            session.rollback()
            return ToolResult(f"Chưa gửi được: {exc.message}. Hãy xem lại đơn rồi thử lại.", ok=False)
        session.commit()
        return ToolResult(
            f"Đơn đã được gửi: {what} đang chờ {_approvers(ctx)} duyệt.", card_refs=[f"case:{case.id}"]
        )
    finally:
        session.close()


ACTION_TOOLS: dict[str, DomainTool] = {
    "submit_my_leave": DomainTool(
        "submit_my_leave",
        "Gửi đơn nháp của chính người hỏi tới người duyệt (case_id không bắt buộc nếu chỉ có một đơn nháp). Hệ thống "
        "tự hỏi người dùng xác nhận trước khi gửi",
        SubmitArgs,
        submit_my_leave,
        read_only=False,
        confirm=confirm_submit,
    )
}
