"""Model DB: Campus, User, Case, ApprovalStep, SubstituteProposal, AuditLog (docs/ontology.md)."""

from __future__ import annotations

import datetime as dt
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base
from src.db.datachange_models import DataChange  # noqa: F401  (nhóm datachange: đăng ký bảng data_changes)


def _now() -> datetime:
    return datetime.now(UTC)


class Campus(Base):
    """Cơ sở của trường (Quy trình v2): đơn được định tuyến duyệt theo cơ sở của người tạo."""

    __tablename__ = "campuses"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(200))


class User(Base):
    """Tài khoản đăng nhập (ontology §1).

    - `role` là chuỗi tự do (vai trò chưa chốt); quyền khai báo ở route qua `require_roles(...)`.
    - `tenant_id` cùng kiểu và có index như `audit_log.tenant_id`. Chưa có FK vì bảng
      `tenant` chưa tồn tại; thêm FK cùng migration tạo bảng đó.
    - `email` duy nhất toàn hệ thống vì login chỉ nhận {email, password} (client không gửi tenant_id).
      Lưu chữ thường.
    """

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(32))
    teacher_id: Mapped[str | None] = mapped_column(String(64))
    # Tổ chuyên môn (ontology: Teacher.department). Tổ trưởng chỉ thấy và bố trí người thay cho đơn cùng tổ.
    department: Mapped[str | None] = mapped_column(String(64))
    # Cơ sở làm việc; đơn của người này mang campus_id này. Hiệu trưởng thường để trống (cấp trường).
    campus_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("campuses.id"), index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    # Vai trò phụ (vd thành viên BGH vẫn đứng lớp): người dùng chọn MỘT vai trò mỗi phiên ở màn S0; token mang vai trò
    # đang dùng. `role` là vai trò chính (mặc định khi đăng nhập). Trống = chỉ có `role`.
    extra_roles: Mapped[list | None] = mapped_column(JSON)

    @property
    def all_roles(self) -> list[str]:
        """Vai trò chính trước, rồi vai trò phụ (bỏ trùng, giữ thứ tự)."""
        return list(dict.fromkeys([self.role, *(r for r in (self.extra_roles or []) if isinstance(r, str) and r)]))


# Bảng `delegations` (migration 0003) không còn dùng: đã bỏ ủy quyền duyệt (02/12/2026). Giữ bảng trong DB, bỏ model.


class Case(Base):
    """Một ca xin nghỉ (ontology §1). `state` do engine src/core/fsm.py quyết định.

    `version` là khóa lạc quan: bắt đầu từ 1, mỗi lần ghi thành công tăng 1 (docs/api-contract.md).
    """

    __tablename__ = "cases"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    requester_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), index=True)
    # Cơ sở của người tạo lúc tạo đơn (một cơ sở: chỉ để hiển thị, không định tuyến duyệt)
    campus_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("campuses.id"), index=True)
    leave_type: Mapped[str] = mapped_column(String(32))
    date_from: Mapped[date] = mapped_column(Date)
    date_to: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(Text)
    urgent: Mapped[bool] = mapped_column(Boolean, default=False)
    state: Mapped[str] = mapped_column(String(32), default="draft")
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Người trong Ban Giám hiệu đã duyệt (hiệu trưởng hoặc phó hiệu trưởng); migration approval_0001
    approver_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("users.id"))
    # Người tạo xin hủy nghỉ sau khi đã duyệt, chờ BGH; trống = không có yêu cầu đang chờ
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(Text)


