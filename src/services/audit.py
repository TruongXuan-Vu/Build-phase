"""Ghi AuditLog. Gọi trong CÙNG giao dịch với thay đổi nghiệp vụ (không tự commit)."""

from __future__ import annotations

from sqlalchemy.orm import Session

import src.db.audit_triggers  # noqa: F401  (đảm bảo trigger được gắn khi create_all)
from src.db.models import AuditLog


def record_audit(
    session: Session,
    *,
    tenant_id: str,
    action: str,
    actor_id: str | None = None,
    case_id: str | None = None,
    tool_result: dict | None = None,
    pack_version: int | None = None,
) -> AuditLog:
    entry = AuditLog(
        tenant_id=tenant_id,
        case_id=case_id,
        actor_id=actor_id,
        action=action,
        tool_result=tool_result,
        pack_version=pack_version,
    )
    session.add(entry)
    session.flush()  # có id ngay, nhưng commit/rollback do giao dịch nghiệp vụ quyết định
    return entry


def list_audit(session: Session, *, tenant_id: str, case_id: str) -> list[AuditLog]:
    """Luôn lọc theo tenant_id (ontology §3)."""
    return (
        session.query(AuditLog)
        .filter(AuditLog.tenant_id == tenant_id, AuditLog.case_id == case_id)
        .order_by(AuditLog.id)
        .all()
    )
