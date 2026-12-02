from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$", max_length=64)]
Text = Annotated[str, StringConstraints(min_length=1, max_length=200)]

LEGACY_APPROVAL_KEYS = {
    "levels": "Quy trình v2 chỉ có MỘT bước duyệt (approver_role), không còn approval.levels",
    "assigner_role": "thay bằng approval.coordinator_roles",
    "substitute_role": "thay bằng approval.substitute_roles",
    "allow_delegation": "đã bỏ ủy quyền duyệt; approver_role và co_approver_role cùng duyệt trực tiếp",
    "delegate_role": "thay bằng approval.co_approver_role (cùng quyền duyệt, không cần ủy quyền)",
    "route_by": "chỉ một cơ sở, không còn định tuyến theo cơ sở",
}


class _Strict(BaseModel):
    """Nền chung của mọi model trong pack.

    `frozen=True` là bất biến NÔNG: không gán lại được trường của model (`pack.version = 2` báo lỗi), nhưng
    các `dict`/`list` bên trong (`roles`, `requester_roles`, `soft_preferences`...) vẫn sửa được tại chỗ sau khi nạp.
    Quy ước: không sửa pack sau khi nạp, và `get_pack()` trả về một đối tượng dùng chung (đã cache) nên sửa
    nhầm sẽ ảnh hưởng mọi nơi dùng. Muốn đổi cấu hình thì sửa file YAML rồi `reload_pack()`. Chưa đổi sang
    tuple/MappingProxyType vì strict mode không nhận list rồi tự chuyển thành tuple, và engine đọc các danh sách
    này dạng list (PR #15, review của hann1holic); để dành nếu sau này cần bất biến sâu.
    """

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class LeaveType(_Strict):
    code: Slug
    name: Text
    yearly_quota_days: float = Field(ge=0, le=366)
    needs_attachment: bool = False
    legal_basis: list[str] = Field(default_factory=list)


class UrgentRule(_Strict):
    """Nghỉ đột xuất chỉ là cờ ưu tiên trên đơn, KHÔNG đổi luồng duyệt (không còn skip_levels).

    Khóa cũ (`enabled`, `same_day_cutoff`, `skip_levels`) không bị từ chối nhưng không còn được đọc, đúng như
    docs/pack-schema.md.
    """

    model_config = ConfigDict(strict=True, extra="ignore", frozen=True)

    notify_priority: Literal["low", "normal", "high"] = "high"
    pin_to_top: bool = True
    auto_flag_same_day: bool = (
        True
    )


class ApprovalRule(_Strict):
    """Khối `approval`: một bước duyệt bởi Ban Giám hiệu (một cơ sở, không ủy quyền)."""

    approver_role: Slug
    co_approver_role: Slug | None = None
    principal_scope: Literal["tenant"] = "tenant"
    requester_roles: Annotated[list[Slug], Field(min_length=1)]
    coordinator_roles: list[Slug] = []
    substitute_roles: list[Slug] = []
    leadership_backup_only: bool = False
    urgent: UrgentRule = UrgentRule()

    @model_validator(mode="before")
    @classmethod
    def _reject_legacy_keys(cls, data: Any) -> Any:
        if isinstance(data, dict):
            for key, why in LEGACY_APPROVAL_KEYS.items():
                if key in data:
                    raise ValueError(f"khóa '{key}' không còn dùng: {why}")
        return data

    @field_validator("requester_roles", "coordinator_roles", "substitute_roles")
    @classmethod
    def _no_duplicates(cls, roles: list[str]) -> list[str]:
        if len(set(roles)) != len(roles):
            raise ValueError("có vai trò bị lặp trong danh sách")
        return roles

    @model_validator(mode="after")
    def _check_roles(self) -> ApprovalRule:
        if self.co_approver_role is not None and self.co_approver_role == self.approver_role:
            raise ValueError("co_approver_role phải khác approver_role")
        if self.approver_role in self.requester_roles:
            raise ValueError(
                f"requester_roles không được chứa approver_role '{self.approver_role}' (người duyệt xin nghỉ ngoài hệ thống)"
            )
        return self


class HardConstraints(_Strict):
    """Ràng buộc cứng khi gợi ý người thay: vi phạm là loại, không cho phép ngoại lệ (lọc TRƯỚC khi xếp hạng).

    Trong YAML viết dạng danh sách như docs/pack-schema.md (`- no_timetable_conflict`, `- max_periods_per_day: 5`)
    hoặc dạng bảng khóa-giá trị; cả hai cho cùng kết quả.
    """

    no_timetable_conflict: bool = True
    max_periods_per_day: int | None = Field(default=None, ge=1, le=20)
    max_periods_per_week: int | None = Field(default=None, ge=1, le=100)
    require_same_subject: bool = False
    same_campus: bool = True

    @model_validator(mode="before")
    @classmethod
    def _from_list_form(cls, data: Any) -> Any:
        if not isinstance(data, list):
            return data
        merged: dict[str, Any] = {}
        for i, item in enumerate(data):
            if isinstance(item, str):
                pairs = {item: True}
            elif isinstance(item, dict) and len(item) == 1:
                pairs = item
            else:
                raise ValueError(f"mục thứ {i + 1} phải là tên ràng buộc hoặc 'tên: giá trị'")
            for key, value in pairs.items():
                if key in merged:
                    raise ValueError(f"ràng buộc '{key}' bị lặp")
                merged[key] = value
        return merged

    @model_validator(mode="after")
    def _day_not_over_week(self) -> HardConstraints:
        d, w = self.max_periods_per_day, self.max_periods_per_week
        if d is not None and w is not None and d > w:
            raise ValueError("max_periods_per_day không được lớn hơn max_periods_per_week")
        return self


