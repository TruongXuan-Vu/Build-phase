"""Cấu hình duyệt (đầu vào của engine chuyển trạng thái) — Quy trình v2.

Nguồn duy nhất là domain pack YAML (src/packs, chọn bằng PACK_PATH; mặc định packs/truong-thcs.yaml):
`get_approval_config()` dựng từ `get_pack()`. Hình dạng khớp khối `approval` trong docs/pack-schema.md. Duyệt MỘT bước
bởi Ban Giám hiệu: hiệu trưởng (`approver_role`) hoặc phó hiệu trưởng (`co_approver_role`) cùng quyền duyệt, KHÔNG có
ủy quyền; ai duyệt trước thì người kia bị khóa (409). Một cơ sở: không định tuyến theo cơ sở, số ngày hay loại nghỉ;
nghỉ đột xuất (`urgent`) chỉ là cờ ưu tiên. Tên vai trò là chuỗi lấy từ cấu hình, không viết cứng trong engine hay route.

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
    "allow_delegation": "đã bỏ ủy quyền duyệt; hiệu trưởng và co_approver_role cùng duyệt trực tiếp",
    "delegate_role": "thay bằng approval.co_approver_role (cùng quyền duyệt, không cần ủy quyền)",
    "route_by": "chỉ một cơ sở, không còn định tuyến theo cơ sở",
}


@dataclass(frozen=True)
class ApprovalConfig:
    """Cấu hình duyệt đã kiểm tra, đọc từ pack.

    Các giá trị mặc định bên dưới (tên vai trò của pack Trường THCS mẫu) CHỈ để test dựng tay `ApprovalConfig(...)`
    cho gọn. Đường nạp từ pack (`from_pack`, `get_approval_config`) không dùng chúng: pack thiếu khóa vai trò thì báo
    lỗi ngay lúc nạp, không âm thầm lấy vai trò của trường.
    """

    approver_role: str = "principal"
    # Phó hiệu trưởng (BGH): cùng quyền duyệt với hiệu trưởng, không cần ủy quyền. "" = chỉ approver_role duyệt.
    co_approver_role: str = "bgh"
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
    substitute_same_campus: bool = False  # một cơ sở (chốt 02/12/2026): pack trường mẫu tắt same_campus

    def role_label(self, role: str) -> str:
        """Tên hiển thị của vai trò trong pack; không có thì trả lại chính tên vai trò."""
        return dict(self.role_labels).get(role, role)

    def coordinator_scope(self, role: str) -> str | None:
        """Phạm vi của vai trò bố trí/xử lý xin miễn: "tenant" (Ban Giám hiệu: hiệu trưởng, phó hiệu trưởng) hoặc
        "department" (các vai trò còn lại, như tổ trưởng: cùng tổ với người xin nghỉ)."""
        if role not in self.coordinator_roles:
            return None
        if role in self.deciding_roles:
            return "tenant"
        return "department"

    @property
    def deciding_roles(self) -> tuple[str, ...]:
        """Vai trò được duyệt (Ban Giám hiệu): hiệu trưởng, và phó hiệu trưởng khi pack khai báo."""
        if self.co_approver_role:
            return (self.approver_role, self.co_approver_role)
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

    Không lấy vai trò mặc định: `approver_role`, `requester_roles` bắt buộc; `co_approver_role` tùy chọn;
    `coordinator_roles` và `substitute_roles` bắt buộc khi pack có khối `substitute`, và phải để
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
    """Cấu hình đang dùng, dựng từ pack của PACK_PATH (`get_pack()` đã cache; dựng lại ApprovalConfig rất rẻ nên
    không cache thêm, đổi pack bằng `get_settings.cache_clear()` + `reload_pack()` là đủ). Dùng như dependency của
    FastAPI nên test thay thế được bằng `app.dependency_overrides`. Pack lỗi thì ném PackError/ValueError ngay."""
    return from_pack(get_pack().model_dump())
