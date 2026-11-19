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
