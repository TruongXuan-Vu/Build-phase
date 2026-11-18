"""Service ủy quyền: hiệu lực theo ngày (tính cả hai đầu) và nhiều ủy quyền chồng nhau cho cùng một cơ sở."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from src.core.auth import CurrentUser
from src.core.errors import Forbidden, InvalidTransition, NotFound
from src.db.base import Base
from src.db.models import AuditLog, Campus, Delegation, User
from src.services import delegations as svc

TODAY = date(2026, 11, 23)
T = "t1"
REVOKED_AT = datetime(2026, 11, 20, tzinfo=UTC)


def d(delegate="u-bgh", campus="campus-a", start=-1, end=30, principal="u-principal", revoked=False, id_=None):
    return Delegation(
        id=id_ or f"d-{delegate}-{campus}-{principal}-{start}-{end}",
        tenant_id=T,
        principal_id=principal,
        delegate_id=delegate,
        campus_id=campus,
        valid_from=TODAY + timedelta(days=start),
        valid_to=TODAY + timedelta(days=end),
        revoked_at=REVOKED_AT if revoked else None,
    )


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        s.add_all([Campus(id="campus-a", tenant_id=T, name="A"), Campus(id="campus-b", tenant_id=T, name="B")])
        s.add_all(
            User(id=i, tenant_id=T, email=f"{i}@x.vn", name=i, role=r, password_hash="x")
            for i, r in [
                ("u-principal", "principal"),
                ("u-principal2", "principal"),
                ("u-bgh", "bgh"),
                ("u-bgh2", "bgh"),
            ]
        )
        s.commit()
        yield s


def active(session, user="u-bgh", today=TODAY):
    return svc.delegated_campuses(session, user, T, today)


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        (-5, 0, True),  # valid_to = hôm nay: còn hiệu lực (tính cả đầu cuối)
        (0, 5, True),  # valid_from = hôm nay: đã hiệu lực
        (0, 0, True),  # đúng một ngày
        (-5, -1, False),  # hết hạn hôm qua
        (1, 5, False),  # mai mới có hiệu lực
    ],
)
def test_inclusive_window_at_the_boundaries(session, start, end, expected):
    session.add(d(start=start, end=end))
    session.commit()
    assert (active(session) == {"campus-a": "u-principal"}) is expected
    [row] = session.query(Delegation).all()
    assert svc.is_effective(row, TODAY) is expected  # hai hàm cùng một quy tắc


def test_revoked_delegation_never_counts_even_inside_the_window(session):
    session.add(d(start=-1, end=1, revoked=True))
    session.commit()
    assert active(session) == {}


def test_overlapping_delegations_for_one_campus_are_a_union_and_the_earliest_start_is_credited(session):
    """Nhiều ủy quyền hiệu lực cùng cơ sở: chỉ cần một cái là duyệt được (hợp); `acting_for` lấy cái bắt đầu sớm nhất."""
    session.add_all(
        [
            d(principal="u-principal", start=-10, end=5, id_="d-early"),
            d(principal="u-principal2", start=-3, end=30, id_="d-late"),
        ]
    )
    session.commit()
    assert active(session) == {"campus-a": "u-principal"}  # cả hai hiệu lực: ghi nhận cái bắt đầu sớm hơn


def test_overlap_with_same_start_is_decided_by_id_so_the_result_is_stable(session):
    session.add_all(
        [
            d(principal="u-principal2", start=-3, end=9, id_="d-b"),
            d(principal="u-principal", start=-3, end=9, id_="d-a"),
        ]
    )
    session.commit()
    assert active(session) == {"campus-a": "u-principal"}  # d-a đứng trước d-b


def test_when_the_earlier_delegation_expires_the_later_one_takes_over(session):
    session.add_all(
        [
            d(principal="u-principal", start=-10, end=5, id_="d-early"),
            d(principal="u-principal2", start=-3, end=30, id_="d-late"),
        ]
    )
    session.commit()
    assert active(session, today=TODAY + timedelta(days=5)) == {
        "campus-a": "u-principal"
    }  # d-early hết hạn đúng hôm nay
    assert active(session, today=TODAY + timedelta(days=6)) == {"campus-a": "u-principal2"}  # d-early đã hết hạn


def test_an_expired_or_revoked_old_delegation_does_not_block_a_newer_active_one(session):
    session.add_all(
        [
            d(principal="u-principal", start=-40, end=-20, id_="d-old"),
            d(principal="u-principal", start=-10, end=10, revoked=True, id_="d-revoked"),
            d(principal="u-principal2", start=-1, end=10, id_="d-new"),
        ]
    )
    session.commit()
    assert active(session) == {"campus-a": "u-principal2"}


def test_delegations_are_per_campus_and_per_person(session):
    session.add_all(
        [
            d(delegate="u-bgh", campus="campus-a"),
            d(delegate="u-bgh", campus="campus-b", principal="u-principal2"),
            d(delegate="u-bgh2", campus="campus-b"),
        ]
    )
    session.commit()
    assert active(session) == {"campus-a": "u-principal", "campus-b": "u-principal2"}
    assert active(session, "u-bgh2") == {"campus-b": "u-principal"}
    assert svc.delegated_campuses(session, "u-bgh", "t2", TODAY) == {}  # khác tenant


def test_has_any_delegation_includes_expired_and_revoked(session):
    session.add_all([d(start=-40, end=-20), d(campus="campus-b", start=-1, end=1, revoked=True)])
    session.commit()
    assert svc.has_any_delegation(session, "u-bgh", T, "campus-a")
    assert svc.has_any_delegation(session, "u-bgh", T, "campus-b")
    assert not svc.has_any_delegation(session, "u-bgh2", T, "campus-a")


# ---------- thu hồi: an toàn khi đồng thời ----------


def principal(id_="u-principal"):
    return CurrentUser(
        id=id_, tenant_id=T, email=f"{id_}@x.vn", name=id_, role="principal", teacher_id=None, department=None
    )


def revoke_audits(session):
    return list(session.scalars(select(AuditLog).where(AuditLog.action == "delegation.revoke")))


def test_revoking_twice_gives_409_and_a_single_audit_row(session):
    session.add(d(id_="d1"))
    session.commit()
    first = svc.revoke_delegation(session, principal(), "d1")
    session.commit()
    assert first.revoked_at is not None
    with pytest.raises(InvalidTransition, match="đã được thu hồi"):
        svc.revoke_delegation(session, principal(), "d1")
    session.rollback()
    assert len(revoke_audits(session)) == 1


def test_two_concurrent_revokes_only_one_wins_and_writes_one_audit_row(session, monkeypatch):
    """Kẻ thua đã đọc `revoked_at` là NULL, rồi kẻ thắng thu hồi và commit trước khi kẻ thua ghi.

    Dựng đúng thời điểm đó: `clock.now()` được gọi sau khi kẻ thua đọc dòng và ngay trước UPDATE của nó; trong hook, kẻ thắng
    (phiên riêng) thu hồi và commit. UPDATE có điều kiện `revoked_at IS NULL` của kẻ thua không khớp dòng nào."""
    session.add(d(id_="d1"))
    session.commit()
    engine = session.get_bind()
    real_now, raced = svc.clock.now, []

    def now_after_rival_commits():
        if not raced:
            raced.append(True)
            with Session(engine) as rival:
                svc.revoke_delegation(rival, principal("u-principal2"), "d1")
                rival.commit()
        return real_now()

    monkeypatch.setattr(svc.clock, "now", now_after_rival_commits)
    with pytest.raises(InvalidTransition, match="đã được thu hồi"):
        svc.revoke_delegation(session, principal(), "d1")
    session.rollback()
    assert raced  # đã thật sự dựng được tranh chấp

    audits = revoke_audits(session)
    assert [a.actor_id for a in audits] == ["u-principal2"]  # chỉ kẻ thắng; kẻ thua không ghi audit
    assert session.get(Delegation, "d1").revoked_at is not None


def test_revoke_keeps_404_and_403(session):
    session.add(d(id_="d1"))
    session.commit()
    with pytest.raises(NotFound):
        svc.revoke_delegation(session, principal(), "khong-co")
    bgh = CurrentUser(id="u-bgh", tenant_id=T, email="b@x.vn", name="b", role="bgh", teacher_id=None)
    with pytest.raises(Forbidden):
        svc.revoke_delegation(session, bgh, "d1")
    assert session.get(Delegation, "d1").revoked_at is None and not revoke_audits(session)
