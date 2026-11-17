"""Cấu hình duyệt (đầu vào của engine chuyển trạng thái) — Quy trình v2.

Hình dạng khớp khối `approval` trong docs/pack-schema.md. Duyệt MỘT bước: người duyệt là hiệu trưởng
(`approver_role`, mọi cơ sở) hoặc thành viên BGH (`delegate_role`) được hiệu trưởng ủy quyền cho cơ sở của đơn.
Định tuyến theo CƠ SỞ của người tạo đơn, không theo số ngày hay loại nghỉ; nghỉ đột xuất (`urgent`) chỉ là cờ
ưu tiên, không đổi luồng. Tên vai trò là chuỗi lấy từ cấu hình, không viết cứng trong engine.

Giá trị mẫu CHƯA chốt: Quy trình v2 là ý kiến của thành viên nhóm, chưa kiểm chứng với trường.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

# Pack mẫu (giống docs/pack-schema.md). Pack loader thật sẽ thay nguồn này sau.
DEFAULT_PACK: dict[str, Any] = {
    "pack_id": "truong_thcs",
    "version": 1,
    "approval": {
        "approver_role": "principal",  # duyệt đơn của mọi cơ sở trong tenant
        "allow_delegation": True,
        "delegate_role": "bgh",  # được ủy quyền duyệt theo cơ sở; đơn của chính vai trò này chỉ approver_role duyệt
        "route_by": "campus",
        "requester_roles": [
            "teacher",
            "dept_head",
            "bgh",
        ],  # ai tạo/gửi đơn được (approver_role xin nghỉ ngoài hệ thống)
        "coordinator_roles": ["dept_head", "principal", "bgh"],  # bố trí người thay, xử lý xin miễn, xếp dạy bù
        "substitute_roles": ["teacher", "dept_head"],  # ai được bố trí dạy thay
        "urgent": {"notify_priority": "high"},  # chỉ ưu tiên thông báo, không đổi luồng
    },
}

_LEGACY_KEYS = {
    "levels": "Quy trình v2 chỉ có MỘT bước duyệt (approver_role), không còn approval.levels",
    "assigner_role": "thay bằng approval.coordinator_roles",
    "substitute_role": "thay bằng approval.substitute_roles",
}


@dataclass(frozen=True)
class ApprovalConfig:
    approver_role: str = "principal"
    allow_delegation: bool = True
    delegate_role: str = "bgh"
    route_by: str = "campus"
    requester_roles: tuple[str, ...] = ("teacher", "dept_head", "bgh")
    coordinator_roles: tuple[str, ...] = ("dept_head", "principal", "bgh")
    substitute_roles: tuple[str, ...] = ("teacher", "dept_head")
    pack_version: int = 1

    def coordinator_scope(self, role: str) -> str | None:
        """Phạm vi của vai trò bố trí/xử lý xin miễn: "tenant" (hiệu trưởng), "delegation" (BGH, theo cơ sở được
        ủy quyền) hoặc "department" (các vai trò còn lại, như tổ trưởng: cùng tổ với người xin nghỉ)."""
        if role not in self.coordinator_roles:
            return None
        if role == self.approver_role:
            return "tenant"
        if self.allow_delegation and role == self.delegate_role:
            return "delegation"
        return "department"


def _role_list(approval: Mapping[str, Any], key: str, default: tuple[str, ...]) -> tuple[str, ...]:
    raw = approval.get(key, list(default))
    if not isinstance(raw, (list, tuple)) or not raw or not all(isinstance(r, str) and r for r in raw):
        raise ValueError(f"approval.{key} phải là danh sách tên vai trò (chuỗi không rỗng), không được rỗng")
    return tuple(dict.fromkeys(raw))


def from_pack(pack: Mapping[str, Any]) -> ApprovalConfig:
    """Đọc và kiểm tra khối `approval`; cấu hình sai thì ném ValueError nêu rõ lý do."""
    approval = pack.get("approval")
    if not isinstance(approval, Mapping):
        raise ValueError("approval là bắt buộc")
    for key, why in _LEGACY_KEYS.items():
        if key in approval:
            raise ValueError(f"approval.{key} không còn dùng: {why}")

    approver = approval.get("approver_role")
    if not isinstance(approver, str) or not approver:
        raise ValueError("approval.approver_role là bắt buộc (chuỗi không rỗng)")
    allow = approval.get("allow_delegation", True)
    if not isinstance(allow, bool):
        raise ValueError("approval.allow_delegation phải là true hoặc false")
    delegate = approval.get("delegate_role", "bgh")
    if allow and (not isinstance(delegate, str) or not delegate):
        raise ValueError("approval.delegate_role là bắt buộc khi allow_delegation")
    if allow and delegate == approver:
        raise ValueError("approval.delegate_role phải khác approver_role")
    route_by = approval.get("route_by", "campus")
    if route_by != "campus":
        raise ValueError(f"approval.route_by chỉ hỗ trợ 'campus', nhận {route_by!r}")

    return ApprovalConfig(
        approver_role=approver,
        allow_delegation=allow,
        delegate_role=delegate if isinstance(delegate, str) else "",
        route_by=route_by,
        requester_roles=_role_list(approval, "requester_roles", ApprovalConfig.requester_roles),
        coordinator_roles=_role_list(approval, "coordinator_roles", ApprovalConfig.coordinator_roles),
        substitute_roles=_role_list(approval, "substitute_roles", ApprovalConfig.substitute_roles),
        pack_version=int(pack.get("version", 1)),
    )


@lru_cache
def get_approval_config() -> ApprovalConfig:
    """Cấu hình đang dùng. Hiện là pack mẫu; dùng như dependency để test/pack loader thay thế được."""
    return from_pack(DEFAULT_PACK)
