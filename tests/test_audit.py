import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DatabaseError
from sqlalchemy.orm import Session

from src.db.base import Base
from src.db.models import AuditLog, AuditLogImmutableError
from src.services.audit import list_audit, record_audit


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def test_record_and_list_filters_by_tenant(session):
    record_audit(session, tenant_id="t1", case_id="c1", action="submit", actor_id="u1", pack_version=1)
    record_audit(session, tenant_id="t1", case_id="c1", action="approve", actor_id="u2")
    record_audit(session, tenant_id="t2", case_id="c1", action="submit")
    session.commit()
    rows = list_audit(session, tenant_id="t1", case_id="c1")
    assert [r.action for r in rows] == ["submit", "approve"]
    assert rows[0].at is not None


def test_orm_update_is_blocked(session):
    e = record_audit(session, tenant_id="t1", action="x")
    session.commit()
    e.action = "y"
    with pytest.raises(AuditLogImmutableError):
        session.commit()


def test_orm_delete_is_blocked(session):
    e = record_audit(session, tenant_id="t1", action="x")
    session.commit()
    session.delete(e)
    with pytest.raises(AuditLogImmutableError):
        session.commit()


def test_raw_sql_cannot_bypass_via_db_trigger(session):
    record_audit(session, tenant_id="t1", action="x")
    session.commit()
    with pytest.raises(DatabaseError, match="append-only"):
        session.execute(text("UPDATE audit_log SET action='y'"))
    session.rollback()
    with pytest.raises(DatabaseError, match="append-only"):
        session.execute(text("DELETE FROM audit_log"))


def test_audit_rolls_back_with_business_transaction(session):
    record_audit(session, tenant_id="t1", action="x")
    session.rollback()
    assert session.query(AuditLog).count() == 0
