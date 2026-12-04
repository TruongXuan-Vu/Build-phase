from __future__ import annotations

from datetime import UTC, date, datetime

from src.core.clock import VN_TZ
from src.models.cards import Tone

CASE_STATE_LABELS: dict[str, str] = {
    "draft": "Nháp",
    "submitted": "Đã gửi",
    "changes_requested": "Cần sửa",
    "awaiting_approval": "Chờ duyệt",
    "returned": "Đang được bố trí lại",
    "awaiting_substitute": "Chờ bố trí",
    "substitute_assigned": "Đã bố trí",
    "exemption_requested": "Có xin miễn chờ xử lý",
    "makeup_pending": "Chờ dạy bù",
    "completed": "Hoàn tất",
    "rejected": "Bị từ chối",
    "cancelled": "Đã hủy",
}

CASE_STATE_TONES: dict[str, Tone] = {
    "draft": "neutral",
    "submitted": "info",
    "changes_requested": "warning",
    "awaiting_approval": "info",
    "returned": "warning",
    "awaiting_substitute": "info",
    "substitute_assigned": "success",
    "exemption_requested": "warning",
    "makeup_pending": "warning",
    "completed": "success",
    "rejected": "danger",
    "cancelled": "neutral",
}

PERIOD_STATUS_LABELS: dict[str, str] = {
    "open": "Chưa có người",
    "assigned": "Đã bố trí",
    "exemption_requested": "Xin miễn",
    "makeup": "Dạy bù",
    "done": "Đã xong",
}

DRAFT_FIELD_LABELS: dict[str, str] = {
    "leave_type": "loại nghỉ",
    "date_from": "ngày bắt đầu",
    "date_to": "ngày kết thúc",
    "reason": "lý do",
}

AUDIT_ACTION_LABELS: dict[str, str] = {
    "case.create": "Tạo đơn",
    "case.update": "Sửa đơn",
    "case.submit": "Gửi duyệt",
    "case.approve": "Duyệt đơn",
    "case.reject": "Từ chối đơn",
    "case.request_changes": "Yêu cầu sửa đơn",
    "case.return": "Trả lại cho tổ trưởng",
    "case.resubmit": "Gửi lại gói",
    "case.cancel": "Rút đơn",
    "case.request_cancel": "Xin hủy nghỉ",
    "case.approve_cancel": "Đồng ý hủy nghỉ",
    "case.deny_cancel": "Không đồng ý hủy nghỉ",
    "case.assign": "Bố trí người thay",
    "case.plan": "Chọn người dự kiến dạy thay",
    "case.report_done": "Báo đã dạy xong",
    "case.request_exemption": "Xin miễn dạy thay",
    "case.resolve_exemption": "Xử lý xin miễn",
    "case.schedule_makeup": "Xếp dạy bù",
    "cover.confirm": "Xác nhận phân công dạy thay",
    "cover.decline": "Từ chối phân công dạy thay",
    "cover.no_show": "Báo người dạy thay vắng",
    "cover.on_leave": "Xếp lại tiết vì người dạy được duyệt nghỉ",
    "case.auto_done": "Tự ghi đã dạy",
    "case.makeup_slot": "Hẹn giờ dạy bù",
    "delegation.create": "Ủy quyền duyệt",
    "delegation.revoke": "Thu hồi ủy quyền",
    "handover.save": "Lưu ghi chú bàn giao",
    "datachange.propose": "Soạn thay đổi dữ liệu",
    "datachange.apply": "Sửa dữ liệu qua trợ lý",
    "datachange.revert": "Hoàn tác thay đổi dữ liệu",
    "datachange.discard": "Bỏ thay đổi dữ liệu",
    "account.change_password": "Đổi mật khẩu",
    "account.reset_password": "Cấp lại mật khẩu",
}


def audit_action_label(action: str) -> str:
    return AUDIT_ACTION_LABELS.get(action, "Thao tác khác")


DECISION_LABELS: dict[str, str] = {
    "approve": "duyệt",
    "reject": "từ chối",
    "request_changes": "yêu cầu sửa",
    "return": "trả lại cho tổ trưởng",
    "approve_cancel": "đồng ý hủy nghỉ",
    "deny_cancel": "không đồng ý hủy nghỉ",
}

_WEEKDAYS = ["Thứ hai", "Thứ ba", "Thứ tư", "Thứ năm", "Thứ sáu", "Thứ bảy", "Chủ nhật"]


def case_state_label(state: str) -> str:
    return CASE_STATE_LABELS.get(state, "Đang xử lý")


def period_status_label(status: str) -> str:
    return PERIOD_STATUS_LABELS.get(status, "Đang xử lý")


def fmt_date(d: date) -> str:
    return f"{d.day:02d}/{d.month:02d}/{d.year}"


def fmt_day_month(d: date) -> str:
    return f"{d.day:02d}/{d.month:02d}"


def fmt_range(date_from: date, date_to: date) -> str:
    if date_from == date_to:
        return fmt_day_month(date_from)
    return f"{fmt_day_month(date_from)} – {fmt_day_month(date_to)}"


def weekday_label(d: date) -> str:
    return _WEEKDAYS[d.weekday()]


def to_vn(at: datetime) -> datetime:
    """Giờ Việt Nam; datetime không có múi giờ (SQLite) coi là UTC."""
    if at.tzinfo is None:
        at = at.replace(tzinfo=UTC)
    return at.astimezone(VN_TZ)


def fmt_time(at: datetime) -> str:
    vn = to_vn(at)
    return f"{vn.hour:02d}:{vn.minute:02d} {vn.day:02d}/{vn.month:02d}"
