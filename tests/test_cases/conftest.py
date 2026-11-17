"""Fixture cho test API (Quy trình v2): app thật + SQLite trong bộ nhớ + người dùng hai tenant, hai cơ sở, hai tổ."""

from datetime import timedelta

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from src.core import clock
from src.core.security import create_access_token, hash_password
from src.db.base import Base, get_session
from src.db.models import Campus, Delegation, User

_HASH = hash_password("mat-khau-test")

# id -> (tenant, role, department, campus_id)
USERS = {
    # tenant t1: cơ sở A có tổ Toán và Văn; cơ sở B có một giáo viên tổ Toán
    "u-teacher": ("t1", "teacher", "Toán", "campus-a"),
    "u-teacher2": ("t1", "teacher", "Toán", "campus-a"),
    "u-teacher-van": ("t1", "teacher", "Văn", "campus-a"),
    "u-teacher-b": ("t1", "teacher", "Toán", "campus-b"),
    "u-head": ("t1", "dept_head", "Toán", "campus-a"),
    "u-head-van": ("t1", "dept_head", "Văn", "campus-a"),
    "u-head-nodept": ("t1", "dept_head", None, "campus-a"),
    "u-principal": ("t1", "principal", None, None),
    "u-bgh-a": ("t1", "bgh", None, "campus-a"),
    "u-bgh-a2": ("t1", "bgh", None, "campus-a"),
    "u-bgh-b": ("t1", "bgh", None, "campus-b"),
    "u-admin": ("t1", "admin", None, None),
    # tenant t2
    "u-teacher-t2": ("t2", "teacher", "Toán", "campus-t2"),
    "u-head-t2": ("t2", "dept_head", "Toán", "campus-t2"),
    "u-principal-t2": ("t2", "principal", None, None),
    "u-bgh-t2": ("t2", "bgh", None, "campus-t2"),
}

CAMPUSES = [("campus-a", "t1", "Cơ sở A"), ("campus-b", "t1", "Cơ sở B"), ("campus-t2", "t2", "Cơ sở t2")]


@pytest.fixture
def engine():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        s.add_all(Campus(id=cid, tenant_id=t, name=name) for cid, t, name in CAMPUSES)
        s.flush()
        s.add_all(
            User(
                id=uid,
                tenant_id=t,
                email=f"{uid}@x.vn",
                name=uid,
                role=r,
                department=d,
                campus_id=c,
                password_hash=_HASH,
            )
            for uid, (t, r, d, c) in USERS.items()
        )
        s.commit()
    return engine


@pytest.fixture
def app(engine):
    from src.main import app

    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def _session():
        with factory() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    yield app
    app.dependency_overrides.clear()


@pytest.fixture
def auth():
    def _headers(user_id: str) -> dict:
        tenant, role = USERS[user_id][:2]
        token = create_access_token(user_id=user_id, tenant_id=tenant, role=role)
        return {"Authorization": f"Bearer {token}"}

    return _headers


@pytest_asyncio.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
def grant(engine):
    """Cấp ủy quyền trực tiếp vào DB (để dựng cả trường hợp đã hết hạn hoặc bị thu hồi). Trả về id."""

    def _grant(
        delegate="u-bgh-a", campus="campus-a", start=-1, end=30, revoked=False, tenant="t1", principal="u-principal"
    ):
        today = clock.today()
        with Session(engine) as s:
            d = Delegation(
                id=f"d-{delegate}-{campus}-{start}-{end}-{int(revoked)}",
                tenant_id=tenant,
                principal_id=principal,
                delegate_id=delegate,
                campus_id=campus,
                valid_from=today + timedelta(days=start),
                valid_to=today + timedelta(days=end),
                revoked_at=clock.now() if revoked else None,
            )
            s.add(d)
            s.commit()
            return d.id

    return _grant
