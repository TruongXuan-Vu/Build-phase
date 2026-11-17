"""Model DB: Campus, User, Delegation, Case, ApprovalStep, SubstituteProposal, AuditLog (docs/ontology.md)."""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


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
    # Tổ chuyên môn (ontology: Teacher.department). Tổ trưởng chỉ thấy/duyệt đơn cùng tổ.
    department: Mapped[str | None] = mapped_column(String(64))
    # Cơ sở làm việc; đơn của người này mang campus_id này. Hiệu trưởng thường để trống (cấp trường).
    campus_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("campuses.id"), index=True)
    password_hash: Mapped[str] = mapped_column(String(255))


class Delegation(Base):
    """Ủy quyền duyệt đơn: hiệu trưởng ủy cho một thành viên BGH, theo cơ sở, trong một khoảng ngày.

    Hiệu lực khi `revoked_at` trống và valid_from <= hôm nay <= valid_to (tính cả hai đầu).
    Thu hồi bằng cách đặt `revoked_at` (không xóa dòng, để còn dấu vết).
    """

    __tablename__ = "delegations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    principal_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"))
    delegate_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), index=True)
    campus_id: Mapped[str] = mapped_column(String(64), ForeignKey("campuses.id"), index=True)
    valid_from: Mapped[date] = mapped_column(Date)
    valid_to: Mapped[date] = mapped_column(Date)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Case(Base):
    """Một ca xin nghỉ (ontology §1). `state` do engine src/core/fsm.py quyết định.

    `version` là khóa lạc quan: bắt đầu từ 1, mỗi lần ghi thành công tăng 1 (docs/api-contract.md).
    """

    __tablename__ = "cases"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    requester_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), index=True)
    # Cơ sở của người tạo lúc tạo đơn; quyết định ai duyệt được (hiệu trưởng, hoặc BGH được ủy quyền cho cơ sở này)
    campus_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("campuses.id"), index=True)
    leave_type: Mapped[str] = mapped_column(String(32))
    date_from: Mapped[date] = mapped_column(Date)
    date_to: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(Text)
    urgent: Mapped[bool] = mapped_column(Boolean, default=False)
    state: Mapped[str] = mapped_column(String(32), default="draft")
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ApprovalStep(Base):
    """Một quyết định của người duyệt trên một ca. Không có tenant_id: luôn truy cập qua Case đã lọc tenant."""

    __tablename__ = "approval_steps"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id"), index=True)
    level: Mapped[int] = mapped_column(Integer)
    approver_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"))
    decision: Mapped[str] = mapped_column(String(32))  # approve | reject | request_changes
    note: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class SubstituteProposal(Base):
    """Một lần bố trí người dạy thay cho một ca (ontology §1).

    `teacher_id` là id của User được bố trí. `rank` là thứ tự bố trí trong ca; `reason` và `violations`
    dành cho thuật toán xếp hạng (chưa có), người bố trí chốt tay thì để trống.
    `status` (Quy trình v2, người thay không được từ chối tùy ý):
    assigned -> done (báo hoàn thành) | exemption_requested (xin miễn/đổi, kèm `exemption_reason`);
    exemption_requested -> assigned (giữ phân công) | released (được miễn: đổi người hoặc dạy bù).
    """

    __tablename__ = "substitute_proposals"
    # Mỗi ca chỉ có một bản ghi cho mỗi `rank`: chặn hai người ghi đồng thời cùng tính ra một rank (max + 1)
    __table_args__ = (UniqueConstraint("case_id", "rank", name="uq_substitute_proposals_case_rank"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id"), index=True)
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