class ApprovalStep(Base):
    """Một quyết định của người duyệt trên một ca. Không có tenant_id: luôn truy cập qua Case đã lọc tenant."""

    __tablename__ = "approval_steps"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id"), index=True)
    level: Mapped[int] = mapped_column(Integer)
    approver_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"))
    # approve | reject | request_changes | return | approve_cancel | deny_cancel
    decision: Mapped[str] = mapped_column(String(32))
    note: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class TimetableSlot(Base):
    """Một tiết trong thời khóa biểu của giáo viên (ontology: TimetableSlot).

    Mỗi dòng là một tiết cố định hằng tuần: giáo viên `teacher_id` dạy lớp `class_id` môn `subject` vào thứ `weekday`
    (1 = thứ Hai ... 6 = thứ Bảy), tiết số `period` (1, 2, 3...), phòng `room` (nếu có). Dữ liệu thật nạp bằng
    scripts/import_timetable_xls.py rồi scripts/seed_timetable.py; seed mẫu cho dev ở scripts/seed_dev_users.py.

    MỘT TIẾT NHIỀU GIÁO VIÊN: các môn dạy ghép (KHTN, LS&ĐL) có nhiều dòng cùng lớp, thứ, tiết, mỗi giáo viên một dòng
    (mỗi dòng mang môn của chính người đó). Ca nghỉ chỉ sinh tiết cho phần của người xin nghỉ.

    `valid_from` và `valid_to` (gồm cả hai đầu; `valid_to` trống = chưa kết thúc) là khoảng ngày bản thời khóa biểu này
    áp dụng, để mỗi học kỳ có bản riêng. Dòng chỉ được dùng cho ngày nằm trong khoảng.
    """

    __tablename__ = "timetable_slots"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 1 AND 6", name="ck_timetable_slots_weekday"),
        CheckConstraint("period >= 1", name="ck_timetable_slots_period"),
        CheckConstraint("valid_to IS NULL OR valid_to >= valid_from", name="ck_timetable_slots_valid_range"),
        UniqueConstraint(
            "tenant_id",
            "teacher_id",
            "class_id",
            "weekday",
            "period",
            "valid_from",
            name="uq_timetable_slots_teacher_class_week_period_from",
        ),
        Index("ix_timetable_slots_teacher_weekday_period", "teacher_id", "weekday", "period"),
        Index("ix_timetable_slots_class_weekday_period", "tenant_id", "class_id", "weekday", "period"),
        Index("ix_timetable_slots_weekday_period", "tenant_id", "weekday", "period"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    teacher_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"))
    class_id: Mapped[str] = mapped_column(String(32))
    subject: Mapped[str] = mapped_column(String(64))
    weekday: Mapped[int] = mapped_column(Integer)
    period: Mapped[int] = mapped_column(Integer)
    room: Mapped[str | None] = mapped_column(String(32))
    valid_from: Mapped[date] = mapped_column(Date, default=date(1970, 1, 1), server_default=text("'1970-01-01'"))
    valid_to: Mapped[date | None] = mapped_column(Date)


class ExamSlot(Base):
    """Một tiết có lịch kiểm tra của lớp (ontology: Exam; pack `substitute.warn_on_exam`).

    Engine gợi ý cảnh báo khi tiết cần dạy thay trùng lịch kiểm tra (người thay phải coi kiểm tra), thẻ gắn nhãn
    "Có kiểm tra". Thời khóa biểu thật của trường không có lịch kiểm tra; dev và eval dùng seed tổng hợp.
    """

    __tablename__ = "exam_slots"
    __table_args__ = (
        CheckConstraint("period >= 1", name="ck_exam_slots_period"),
        UniqueConstraint("tenant_id", "class_id", "date", "period", name="uq_exam_slots_class_date_period"),
        Index("ix_exam_slots_tenant_date", "tenant_id", "date"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64))
    class_id: Mapped[str] = mapped_column(String(32))
    date: Mapped[dt.date] = mapped_column(Date)
    period: Mapped[int] = mapped_column(Integer)
    subject: Mapped[str | None] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(32), default="scheduled_exam")


class CasePeriod(Base):
    """Một tiết của ca cần được dạy thay hoặc dạy bù (bố trí theo từng tiết).

    Sinh khi ca được gửi duyệt: thời khóa biểu của người nghỉ x các ngày trong [date_from, date_to] khớp thứ. Người nghỉ
    không có thời khóa biểu (hoặc không có tiết nào rơi vào khoảng nghỉ) thì có MỘT tiết đại diện cả ca
    (`slot_id`, `period`, `class_id`, `subject` để trống). `status` do src/core/period_fsm.py quyết định:
    open -> assigned | makeup; assigned -> done | exemption_requested; exemption_requested -> assigned | makeup;
    makeup -> done. Trạng thái của ca được tổng hợp từ các tiết (derive_case_state).
    """

    __tablename__ = "case_periods"
    __table_args__ = (
        UniqueConstraint("case_id", "date", "slot_id", name="uq_case_periods_case_date_slot"),
        Index("ix_case_periods_date_period", "date", "period"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id"), index=True)
    date: Mapped[dt.date] = mapped_column(Date)  # `dt.date` vì tên trường `date` che kiểu `date` trong thân lớp
    slot_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("timetable_slots.id"))
    class_id: Mapped[str | None] = mapped_column(String(32))
    subject: Mapped[str | None] = mapped_column(String(64))
    period: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(24), default="open")
    makeup_date: Mapped[dt.date | None] = mapped_column(Date)
    makeup_period: Mapped[int | None] = mapped_column(Integer)  # tiết dạy bù đã hẹn (cùng makeup_date), cover_0013
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Duyệt một phần: tiết ngoại lệ BGH giữ lại chờ tổ trưởng chốt (bỏ cờ khi tổ trưởng bố trí hoặc xếp dạy bù);
    # migration approval_0001
    held: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))


