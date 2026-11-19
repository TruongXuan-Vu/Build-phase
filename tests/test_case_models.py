from datetime import date

import pytest
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.db.base import Base
from src.db.models import ApprovalStep, Case, CasePeriod, TimetableSlot, User


@pytest.fixture
def engine():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return engine


def _case(**kw):
    base = {
        "id": "c1",
        "tenant_id": "t1",
        "requester_id": "u1",
        "leave_type": "annual",
        "date_from": date(2026, 11, 23),
        "date_to": date(2026, 11, 24),
        "reason": "Việc gia đình",
    }
    return Case(**{**base, **kw})


def test_case_defaults_follow_ontology(engine):
    with Session(engine) as s:
        s.add(User(id="u1", tenant_id="t1", email="a@x.vn", name="A", role="teacher", password_hash="h"))
        s.add(_case())
        s.commit()
        c = s.get(Case, "c1")
        assert (c.state, c.version, c.urgent) == ("draft", 1, False)
        assert c.created_at is not None
        assert c.date_from == date(2026, 11, 23)


def test_approval_step_roundtrip(engine):
    with Session(engine) as s:
        s.add(User(id="u1", tenant_id="t1", email="a@x.vn", name="A", role="teacher", password_hash="h"))
        s.add(_case())
        s.flush()
        s.add(ApprovalStep(case_id="c1", level=1, approver_id="u1", decision="approve", note=None))
        s.commit()
        step = s.scalars(select(ApprovalStep)).one()
        assert (step.case_id, step.level, step.decision) == ("c1", 1, "approve")
        assert step.decided_at is not None and step.id is not None


def test_tenant_id_and_foreign_keys_are_indexed(engine):
    insp = inspect(engine)
    assert any(i["column_names"] == ["tenant_id"] for i in insp.get_indexes("cases"))
    assert any(i["column_names"] == ["case_id"] for i in insp.get_indexes("approval_steps"))
    fks = {(fk["constrained_columns"][0], fk["referred_table"]) for fk in insp.get_foreign_keys("cases")}
    assert fks == {("requester_id", "users"), ("campus_id", "campuses")}


def test_substitute_proposal_defaults_and_indexes(engine):
    from src.db.models import SubstituteProposal

    with Session(engine) as s:
        s.add_all(
            [
                User(id="u1", tenant_id="t1", email="a@x.vn", name="A", role="teacher", password_hash="h"),
                User(id="u2", tenant_id="t1", email="b@x.vn", name="B", role="teacher", password_hash="h"),
            ]
        )
        s.add(_case())
        s.flush()
        s.add(SubstituteProposal(id="p1", tenant_id="t1", case_id="c1", teacher_id="u2", rank=1))
        s.commit()
        p = s.get(SubstituteProposal, "p1")
        assert (p.status, p.violations, p.reason, p.exemption_reason) == ("assigned", [], None, None)
        assert p.created_at is not None
    insp = inspect(engine)
    cols = {tuple(i["column_names"]) for i in insp.get_indexes("substitute_proposals")}
    assert {("tenant_id",), ("case_id",), ("teacher_id",)} <= cols


def test_campus_delegation_and_campus_columns(engine):
    from datetime import date

    from src.db.models import Campus, Delegation

    with Session(engine) as s:
        s.add(Campus(id="ca", tenant_id="t1", name="Cơ sở A"))
        s.flush()
        s.add_all(
            [
                User(id="p", tenant_id="t1", email="p@x.vn", name="P", role="principal", password_hash="h"),
                User(id="b", tenant_id="t1", email="b@x.vn", name="B", role="bgh", campus_id="ca", password_hash="h"),
            ]
        )
        s.flush()
        s.add(_case(requester_id="b", campus_id="ca"))
        s.add(
            Delegation(
                id="d1", tenant_id="t1", principal_id="p", delegate_id="b", campus_id="ca",
                valid_from=date(2026, 11, 1), valid_to=date(2026, 12, 31),
            )
        )  # fmt: skip
        s.commit()
        d = s.get(Delegation, "d1")
        assert d.revoked_at is None and d.valid_to == date(2026, 12, 31)
        assert s.get(Case, "c1").campus_id == "ca" and s.get(User, "b").campus_id == "ca"
    insp = inspect(engine)
    assert any(i["column_names"] == ["tenant_id"] for i in insp.get_indexes("delegations"))
    assert any(i["column_names"] == ["tenant_id"] for i in insp.get_indexes("campuses"))
    assert any(i["column_names"] == ["campus_id"] for i in insp.get_indexes("cases"))


def test_timetable_slot_weekday_and_period_are_range_checked(engine):
    def slot(**kw):
        base = {
            "id": "s1",
            "tenant_id": "t1",
            "teacher_id": "u1",
            "class_id": "6A",
            "subject": "Toán",
            "weekday": 1,
            "period": 1,
        }
        return TimetableSlot(**{**base, **kw})

    with Session(engine) as s:
        s.add(slot(weekday=6, period=10))  # thứ Bảy, tiết 10: hợp lệ
        s.commit()
    for bad in ({"weekday": 0}, {"weekday": 7}, {"period": 0}):
        with Session(engine) as s:
            s.add(slot(id="bad", **bad))
            with pytest.raises(IntegrityError):
                s.commit()


def test_case_period_defaults_and_unique_slot_per_date(engine):
    with Session(engine) as s:
        s.add(
            TimetableSlot(id="s1", tenant_id="t1", teacher_id="u1", class_id="6A", subject="Toán", weekday=1, period=1)
        )
        s.add(_case())
        s.flush()
        s.add(CasePeriod(id="p1", tenant_id="t1", case_id="c1", date=date(2026, 11, 23), slot_id="s1"))
        s.commit()
        p = s.get(CasePeriod, "p1")
        assert (p.status, p.makeup_date, p.period, p.created_at is not None) == ("open", None, None, True)
        s.add(CasePeriod(id="p2", tenant_id="t1", case_id="c1", date=date(2026, 11, 23), slot_id="s1"))
        with pytest.raises(IntegrityError):  # cùng ca, cùng ngày, cùng tiết thời khóa biểu
            s.commit()
        s.rollback()
        s.add(CasePeriod(id="p3", tenant_id="t1", case_id="c1", date=date(2026, 11, 24), slot_id="s1"))
        s.commit()  # ngày khác thì được
