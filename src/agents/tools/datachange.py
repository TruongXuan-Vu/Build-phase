"""Tool của Trợ lý cho quản trị (nhóm datachange): soạn XEM TRƯỚC một thay đổi dữ liệu trường từ câu nói. CHỈ ĐỌC.

Tool đọc câu nói ("Từ 14/12, Toán lớp 6A chuyển cho <tên>"), kiểm tra trùng giờ và định mức trên phiên DB chỉ đọc, rồi
trả các dòng Trước/Sau. Tool KHÔNG lưu: bản đề xuất được lưu bằng POST /data-changes {"text": câu nói} (cùng parser, cùng
kiểm tra), và chỉ áp dụng khi quản trị bấm "Áp dụng" (POST /data-changes/{id}/apply).
"""

from __future__ import annotations

from pydantic import Field

from src.agents.tools.context import ToolContext
from src.agents.tools.domain import DomainTool, ToolResult, _Args
from src.core import role_rules
from src.core.errors import ValidationFailed
from src.services import datachange as svc


class ChangeArgs(_Args):
    text: str = Field(
        min_length=1, max_length=500, description='câu nói của quản trị, vd "Từ 14/12, Toán lớp 6A chuyển cho Lan"'
    )


def propose_data_change(ctx: ToolContext, args: ChangeArgs) -> ToolResult:
    if ctx.user.role not in role_rules.data_admin_roles(ctx.cfg):
        return ToolResult("Chỉ quản trị dữ liệu mới sửa được phân công và thời khóa biểu của trường.", ok=False)
    with ctx.read_only_session() as s:
        try:
            params, _ = svc.normalize(s, ctx.user, {"text": args.text})
            pv = svc.preview(s, ctx.user, ctx.pack, params)
        except ValidationFailed as exc:
            return ToolResult(exc.message, ok=False)
    lines = [f"Trước: {d['before']}\nSau: {d['after']}" for d in pv.diff]
    checks = [f"Không áp dụng được: {p}" for p in pv.problems] + [f"Lưu ý: {w}" for w in pv.warnings]
    if not pv.problems and not pv.clashes:
        checks.insert(0, "Không trùng giờ với lịch hiện có")
    tail = (
        "Bản xem trước, CHƯA lưu. Mở trang Sửa dữ liệu để lưu đề xuất và bấm Áp dụng; hoàn tác được tới trước ngày hiệu lực."
        if pv.can_apply
        else "Bản xem trước, CHƯA lưu. Cần sửa lại thay đổi trước khi áp dụng."
    )
    return ToolResult("\n".join([*lines, *(f"- {c}" for c in checks), tail]), ok=pv.can_apply)


DATACHANGE_TOOLS: dict[str, DomainTool] = {
    "propose_data_change": DomainTool(
        "propose_data_change",
        "Quản trị: xem trước một thay đổi dữ liệu trường từ câu nói (đổi giáo viên dạy một lớp-môn từ một ngày), có kiểm "
        "tra trùng giờ và định mức tiết/tuần; chỉ xem trước, không lưu, không áp dụng",
        ChangeArgs,
        propose_data_change,
    )
}
