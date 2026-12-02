"""Fixture dùng chung cho test xác thực: DB SQLite trong bộ nhớ + dữ liệu hai tenant."""

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from src.core.errors import register_error_handlers
from src.core.security import create_access_token, hash_password, new_login
from src.db.base import Base, get_session
from src.db.models import User

PASSWORD = "mat-khau-test"
_HASH = hash_password(PASSWORD)  # băm một lần cho nhanh


@pytest.fixture
def engine():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        s.add_all(
            [
                User(id="u-teacher", tenant_id="t1", email="gv@t1.vn", name="GV", role="teacher", teacher_id="tc1", department="Toán", password_hash=_HASH),
                User(id="u-registrar", tenant_id="t1", email="gvu@t1.vn", name="GVu", role="registrar", password_hash=_HASH),
                User(id="u-other", tenant_id="t2", email="gv@t2.vn", name="GV2", role="teacher", password_hash=_HASH),
            ]
        )  # fmt: skip
        s.commit()
    return engine


@pytest.fixture
def make_app(engine):
    """Tạo FastAPI với DB test; route tự khai báo thêm qua callback."""

    def _make(setup=None) -> FastAPI:
        app = FastAPI()
        register_error_handlers(app)
        factory = sessionmaker(bind=engine, expire_on_commit=False)

        def _session():
            with factory() as s:
                yield s

        app.dependency_overrides[get_session] = _session
        if setup:
            setup(app)
        return app

    return _make


@pytest.fixture
def token_for():
    def _token(user_id="u-teacher", tenant_id="t1", role="teacher", now=None) -> str:
        return create_access_token(user_id=user_id, tenant_id=tenant_id, role=role, login=new_login(now), now=now)

    return _token


@pytest.fixture
def bearer(token_for):
    def _headers(**kw) -> dict:
        return {"Authorization": f"Bearer {token_for(**kw)}"}

    return _headers


@pytest_asyncio.fixture
async def http():
    """Trả hàm mở client cho một app: `async with http(app) as c:`."""

    def _open(app: FastAPI) -> AsyncClient:
        return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")

    return _open


@pytest.fixture
def real_app(engine):
    """App thật (src.main) nhưng dùng DB SQLite của test."""
    from src.main import app

    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def _session():
        with factory() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    yield app
    app.dependency_overrides.pop(get_session, None)
