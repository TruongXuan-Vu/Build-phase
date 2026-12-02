"""Trường mẫu cho giao diện v2 (scripts/seed_local_demo.py): đăng nhập được, bốn đơn đúng trạng thái, chạy ngày nào cũng được."""

from datetime import UTC, date, datetime, time

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from scripts import seed_local_demo as seed
from scripts.seed_dev_users import DEV_PASSWORD, seed_dev_users
from src.core import clock
from src.core.approval_config import get_approval_config
from src.core.security import verify_password
from src.db.base import Base
from src.db.models import Case, CasePeriod, SubstituteProposal, TimetableSlot, User
from src.services import cover
from tests.test_cases.conftest import app, client  # noqa: F401  (fixture dùng lại)

API = "/api/v1"


@pytest.fixture
def on(monkeypatch):
    def _on(day: date):
        at = datetime.combine(day, time(9, 30), clock.VN_TZ).astimezone(UTC)
        monkeypatch.setattr(clock, "now", lambda: at)
        monkeypatch.setattr(clock, "today", lambda: day)

    return _on


@pytest.fixture
def engine():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return engine


@pytest.fixture
def session(engine):
    with Session(engine, expire_on_commit=False) as s:
        yield s


def demo_cases(s: Session) -> dict[str, list[Case]]:
    out: dict[str, list[Case]] = {}
    for c in s.scalars(select(Case).where(Case.tenant_id == "demo-school")):
        out.setdefault(c.state, []).append(c)
    return out


@pytest.mark.parametrize(
    "day",
    [
        date(2026, 12, 1),
        date(2026, 12, 3),
        date(2026, 12, 4),
        date(2026, 12, 5),
        date(2026, 12, 6),
        date(2026, 12, 7),
        date(2026, 12, 30),
        date(2027, 2, 17),
        date(2027, 4, 29),
    ],
)
def test_any_day_gives_the_four_cases_in_their_state(session, on, day):
    on(day)
    users, slots, lines = seed.seed_local_demo(session)
    session.commit()
    assert (users, len(lines)) == (45, 4)
    assert slots == sum(len(c["teachers"]) for c in seed.load_fixture()["cells"])

    cases = demo_cases(session)
    assert {k: len(v) for k, v in cases.items()} == {
        "completed": 1, "awaiting_substitute": 1, "awaiting_approval": 1, "substitute_assigned": 1,
    }  # fmt: skip
    assert cases["completed"][0].requester_id == "u-gv21" and cases["completed"][0].date_to < day
    short = cases["awaiting_substitute"][0]
    statuses = [p.status for p in session.scalars(select(CasePeriod).where(CasePeriod.case_id == short.id))]
    assert statuses.count("open") == 1 and "assigned" in statuses and short.date_from > day
    assert cases["awaiting_approval"][0].date_from > day
    assert len({c.date_from for group in cases.values() for c in group}) == 4

    cfg = get_approval_config()
    teacher = seed._Demo(session).teacher
    replies = [i for i in cover.todo(session, teacher) if i.kind == "cover_assignment" and i.needs_reply]
    assert cases["substitute_assigned"][0].id in [i.case_id for i in replies]
    cover.confirm(session, teacher, next(i for i in replies).period.id, cfg)


def test_running_again_adds_nothing(session, on):
    on(date(2026, 12, 3))
    seed.seed_local_demo(session)
    session.commit()
    on(date(2026, 12, 20))
    assert seed.seed_local_demo(session) == (0, 0, [])


def test_the_timetable_starts_with_the_fixture_and_never_ends(session, on):
    on(date(2026, 12, 3))
    seed.seed_local_demo(session)
    rows = session.execute(
        select(TimetableSlot.valid_from, TimetableSlot.valid_to, func.count()).group_by(
            TimetableSlot.valid_from, TimetableSlot.valid_to
        )
    ).all()
    assert [(a, b) for a, b, _ in rows] == [(date(2026, 11, 30), None)]
    pair = session.scalars(select(TimetableSlot).where(TimetableSlot.class_id == "8D", TimetableSlot.period == 8)).all()
    assert {(t.teacher_id, t.subject) for t in pair if t.weekday == 1} == {
        ("u-gv26", "Lịch sử và Địa lí"),
        ("u-gv39", "Lịch sử và Địa lí"),
    }


async def test_the_named_accounts_log_in_with_their_role(client, session, on):  # noqa: F811
    on(date(2026, 12, 3))
    seed.seed_local_demo(session)
    session.commit()
    departments = {}
    for role in ("teacher", "dept_head", "principal", "bgh", "admin"):
        r = await client.post(f"{API}/auth/login", json={"email": f"{role}@demo.vn", "password": DEV_PASSWORD})
        assert r.status_code == 200, r.text
        assert r.json()["user"]["role"] == role
        departments[role] = r.json()["user"]["department"]
    assert departments["teacher"] == departments["dept_head"] == "Ngữ văn"
    other = session.scalars(select(User).where(User.email == "gv07@demo.vn")).one()
    assert other.role == "dept_head" and verify_password(other.password_hash, DEV_PASSWORD)


def test_the_planned_substitute_of_the_waiting_case_has_not_been_told(session, on):
    on(date(2026, 12, 3))
    seed.seed_local_demo(session)
    waiting = demo_cases(session)["awaiting_approval"][0]
    statuses = session.scalars(select(SubstituteProposal.status).where(SubstituteProposal.case_id == waiting.id)).all()
    assert statuses and set(statuses) == {"planned"}


def test_a_database_with_the_other_demo_accounts_is_refused(session, on):
    on(date(2026, 12, 3))
    seed_dev_users(session)
    with pytest.raises(SystemExit, match="DB riêng"):
        seed.seed_local_demo(session)


def test_refuses_to_run_in_production(monkeypatch, capsys):
    class _Prod:
        app_env = "production"

    monkeypatch.setattr(seed, "get_settings", lambda: _Prod())
    assert seed.main() == 1
    assert "production" in capsys.readouterr().err
