import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.db.base import Base
from src.db.models import User


@pytest.fixture
def engine():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return engine


def _user(**kw):
    base = {"id": "u1", "tenant_id": "t1", "email": "a@x.vn", "name": "A", "role": "teacher", "password_hash": "h"}
    return User(**{**base, **kw})


def test_user_roundtrip_and_teacher_id_nullable(engine):
    with Session(engine) as s:
        s.add_all([_user(), _user(id="u2", email="b@x.vn", role="registrar", teacher_id="tc1")])
        s.commit()
        assert s.get(User, "u1").teacher_id is None
        assert s.get(User, "u2").teacher_id == "tc1"


def test_role_is_free_form_not_enum(engine):
    with Session(engine) as s:
        s.add(_user(role="vai_tro_chua_chot"))
        s.commit()
        assert s.get(User, "u1").role == "vai_tro_chua_chot"


def test_email_is_unique_across_tenants(engine):
    with Session(engine) as s:
        s.add(_user())
        s.add(_user(id="u2", tenant_id="t2"))
        with pytest.raises(IntegrityError):
            s.commit()


def test_tenant_id_is_indexed_like_audit_log(engine):
    idx = inspect(engine).get_indexes("users")
    assert any(i["column_names"] == ["tenant_id"] for i in idx)
    assert any(i["column_names"] == ["email"] and i["unique"] for i in idx)


def test_department_comment_says_the_head_assigns_substitutes_not_approves():
    import inspect

    from src.db import models

    source = inspect.getsource(models.User)
    assert "Tổ trưởng chỉ thấy và bố trí người thay cho đơn cùng tổ" in source
    assert "thấy/duyệt" not in source  # tổ trưởng không duyệt đơn (Quy trình v2)
