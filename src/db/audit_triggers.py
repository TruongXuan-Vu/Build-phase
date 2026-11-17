"""Trigger chặn UPDATE/DELETE trên audit_log ở tầng DB (Postgres và SQLite)."""

from __future__ import annotations

from sqlalchemy import DDL, event

from src.db.models import AuditLog

_PG_FUNC = DDL(
    """
    CREATE OR REPLACE FUNCTION audit_log_immutable() RETURNS trigger AS $$
    BEGIN
        RAISE EXCEPTION 'audit_log is append-only';
    END;
    $$ LANGUAGE plpgsql
    """
)
_PG_TRIGGER = DDL(
    "CREATE TRIGGER audit_log_no_change BEFORE UPDATE OR DELETE ON audit_log "
    "FOR EACH ROW EXECUTE FUNCTION audit_log_immutable()"
)
_PG_TRUNCATE = DDL(
    "CREATE TRIGGER audit_log_no_truncate BEFORE TRUNCATE ON audit_log "
    "FOR EACH STATEMENT EXECUTE FUNCTION audit_log_immutable()"
)
_SQLITE_UPDATE = DDL(
    "CREATE TRIGGER audit_log_no_update BEFORE UPDATE ON audit_log "
    "BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END"
)
_SQLITE_DELETE = DDL(
    "CREATE TRIGGER audit_log_no_delete BEFORE DELETE ON audit_log "
    "BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END"
)


def install_ddl_events() -> None:
    """Gắn trigger vào lần `create_all` (dùng trong test).

    Migration 0001 giữ bản SQL riêng (migration phải đóng băng); khi đổi trigger ở đây
    phải thêm migration mới tương ứng.
    """
    t = AuditLog.__table__
    event.listen(t, "after_create", _PG_FUNC.execute_if(dialect="postgresql"))
    event.listen(t, "after_create", _PG_TRIGGER.execute_if(dialect="postgresql"))
    event.listen(t, "after_create", _PG_TRUNCATE.execute_if(dialect="postgresql"))
    event.listen(t, "after_create", _SQLITE_UPDATE.execute_if(dialect="sqlite"))
    event.listen(t, "after_create", _SQLITE_DELETE.execute_if(dialect="sqlite"))


install_ddl_events()
