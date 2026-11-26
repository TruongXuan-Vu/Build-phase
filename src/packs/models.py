"""Model Pydantic v2 của domain pack (docs/pack-schema.md, XD-01).

Pack là dữ liệu cấu hình, không có logic nghiệp vụ: code lõi đọc giá trị từ đây. Mọi model đều
`strict` (sai kiểu bị từ chối, không tự ép "12" thành 12) và `extra="forbid"` (gõ sai tên khóa thì báo,
không bị bỏ qua âm thầm), nên lỗi cấu hình hiện ngay lúc nạp, kèm đường dẫn khóa.

Quy trình v2 (ý kiến thành viên nhóm, đã xác nhận, CHƯA kiểm chứng với trường): MỘT bước duyệt theo cơ sở,
hiệu trưởng ủy quyền cho BGH, tổ trưởng không duyệt, người thay không từ chối tùy ý. Các tham số còn phụ thuộc
kết quả phỏng vấn được đánh dấu "chờ phỏng vấn" ngay tại trường tương ứng (Known Ambiguities #9, #10 trong
docs/prd.md) và đều có giá trị mặc định.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

# Tên định danh (vai trò, mã loại nghỉ, tiêu chí): chữ thường, số, gạch dưới; không enum vì chưa chốt với trường.
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$", max_length=64)]
Text = Annotated[str, StringConstraints(min_length=1, max_length=200)]

# Khóa của bản cũ (duyệt nhiều cấp, giáo vụ chốt người thay): từ chối kèm lý do để pack cũ không chạy sai âm thầm.
LEGACY_APPROVAL_KEYS = {
    "levels": "Quy trình v2 chỉ có MỘT bước duyệt (approver_role), không còn approval.levels",
    "assigner_role": "thay bằng approval.coordinator_roles",
    "substitute_role": "thay bằng approval.substitute_roles",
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
    # Mã đoạn văn bản gốc (verbatim) làm căn cứ pháp lý trên thẻ duyệt, theo thứ tự ưu tiên. Thẻ lấy mã đầu tiên có
    # trong kho; trống hoặc không mã nào có thì tìm trong kho (bỏ qua ghi chép của nhóm). Trường học cần khai báo vì
    # giáo viên là viên chức: phép năm theo Thông tư 05/2025, không theo 12 ngày của Bộ luật Lao động.
    legal_basis: list[str] = Field(default_factory=list)


class UrgentRule(_Strict):
    """Nghỉ đột xuất chỉ là cờ ưu tiên trên đơn, KHÔNG đổi luồng duyệt (không còn skip_levels).

    Khóa cũ (`enabled`, `same_day_cutoff`, `skip_levels`) không bị từ chối nhưng không còn được đọc, đúng như
    docs/pack-schema.md.
    """

    model_config = ConfigDict(strict=True, extra="ignore", frozen=True)

    notify_priority: Literal["low", "normal", "high"] = "high"  # dành cho thông báo in-app (chưa làm)
    # C-15 (T-022), chỉ đổi THỨ TỰ và cờ, không đổi luồng duyệt:
    pin_to_top: bool = True  # luồng "cần làm" của đơn đột xuất xếp trước các luồng cần làm khác ở sidebar
    auto_flag_same_day: bool = (
        True  # bản nháp bắt đầu hôm nay hoặc đã qua thì Trợ lý tự đánh dấu đột xuất (sửa được ở đơn nháp)
    )


class ApprovalRule(_Strict):
    """Khối `approval`: một bước duyệt, định tuyến theo cơ sở của người tạo đơn."""

    approver_role: Slug  # duyệt đơn của mọi cơ sở; cũng là vai trò xem cả trường
    allow_delegation: bool = True
    delegate_role: Slug | None = None  # được ủy quyền duyệt theo cơ sở; bắt buộc khi allow_delegation
    route_by: Literal["campus"] = "campus"  # chỉ hỗ trợ campus; KHÔNG định tuyến theo số ngày hay loại nghỉ
    # Chờ phỏng vấn (Known Ambiguities #9): hiệu trưởng cấp trường hay theo cơ sở. Hiện chỉ hỗ trợ "tenant"
    # (một hiệu trưởng duyệt mọi cơ sở); thêm "campus" khi chốt và khi code lõi hỗ trợ.
    principal_scope: Literal["tenant"] = "tenant"
    requester_roles: Annotated[list[Slug], Field(min_length=1)]  # ai tạo/gửi đơn; approver_role xin nghỉ ngoài hệ thống
    coordinator_roles: list[Slug] = []  # bố trí người thay, xử lý xin miễn, xếp dạy bù (cần khối `substitute`)
    substitute_roles: list[Slug] = []  # ai được bố trí dạy thay (cần khối `substitute`)
    # true: approver/delegate chỉ điều phối khi tổ của người xin nghỉ không có tổ trưởng khác (xác nhận 18/11)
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
        if self.allow_delegation:
            if self.delegate_role is None:
                raise ValueError("delegate_role là bắt buộc khi allow_delegation là true")
            if self.delegate_role == self.approver_role:
                raise ValueError("delegate_role phải khác approver_role")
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
    # Giá trị mẫu, chờ phỏng vấn (docs/pack-schema.md "Việc chưa chốt"). None = không giới hạn.
    # Trần tổng số tiết (dạy chính + dạy thay + đã gợi ý trong phương án). Đã xác nhận với trường 18/11: trường KHÔNG dùng
    # trần 5 tiết/ngày, 18 tiết/tuần, nên mặc định None (không giới hạn); vẫn cấu hình được cho đơn vị khác.
    max_periods_per_day: int | None = Field(default=None, ge=1, le=20)
    max_periods_per_week: int | None = Field(default=None, ge=1, le=100)
    # Chờ phỏng vấn: có coi "đúng chuyên môn" là điều kiện cứng không (hiện là tiêu chí xếp hạng same_subject).
    require_same_subject: bool = False
    # Người dạy thay phải cùng cơ sở với đơn (Case.campus_id; đơn không có thì cơ sở của người xin nghỉ). Đã xác nhận với
    # trường: chỉ trong cơ sở đó. Áp cả gợi ý lẫn bố trí tay. Mặc định True như ApprovalConfig.substitute_same_campus;
    # đơn vị cho phép khác cơ sở thì ghi dạng bảng `same_campus: false`.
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
    # Chỉ để xếp thứ tự SAU khi lọc; danh sách tạm, KHÔNG có điểm số hay trọng số: so sánh lần lượt theo thứ tự trong danh
    # sách (đầu danh sách ưu tiên hơn). Engine (src/core/ranking.py) hiểu: rotation, same_subject, balance_workload,
    # same_department, class_continuity, knows_class; tiêu chí lạ bị bỏ qua. rotation đứng đầu đã xác nhận 18/11.
    soft_preferences: list[Slug] = ["rotation", "same_subject", "same_department", "class_continuity"]
    # Tắt thì chỉ lọc điều kiện cứng, các ứng viên xếp theo id và ghi rõ "chưa xếp hạng" (chờ trường chốt tiêu chí).
    rank_candidates: bool = True
    workload_standard: WorkloadStandard | None = None  # chỉ để thống kê
    warn_on_exam: bool = True  # cảnh báo khi tiết cần dạy thay trùng lịch kiểm tra (bảng exam_slots)
    # Không ai cùng môn trống tiết: "other_subject" = gợi ý người khác môn dạy thay; "makeup" = đề xuất dạy bù và gợi ý
    # một người trống tiết lên trông lớp (phỏng vấn buổi 1 và 4).
    no_same_subject: Literal["other_subject", "makeup"] = "other_subject"
    # S-06: nhắc người thay chưa báo kết quả. Người thay không từ chối tùy ý nên không còn "chuyển người kế tiếp".
    response_timeout_hours: int = Field(default=24, ge=1, le=24 * 30)  # giá trị mẫu, chờ phỏng vấn
    # Chờ phỏng vấn (Known Ambiguities #10): số lần xin miễn tối đa của một ca; sau đó chỉ còn đổi người hoặc dạy bù.
    # None = không giới hạn. Đề xuất hiện tại: 1.
    max_exemption_requests: int | None = Field(default=1, ge=1, le=10)

    @field_validator("soft_preferences")
    @classmethod
    def _no_duplicates(cls, items: list[str]) -> list[str]:
        if len(set(items)) != len(items):
            raise ValueError("có tiêu chí bị lặp trong danh sách")
        return items


class Holidays(_Strict):
    source: Annotated[str, StringConstraints(min_length=1, max_length=300)]  # CSV ngày lễ; chưa kiểm tra file tồn tại


class PolicyDoc(_Strict):
    doc_id: Slug
    title: Text
    path: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    effective_from: date
    # true: file chứa nguyên văn văn bản gốc (luật, thông tư, quy chế đã ban hành) -> trích dẫn được đánh dấu đã đối chiếu.
    # false: ghi chép, tóm tắt của nhóm -> trích dẫn hiện "chưa đối chiếu".
    verbatim: bool = False
    source_url: Annotated[str, StringConstraints(max_length=500)] | None = None  # nơi lấy văn bản gốc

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
    channel: Literal["in_app"] = "in_app"  # không email, không Zalo


class Pack(_Strict):
    pack_id: Slug
    version: int = Field(ge=1)  # tăng mỗi lần đổi; AuditLog ghi pack_version đang dùng
    name: Text
    locale: Annotated[str, StringConstraints(pattern=r"^[a-z]{2}-[A-Z]{2}$")] = "vi-VN"
    roles: Annotated[dict[Slug, Text], Field(min_length=1)]  # vai trò -> tên hiển thị
    leave_types: Annotated[list[LeaveType], Field(min_length=1)]
    approval: ApprovalRule
    substitute: SubstituteRule | None = None  # pack doanh nghiệp bỏ khối này
    holidays: Holidays | None = None
    policy_corpus: list[PolicyDoc] = []
    notifications: Notifications = Notifications()

    @model_validator(mode="after")
    def _cross_checks(self) -> Pack:
        a = self.approval
        used = {
            "approval.approver_role": [a.approver_role],
            "approval.delegate_role": [a.delegate_role] if a.allow_delegation and a.delegate_role else [],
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

    # ---- tiện ích đọc (không có logic nghiệp vụ; engine và router dùng khi được nối) ----

    def can_request(self, role: str) -> bool:
        """Vai trò này tạo/gửi đơn được không."""
        return role in self.approval.requester_roles

    def approvers_for(self, requester_role: str) -> list[str]:
        """Các vai trò có thể duyệt đơn của `requester_role`: hiệu trưởng, và BGH được ủy quyền (trừ đơn của chính BGH).

        Còn phải kiểm ủy quyền hiệu lực theo cơ sở ở tầng dữ liệu; hàm này chỉ trả vai trò theo cấu hình.
        Trả danh sách rỗng nếu vai trò không tạo đơn được.
        """
        if not self.can_request(requester_role):
            return []
        a = self.approval
        roles = [a.approver_role]
        if a.allow_delegation and a.delegate_role and requester_role != a.delegate_role:
            roles.append(a.delegate_role)
        return roles

    def leave_type(self, code: str) -> LeaveType | None:
        return next((t for t in self.leave_types if t.code == code), None)