class WorkloadStandard(_Strict):
    """Định mức tiết dạy (đã xác nhận với trường 18/11): THCS 19, tiểu học 23 tiết/tuần, 35 tuần/năm. CHỈ dùng để thống kê
    (so số tiết dạy chính + dạy thay với định mức), KHÔNG lọc hay xếp hạng người thay."""

    periods_per_week: int = Field(ge=1, le=60)
    weeks_per_year: int = Field(default=35, ge=1, le=52)

    @property
    def periods_per_year(self) -> int:
        return self.periods_per_week * self.weeks_per_year


class SubstituteRule(_Strict):
    """Khối `substitute` (S-02..S-06): gợi ý người thay. Hệ thống chỉ gợi ý, không tự phân công."""

    top_n: int = Field(default=3, ge=1, le=10)
    hard_constraints: HardConstraints = HardConstraints()
    soft_preferences: list[Slug] = ["rotation", "same_subject", "same_department", "class_continuity"]
    rank_candidates: bool = True
    workload_standard: WorkloadStandard | None = None
    warn_on_exam: bool = True
    no_same_subject: Literal["other_subject", "makeup"] = "other_subject"
    response_timeout_hours: int = Field(default=24, ge=1, le=24 * 30)
    max_exemption_requests: int | None = Field(default=1, ge=1, le=10)

    @field_validator("soft_preferences")
    @classmethod
    def _no_duplicates(cls, items: list[str]) -> list[str]:
        if len(set(items)) != len(items):
            raise ValueError("có tiêu chí bị lặp trong danh sách")
        return items


class Holidays(_Strict):
    source: Annotated[str, StringConstraints(min_length=1, max_length=300)]


class PolicyDoc(_Strict):
    doc_id: Slug
    title: Text
    path: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    effective_from: date
    verbatim: bool = False
    source_url: Annotated[str, StringConstraints(max_length=500)] | None = None

    @field_validator("effective_from", mode="before")
    @classmethod
    def _iso_date(cls, value: Any) -> Any:
        """YAML để nguyên `2021-01-01` thành date, còn `"2021-01-01"` (có nháy) là chuỗi: chấp nhận cả hai."""
        if isinstance(value, str):
            try:
                return date.fromisoformat(value)
            except ValueError:
                raise ValueError("phải là ngày dạng YYYY-MM-DD") from None
        return value


class Notifications(_Strict):
    channel: Literal["in_app"] = "in_app"


class Pack(_Strict):
    pack_id: Slug
    version: int = Field(ge=1)
    name: Text
    locale: Annotated[str, StringConstraints(pattern=r"^[a-z]{2}-[A-Z]{2}$")] = "vi-VN"
    roles: Annotated[dict[Slug, Text], Field(min_length=1)]
    leave_types: Annotated[list[LeaveType], Field(min_length=1)]
    approval: ApprovalRule
    substitute: SubstituteRule | None = None
    holidays: Holidays | None = None
    policy_corpus: list[PolicyDoc] = []
    notifications: Notifications = Notifications()

    @model_validator(mode="after")
    def _cross_checks(self) -> Pack:
        a = self.approval
        used = {
            "approval.approver_role": [a.approver_role],
            "approval.co_approver_role": [a.co_approver_role] if a.co_approver_role else [],
            "approval.requester_roles": a.requester_roles,
            "approval.coordinator_roles": a.coordinator_roles,
            "approval.substitute_roles": a.substitute_roles,
        }
        for where, names in used.items():
            unknown = sorted(set(names) - set(self.roles))
            if unknown:
                raise ValueError(f"{where} dùng vai trò chưa khai báo trong roles: {', '.join(unknown)}")
        codes = [t.code for t in self.leave_types]
        if len(set(codes)) != len(codes):
            raise ValueError("leave_types có mã loại nghỉ bị lặp")
        ids = [d.doc_id for d in self.policy_corpus]
        if len(set(ids)) != len(ids):
            raise ValueError("policy_corpus có doc_id bị lặp")
        has_assignment_keys = bool(a.coordinator_roles or a.substitute_roles)
        if self.substitute is None and has_assignment_keys:
            raise ValueError("approval.coordinator_roles/substitute_roles chỉ dùng được khi có khối substitute")
        if self.substitute is not None and not (a.coordinator_roles and a.substitute_roles):
            raise ValueError(
                "có khối substitute thì approval.coordinator_roles và approval.substitute_roles là bắt buộc"
            )
        return self

    def can_request(self, role: str) -> bool:
        return role in self.approval.requester_roles

    def approvers_for(self, requester_role: str) -> list[str]:
        if not self.can_request(requester_role):
            return []
        a = self.approval
        roles = [a.approver_role]
        if a.co_approver_role and requester_role != a.co_approver_role:
            roles.append(a.co_approver_role)
        return roles

    def leave_type(self, code: str) -> LeaveType | None:
        return next((t for t in self.leave_types if t.code == code), None)
