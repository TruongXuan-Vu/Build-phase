"""Luật "vai trò nào gọi được route nào", đọc từ ApprovalConfig (pack).

MỘT nơi duy nhất cho cả hai phía: route (`require_config_roles(...)` ở src/api) và card builder (src/services/cards.py)
dùng cùng các hàm này, nên nút trên thẻ không thể lệch với điều route thật cho phép. Engine (src/core/fsm.py,
period_fsm.py) còn kiểm thêm quyền chi tiết theo trạng thái (đúng người duyệt, ủy quyền hiệu lực, cùng tổ...).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from src.core.approval_config import ApprovalConfig

DEFAULT_DENIAL = "Vai trò không được phép thực hiện thao tác này"


def requester_roles(cfg: ApprovalConfig) -> tuple[str, ...]:
    """Ai tạo/sửa/gửi/hủy đơn."""
    return cfg.requester_roles


def requester_denied(cfg: ApprovalConfig) -> dict[str, str]:
    """Người duyệt (approver_role) xin nghỉ NGOÀI hệ thống."""
    return {
        cfg.approver_role: f"{cfg.role_label(cfg.approver_role)} xin nghỉ ngoài hệ thống, "
        "không tạo hay gửi đơn trong hệ thống"
    }


def coordinator_roles(cfg: ApprovalConfig) -> tuple[str, ...]:
    """Ai bố trí người thay, xử lý xin miễn, xếp dạy bù."""
    return cfg.coordinator_roles


def deciding_roles(cfg: ApprovalConfig) -> tuple[str, ...]:
    """Ai gọi được /decision: người duyệt, và vai trò được ủy quyền khi cho phép ủy quyền."""
    return cfg.deciding_roles


def decider_denied(cfg: ApprovalConfig) -> dict[str, str]:
    """Lý do riêng cho vai trò điều phối không duyệt đơn (vd tổ trưởng), lấy tên hiển thị từ pack."""
    who = " hoặc ".join(cfg.role_label(r) for r in cfg.deciding_roles)
    return {
        r: f"{cfg.role_label(r)} không duyệt đơn; chỉ {who} được duyệt"
        for r in cfg.coordinator_roles
        if r not in cfg.deciding_roles
    }


def approver_roles(cfg: ApprovalConfig) -> tuple[str, ...]:
    """Ai tạo và thu hồi ủy quyền."""
    return (cfg.approver_role,)


def role_denial(role: str, allowed: Iterable[str], denied: Mapping[str, str] | None = None) -> str | None:
    """Lý do `role` bị route từ chối (đúng thông điệp route trả), hoặc None nếu route cho qua."""
    if role in frozenset(allowed):
        return None
    return (denied or {}).get(role, DEFAULT_DENIAL)


# Quản trị dữ liệu trường (pack chưa có khóa riêng; cùng tên với EXTRA_VIEW_ALL_ROLES ở src/services/cases.py)
DATA_ADMIN_ROLES: tuple[str, ...] = ("admin",)
AUDIT_DENIAL = "Nhật ký toàn trường chỉ dành cho Ban Giám hiệu và quản trị"


def leadership_roles(cfg: ApprovalConfig) -> tuple[str, ...]:
    """Ban Giám hiệu: Hiệu trưởng (approver_role) và Phó hiệu trưởng (delegate_role); cùng quyền xem toàn trường."""
    return tuple(dict.fromkeys(r for r in (cfg.approver_role, cfg.delegate_role, *cfg.deciding_roles) if r))


def audit_roles(cfg: ApprovalConfig) -> tuple[str, ...]:
    """Ai xem và xuất Nhật ký toàn trường (chỉ đọc): Ban Giám hiệu và quản trị."""
    return (*leadership_roles(cfg), *DATA_ADMIN_ROLES)


def audit_denied(cfg: ApprovalConfig) -> dict[str, str]:
    """Mọi vai trò khác của pack nhận cùng một lý do."""
    allowed = set(audit_roles(cfg))
    others = (*cfg.requester_roles, *cfg.coordinator_roles, *cfg.substitute_roles, *(r for r, _ in cfg.role_labels))
    return {r: AUDIT_DENIAL for r in others if r not in allowed}


def data_admin_roles(_cfg: ApprovalConfig) -> tuple[str, ...]:
    """Ai soạn, áp dụng, hoàn tác, bỏ thay đổi dữ liệu trường sau khi nạp."""
    return DATA_ADMIN_ROLES


def data_viewer_roles(cfg: ApprovalConfig) -> tuple[str, ...]:
    """Ai xem danh sách thay đổi dữ liệu: quản trị và Ban Giám hiệu."""
    return audit_roles(cfg)
