import csv

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from scripts import add_admin
from src.db.base import Base, get_session
from src.db.models import User
from src.main import app


@pytest.fixture
def school(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'truong.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    monkeypatch.setattr(add_admin, "get_engine", lambda: engine)

    def session():
        with Session(engine) as s:
            yield s

    monkeypatch.setitem(app.dependency_overrides, get_session, session)
    return engine


def run(tmp_path):
    out = tmp_path / "quan_tri.csv"
    return add_admin.main(["--email", "QuanTri@demo.vn", "--name", "Quản trị", "--credentials", str(out)]), out


def test_new_admin_signs_in_with_the_saved_password_and_a_second_run_changes_nothing(school, tmp_path):
    with Session(school) as s:
        s.add(User(id="gv1", tenant_id="truong", email="gv1@demo.vn", name="Giáo viên", role="giao_vien", password_hash="x"))
        s.commit()
    code, out = run(tmp_path)
    assert code == 0
    saved = out.read_text(encoding="utf-8-sig")
    _, (email, _, password) = csv.reader(saved.splitlines())
    r = TestClient(app).post("/api/v1/auth/login", json={"email": email, "password": password})
    assert (r.status_code, r.json()["user"]["role"], r.json()["user"]["tenant_id"]) == (200, "admin", "truong")
    assert run(tmp_path)[0] == 0
    assert out.read_text(encoding="utf-8-sig") == saved


def test_refuses_a_school_that_was_never_loaded(school, tmp_path):
    code, out = run(tmp_path)
    assert code == 1 and not out.exists()
    with Session(school) as s:
        assert s.scalar(select(func.count()).select_from(User)) == 0
