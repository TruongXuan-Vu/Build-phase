from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from src.packs import get_pack

_LEGACY_KEYS = {
    "levels": "Quy trình v2 chỉ có MỘT bước duyệt (approver_role), không còn approval.levels",
    "assigner_role": "thay bằng approval.coordinator_roles",
    "substitute_role": "thay bằng approval.substitute_roles",
    "allow_delegation": "đã bỏ ủy quyền duyệt; hiệu trưởng và co_approver_role cùng duyệt trực tiếp",
    "delegate_role": "thay bằng approval.co_approver_role (cùng quyền duyệt, không cần ủy quyền)",
    "route_by": "chỉ một cơ sở, không còn định tuyến theo cơ sở",
}


@dataclass(frozen=True)
class ApprovalConfig:
    approver_role: str = "principal"
    co_approver_role: str = "bgh"
    requester_roles: tuple[str, ...] = ("teacher", "dept_head", "bgh")
    coordinator_roles: tuple[str, ...] = ("dept_head", "principal", "bgh")
    substitute_roles: tuple[str, ...] = ("teacher", "dept_head")
    pack_version: int = 1
    max_exemption_requests: int | None = 1
    role_labels: tuple[tuple[str, str], ...] = ()
    leadership_backup_only: bool = True
    substitute_same_campus: bool = False

    def role_label(self, role: str) -> str:
        return dict(self.role_labels).get(role, role)

    def coordinator_scope(self, role: str) -> str | None:
        if role not in self.coordinator_roles:
            return None
        if role in self.deciding_roles:
            return "tenant"
        return "department"

    @property
    def deciding_roles(self) -> tuple[str, ...]:
        if self.co_approver_role:
            return (self.approver_role, self.co_approver_role)
        return (self.approver_role,)


def _role_list(approval: Mapping[str, Any], key: str, *, required: bool) -> tuple[str, ...]:
    raw = approval.get(key)
    if raw is None:
        if required:
            raise ValueError(f"approval.{key} là bắt buộc (danh sách tên vai trò), pack này không khai báo")
        return ()
    if not required and isinstance(raw, (list, tuple)) and not raw:
        return ()
    if not isinstance(raw, (list, tuple)) or not raw or not all(isinstance(r, str) and r for r in raw):
        raise ValueError(f"approval.{key} phải là danh sách tên vai trò (chuỗi không rỗng), không được rỗng")
    return tuple(dict.fromkeys(raw))


def _max_exemption_requests(substitute: Mapping[str, Any]) -> int | None:
    if "max_exemption_requests" not in substitute:
        return ApprovalConfig.max_exemption_requests
    value = substitute["max_exemption_requests"]
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError("substitute.max_exemption_requests phải là số nguyên >= 1 hoặc null (không giới hạn)")
    return value


def _same_campus(substitute: Mapping[str, Any]) -> bool:
    from src.packs.models import HardConstraints

    return HardConstraints.model_validate(substitute.get("hard_constraints") or {}).same_campus


def _backup_only(approval: Mapping[str, Any]) -> bool:
    value = approval.get("leadership_backup_only", False)
    if not isinstance(value, bool):
        raise ValueError("approval.leadership_backup_only phải là true hoặc false")
    return value


def _role_labels(pack: Mapping[str, Any]) -> tuple[tuple[str, str], ...]:
    roles = pack.get("roles")
    if not isinstance(roles, Mapping):
        return ()
    return tuple((k, v) for k, v in roles.items() if isinstance(k, str) and isinstance(v, str))


def from_pack(pack: Mapping[str, Any]) -> ApprovalConfig:
    approval = pack.get("approval")
    if not isinstance(approval, Mapping):
        raise ValueError("approval là bắt buộc")
    for key, why in _LEGACY_KEYS.items():
        if key in approval:
            raise ValueError(f"approval.{key} không còn dùng: {why}")

    approver = approval.get("approver_role")
    if not isinstance(approver, str) or not approver:
        raise ValueError("approval.approver_role là bắt buộc (chuỗi không rỗng)")
    co_approver = approval.get("co_approver_role") or ""
    if not isinstance(co_approver, str):
        raise ValueError("approval.co_approver_role phải là chuỗi tên vai trò")
    if co_approver == approver:
        raise ValueError("approval.co_approver_role phải khác approver_role")

    substitute = pack.get("substitute")
    if substitute is not None and not isinstance(substitute, Mapping):
        raise ValueError("substitute phải là một bảng khóa-giá trị")
    has_substitute = substitute is not None
    requester_roles = _role_list(approval, "requester_roles", required=True)
    coordinator_roles = _role_list(approval, "coordinator_roles", required=has_substitute)
    substitute_roles = _role_list(approval, "substitute_roles", required=has_substitute)
    if not has_substitute and (coordinator_roles or substitute_roles):
        raise ValueError("approval.coordinator_roles/substitute_roles chỉ dùng được khi pack có khối substitute")

    return ApprovalConfig(
        approver_role=approver,
        co_approver_role=co_approver,
        requester_roles=requester_roles,
        coordinator_roles=coordinator_roles,
        substitute_roles=substitute_roles,
        pack_version=int(pack.get("version", 1)),
        max_exemption_requests=_max_exemption_requests(substitute) if substitute is not None else 1,
        role_labels=_role_labels(pack),
        leadership_backup_only=_backup_only(approval),
        substitute_same_campus=_same_campus(substitute) if substitute is not None else False,
    )


def get_approval_config() -> ApprovalConfig:
    return from_pack(get_pack().model_dump())
