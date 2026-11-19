"""Cấu hình duyệt (đầu vào của engine chuyển trạng thái) — Quy trình v2.

Nguồn duy nhất là domain pack YAML (src/packs, chọn bằng PACK_PATH; mặc định packs/truong-thcs.yaml):
`get_approval_config()` dựng từ `get_pack()`. Hình dạng khớp khối `approval` trong docs/pack-schema.md. Duyệt MỘT bước:
người duyệt là hiệu trưởng (`approver_role`, mọi cơ sở) hoặc thành viên BGH (`delegate_role`) được hiệu trưởng ủy quyền
cho cơ sở của đơn. Định tuyến theo CƠ SỞ của người tạo đơn, không theo số ngày hay loại nghỉ; nghỉ đột xuất (`urgent`)
chỉ là cờ ưu tiên, không đổi luồng. Tên vai trò là chuỗi lấy từ cấu hình, không viết cứng trong engine hay route.

Giá trị mẫu CHƯA chốt: Quy trình v2 là ý kiến của thành viên nhóm, chưa kiểm chứng với trường.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from src.packs import get_pack

_LEGACY_KEYS = {
    "levels": "Quy trình v2 chỉ có MỘT bước duyệt (approver_role), không còn approval.levels",
    "assigner_role": "thay bằng approval.coordinator_roles",
    "substitute_role": "thay bằng approval.substitute_roles",
}


@dataclass(frozen=True)
class ApprovalConfig:
    """Cấu hình duyệt đã kiểm tra, đọc từ pack.

    Các giá trị mặc định bên dưới (tên vai trò của pack Trường THCS mẫu) CHỈ để test dựng tay `ApprovalConfig(...)`
    cho gọn. Đường nạp từ pack (`from_pack`, `get_approval_config`) không dùng chúng: pack thiếu khóa vai trò thì báo
    lỗi ngay lúc nạp, không âm thầm lấy vai trò của trường.
    """

    approver_role: str = "principal"
    allow_delegation: bool = True
    delegate_role: str = "bgh"
    route_by: str = "campus"
    requester_roles: tuple[str, ...] = ("teacher", "dept_head", "bgh")
    coordinator_roles: tuple[str, ...] = ("dept_head", "principal", "bgh")
    substitute_roles: tuple[str, ...] = ("teacher", "dept_head")
    pack_version: int = 1
    # Số lần tối đa MỘT người thay được xin miễn trong MỘT ca (đếm theo yêu cầu xin miễn, không theo tiết); None = không
    # giới hạn. Chờ phỏng vấn (PRD #10); mặc định 1 như packs/truong-thcs.yaml `substitute.max_exemption_requests`.
    max_exemption_requests: int | None = 1
    # Tên hiển thị của vai trò, cặp (vai trò, tên) lấy từ khối `roles` của pack; dùng trong thông điệp từ chối.
    role_labels: tuple[tuple[str, str], ...] = ()
    # Đã xác nhận với trường 18/11: hiệu trưởng/BGH chỉ điều phối dự phòng (tổ không có tổ trưởng, hoặc tổ trưởng là
    # người xin nghỉ). Mặc định giống pack trường mẫu; CaseFacts.department_head_available mặc định False.
    leadership_backup_only: bool = True
    # substitute.hard_constraints.same_campus: người dạy thay phải cùng cơ sở với đơn (gợi ý và bố trí tay)
    substitute_same_campus: bool = True

    def role_label(self, role: str) -> str:
        """Tên hiển thị của vai trò trong pack; không có thì trả lại chính tên vai trò."""
        return dict(self.role_labels).get(role, role)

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

    @property
    def deciding_roles(self) -> tuple[str, ...]:
        """Vai trò được gọi /decision: người duyệt, và vai trò được ủy quyền khi cho phép ủy quyền."""
        if self.allow_delegation and self.delegate_role:
            return (self.approver_role, self.delegate_role)
        return (self.approver_role,)


def _role_list(approval: Mapping[str, Any], key: str, *, required: bool) -> tuple[str, ...]:
    """Danh sách vai trò của `approval.<key>`. `required` thì thiếu hoặc rỗng là lỗi (nêu đường dẫn khóa); không thì
    thiếu hoặc rỗng cho ()."""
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
    """`substitute.max_exemption_requests`: số nguyên >= 1, null = không giới hạn, bỏ trống khóa = mặc định (1)."""
    if "max_exemption_requests" not in substitute:
        return ApprovalConfig.max_exemption_requests
    value = substitute["max_exemption_requests"]
    if value is None:
        return None  # không giới hạn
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
    """Đọc và kiểm tra khối `approval` (và `substitute`); cấu hình sai thì ném ValueError nêu đường dẫn khóa.

    Không lấy vai trò mặc định: `approver_role`, `requester_roles` bắt buộc; `delegate_role` bắt buộc khi
    `allow_delegation`; `coordinator_roles` và `substitute_roles` bắt buộc khi pack có khối `substitute`, và phải để
    trống khi pack không có khối này (pack doanh nghiệp: không có luồng bố trí người thay)."""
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
    delegate = approval.get("delegate_role")
    if allow and (not isinstance(delegate, str) or not delegate):
        raise ValueError("approval.delegate_role là bắt buộc khi allow_delegation")
    if allow and delegate == approver:
        raise ValueError("approval.delegate_role phải khác approver_role")
    route_by = approval.get("route_by", "campus")
    if route_by != "campus":
        raise ValueError(f"approval.route_by chỉ hỗ trợ 'campus', nhận {route_by!r}")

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
        allow_delegation=allow,
        delegate_role=delegate if allow and isinstance(delegate, str) else "",
        route_by=route_by,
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
    """Cấu hình đang dùng, dựng từ pack của PACK_PATH (`get_pack()` đã cache; dựng lại ApprovalConfig rất rẻ nên
    không cache thêm, đổi pack bằng `get_settings.cache_clear()` + `reload_pack()` là đủ). Dùng như dependency của
    FastAPI nên test thay thế được bằng `app.dependency_overrides`. Pack lỗi thì ném PackError/ValueError ngay."""
    return from_pack(get_pack().model_dump())
