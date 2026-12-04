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
from src.db.datachange_models import DataChange  # noqa: F401


def _now() -> datetime:
    return datetime.now(UTC)


class Campus(Base):
    __tablename__ = "campuses"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(200))


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(32))
    teacher_id: Mapped[str | None] = mapped_column(String(64))
    department: Mapped[str | None] = mapped_column(String(64))
    campus_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("campuses.id"), index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    extra_roles: Mapped[list | None] = mapped_column(JSON)
    password_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def all_roles(self) -> list[str]:
        return list(dict.fromkeys([self.role, *(r for r in (self.extra_roles or []) if isinstance(r, str) and r)]))


class RevokedLogin(Base):
    __tablename__ = "revoked_logins"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginFailure(Base):
    __tablename__ = "login_failures"
    __table_args__ = (Index("ix_login_failures_name_at", "login_name", "at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    login_name: Mapped[str] = mapped_column(Text)
    address: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    requester_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), index=True)
    campus_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("campuses.id"), index=True)
    leave_type: Mapped[str] = mapped_column(String(32))
    date_from: Mapped[date] = mapped_column(Date)
    date_to: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(Text)
    urgent: Mapped[bool] = mapped_column(Boolean, default=False)
    state: Mapped[str] = mapped_column(String(32), default="draft")
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    approver_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("users.id"))
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(Text)


class ApprovalStep(Base):
    __tablename__ = "approval_steps"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id"), index=True)
    level: Mapped[int] = mapped_column(Integer)
    approver_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"))
    decision: Mapped[str] = mapped_column(String(32))
    note: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class TimetableSlot(Base):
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
    __tablename__ = "case_periods"
    __table_args__ = (
        UniqueConstraint("case_id", "date", "slot_id", name="uq_case_periods_case_date_slot"),
        Index("ix_case_periods_date_period", "date", "period"),
        Index(
            "uq_case_periods_class_makeup_slot",
            "tenant_id",
            "class_id",
            "makeup_date",
            "makeup_period",
            unique=True,
            postgresql_where=text("status = 'makeup' AND makeup_period IS NOT NULL"),
            sqlite_where=text("status = 'makeup' AND makeup_period IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id"), index=True)
    date: Mapped[dt.date] = mapped_column(Date)
    slot_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("timetable_slots.id"))
    class_id: Mapped[str | None] = mapped_column(String(32))
    subject: Mapped[str | None] = mapped_column(String(64))
    period: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(24), default="open")
    makeup_date: Mapped[dt.date | None] = mapped_column(Date)
    makeup_period: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    held: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))


class LessonHandover(Base):
    __tablename__ = "lesson_handovers"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id"), index=True)
    case_period_id: Mapped[str] = mapped_column(String(64), ForeignKey("case_periods.id"), unique=True)
    lesson_title: Mapped[str | None] = mapped_column(String(300))
    content: Mapped[str | None] = mapped_column(Text)
    homework: Mapped[str | None] = mapped_column(Text)
    remarks: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(16), default="manual")
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"))
    updated_by: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class SubstituteProposal(Base):
    __tablename__ = "substitute_proposals"
    __table_args__ = (
        UniqueConstraint("case_period_id", "rank", name="uq_substitute_proposals_period_rank"),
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
    respond_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decline_reason: Mapped[str | None] = mapped_column(Text)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    case_id: Mapped[str | None] = mapped_column(String(64), index=True)
    actor_id: Mapped[str | None] = mapped_column(String(64))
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
