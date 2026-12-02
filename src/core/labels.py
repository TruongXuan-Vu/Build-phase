"""Nhãn tiếng Việt cho người dùng: trạng thái ca/tiết và cụm từ trên dấu "ai làm gì lúc nào".

Quy tắc hiển thị (docs/card-schema.md): không bao giờ đưa mã trạng thái hay tên công cụ kỹ thuật ra giao diện; mọi nhãn ở
đây là tiếng Việt. Mã chỉ dùng để chọn màu/biểu tượng. Bảng này khớp bảng nhãn ở docs/ui-flow.md mục 3.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from src.core.clock import VN_TZ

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

# Tông màu của huy hiệu theo trạng thái ca
CASE_STATE_TONES: dict[str, str] = {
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

# Nhãn của dòng nhật ký (AuditLog.action) cho màn Nhật ký; mã lạ thì hiện "Thao tác khác"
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
    "case.report_done": "Báo đã dạy xong",
    "case.request_exemption": "Xin miễn dạy thay",
    "case.resolve_exemption": "Xử lý xin miễn",
    "case.schedule_makeup": "Xếp dạy bù",
    # nhóm cover: phân công có xác nhận / từ chối, việc tự ghi theo giờ chuông
    "cover.confirm": "Xác nhận phân công dạy thay",
    "cover.decline": "Từ chối phân công dạy thay",
    "cover.no_show": "Báo người dạy thay vắng",
    "case.auto_done": "Tự ghi đã dạy",
    "case.makeup_slot": "Hẹn giờ dạy bù",
    # Dòng nhật ký cũ (trước khi bỏ ủy quyền duyệt 02/12/2026) vẫn hiện đúng nhãn
    "delegation.create": "Ủy quyền duyệt",
    "delegation.revoke": "Thu hồi ủy quyền",
    # nhóm datachange: sửa dữ liệu trường sau khi nạp
    "datachange.propose": "Soạn thay đổi dữ liệu",
    "datachange.apply": "Sửa dữ liệu qua trợ lý",
    "datachange.revert": "Hoàn tác thay đổi dữ liệu",
    "datachange.discard": "Bỏ thay đổi dữ liệu",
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
    """dd/mm/yyyy (người Việt đọc ngày trước tháng)."""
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
    """"08:05 18/11" theo giờ Việt Nam."""
    vn = to_vn(at)
    return f"{vn.hour:02d}:{vn.minute:02d} {vn.day:02d}/{vn.month:02d}"