class CoverRequest(Base):
    """Lời nhờ dạy thay một tiết CHƯA GẤP (không phải hôm nay), tổ trưởng gửi cho một giáo viên (src/services/cover.py).

    `status`: pending -> accepted (người được nhờ nhận: tiết thành assigned) | declined (không nhận, bắt buộc `reason`) |
    expired (quá `deadline_at`). Tiết vẫn `open` khi lời nhờ đang chờ; mỗi tiết tối đa MỘT lời nhờ đang chờ (chỉ mục duy
    nhất một phần). Migration cover_0012.
    """

    __tablename__ = "cover_requests"
    __table_args__ = (
        Index(
            "uq_cover_requests_one_pending_per_period",
            "case_period_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
            sqlite_where=text("status = 'pending'"),
        ),
        Index("ix_cover_requests_teacher_status", "tenant_id", "teacher_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id"), index=True)
    case_period_id: Mapped[str] = mapped_column(String(64), ForeignKey("case_periods.id"), index=True)
    teacher_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"))
    requested_by: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    reason: Mapped[str | None] = mapped_column(Text)  # lý do không nhận
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LessonHandover(Base):
    """Ghi chú bàn giao bài dạy cho MỘT tiết của ca (từ giáo án / lời người nghỉ, docs/ontology.md).

    Mỗi tiết tối đa một ghi chú (`case_period_id` duy nhất). Nội dung do người xin nghỉ xác nhận (bản nháp của Trợ lý
    CHƯA lưu); `version` là khóa lạc quan của riêng ghi chú (1 từ lúc tạo, tăng 1 mỗi lần sửa). Nội dung giáo án KHÔNG
    được ghi vào audit_log hay log ứng dụng. `source`: llm | offline | manual (cách tạo bản nháp gần nhất).
    """

    __tablename__ = "lesson_handovers"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id"), index=True)
    case_period_id: Mapped[str] = mapped_column(String(64), ForeignKey("case_periods.id"), unique=True)
    lesson_title: Mapped[str | None] = mapped_column(String(300))  # tên bài, để người thay ghi sổ đầu bài
    content: Mapped[str | None] = mapped_column(Text)
    homework: Mapped[str | None] = mapped_column(Text)
    remarks: Mapped[str | None] = mapped_column(Text)  # lưu ý: kiểm tra, ôn tập...
    source: Mapped[str] = mapped_column(String(16), default="manual")
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"))
    updated_by: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class SubstituteProposal(Base):
    """Một lần bố trí người dạy thay cho một tiết của ca (ontology §1).

    `teacher_id` là id của User được bố trí. `case_period_id` là tiết được bố trí (trống ở dữ liệu cũ, từ trước khi
    bố trí theo tiết). `rank` là thứ tự bố trí trong tiết; `reason` và `violations`
    dành cho thuật toán xếp hạng (chưa có), người bố trí chốt tay thì để trống.
    `status` (Quy trình v2, người thay không được từ chối tùy ý):
    assigned -> done (báo hoàn thành) | exemption_requested (xin miễn/đổi, kèm `exemption_reason`);
    exemption_requested -> assigned (giữ phân công) | released (được miễn: đổi người hoặc dạy bù).
    `planned`: phương án tổ trưởng chuẩn bị trước duyệt, chưa báo ai; duyệt thì thành assigned (tiết bị giữ thì không).
    """

    __tablename__ = "substitute_proposals"
    # Mỗi tiết chỉ có một bản ghi cho mỗi `rank`: chặn hai người ghi đồng thời cùng tính ra một rank (max + 1)
    __table_args__ = (
        UniqueConstraint("case_period_id", "rank", name="uq_substitute_proposals_period_rank"),
        # Mỗi tiết tối đa MỘT bản ghi đang hiệu lực (assigned hoặc exemption_requested): chỉ mục duy nhất một phần,
        # có ở cả Postgres và SQLite (test), nên hai người cùng bố trí một tiết không thể cùng thành công.
        Index(
            "uq_substitute_proposals_one_active_per_period",
            "case_period_id",
            unique=True,
            postgresql_where=text("status IN ('assigned', 'exemption_requested')"),
            sqlite_where=text("status IN ('assigned', 'exemption_requested')"),
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id"), index=True)
    case_period_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("case_periods.id"), index=True)
    teacher_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), index=True)
    rank: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(Text)
    violations: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(24), default="assigned")
    exemption_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditLog(Base):
    """Nhật ký bất biến: chỉ thêm, không sửa, không xóa (ontology §1).

    Bất biến được ép ở 2 tầng: trigger DB (không đi vòng được bằng SQL thô)
    và listener ORM (báo lỗi sớm, rõ ràng trong code).
    """

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    case_id: Mapped[str | None] = mapped_column(String(64), index=True)
    actor_id: Mapped[str | None] = mapped_column(String(64))  # None = hệ thống
    action: Mapped[str] = mapped_column(String(64))
    tool_result: Mapped[dict | None] = mapped_column(JSON)
    pack_version: Mapped[int | None] = mapped_column(Integer)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditLogImmutableError(Exception):
    pass


@event.listens_for(AuditLog, "before_update")
def _block_update(*_):
    raise AuditLogImmutableError("AuditLog chỉ được thêm, không được sửa")


@event.listens_for(AuditLog, "before_delete")
def _block_delete(*_):
    raise AuditLogImmutableError("AuditLog chỉ được thêm, không được xóa")
