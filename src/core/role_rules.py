from __future__ import annotations

from collections.abc import Iterable, Mapping

from src.core.approval_config import ApprovalConfig

DEFAULT_DENIAL = "Vai trò không được phép thực hiện thao tác này"


def requester_roles(cfg: ApprovalConfig) -> tuple[str, ...]:
    return cfg.requester_roles


def requester_denied(cfg: ApprovalConfig) -> dict[str, str]:
    return {
        cfg.approver_role: f"{cfg.role_label(cfg.approver_role)} xin nghỉ ngoài hệ thống, "
        "không tạo hay gửi đơn trong hệ thống"
    }


def coordinator_roles(cfg: ApprovalConfig) -> tuple[str, ...]:
    return cfg.coordinator_roles


def deciding_roles(cfg: ApprovalConfig) -> tuple[str, ...]:
    return cfg.deciding_roles


def decider_denied(cfg: ApprovalConfig) -> dict[str, str]:
    who = " hoặc ".join(cfg.role_label(r) for r in cfg.deciding_roles)
    return {
        r: f"{cfg.role_label(r)} không duyệt đơn; chỉ {who} được duyệt"
        for r in cfg.coordinator_roles
        if r not in cfg.deciding_roles
    }


def role_denial(role: str, allowed: Iterable[str], denied: Mapping[str, str] | None = None) -> str | None:
    if role in frozenset(allowed):
        return None
    return (denied or {}).get(role, DEFAULT_DENIAL)


DATA_ADMIN_ROLES: tuple[str, ...] = ("admin",)
AUDIT_DENIAL = "Nhật ký toàn trường chỉ dành cho Ban Giám hiệu và quản trị"


def leadership_roles(cfg: ApprovalConfig) -> tuple[str, ...]:
    return tuple(dict.fromkeys(r for r in (cfg.approver_role, cfg.co_approver_role, *cfg.deciding_roles) if r))


def audit_roles(cfg: ApprovalConfig) -> tuple[str, ...]:
    return (*leadership_roles(cfg), *DATA_ADMIN_ROLES)


def audit_denied(cfg: ApprovalConfig) -> dict[str, str]:
    allowed = set(audit_roles(cfg))
    others = (*cfg.requester_roles, *cfg.coordinator_roles, *cfg.substitute_roles, *(r for r, _ in cfg.role_labels))
    return {r: AUDIT_DENIAL for r in others if r not in allowed}


def data_admin_roles(_cfg: ApprovalConfig) -> tuple[str, ...]:
    return DATA_ADMIN_ROLES


def data_viewer_roles(cfg: ApprovalConfig) -> tuple[str, ...]:
    return audit_roles(cfg)
