from datetime import UTC, datetime, timedelta

import pytest
from fastapi import Depends
from sqlalchemy.orm import Session

from src.core.auth import CurrentUser, get_current_user, require_roles, tenant_select
from src.db.base import get_session
from src.db.models import User


@pytest.fixture
def app(make_app):
    def setup(app):
        @app.get("/whoami")
        def whoami(user: CurrentUser = Depends(get_current_user)):
            return {"id": user.id, "tenant_id": user.tenant_id, "role": user.role}

        @app.get("/registrar-only")
        def registrar_only(user: CurrentUser = Depends(require_roles("registrar", "principal"))):
            return {"id": user.id}

        @app.get("/users")
        def users(user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)):
            rows = session.scalars(tenant_select(User, user)).all()
            return sorted(r.id for r in rows)

    return make_app(setup)


async def test_valid_token_returns_current_user(http, app, bearer):
    async with http(app) as c:
        r = await c.get("/whoami", headers=bearer())
    assert r.status_code == 200
    assert r.json() == {"id": "u-teacher", "tenant_id": "t1", "role": "teacher"}


async def test_missing_header_is_401_in_error_format(http, app):
    async with http(app) as c:
        r = await c.get("/whoami")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthenticated"


async def test_non_bearer_scheme_is_401(http, app):
    async with http(app) as c:
        r = await c.get("/whoami", headers={"Authorization": "Basic dTpw"})
    assert r.status_code == 401


async def test_garbage_token_is_401(http, app):
    async with http(app) as c:
        r = await c.get("/whoami", headers={"Authorization": "Bearer abc.def.ghi"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthenticated"


async def test_expired_token_is_401(http, app, bearer):
    old = datetime.now(UTC) - timedelta(days=2)
    async with http(app) as c:
        r = await c.get("/whoami", headers=bearer(now=old))
    assert r.status_code == 401
    assert "hết hạn" in r.json()["error"]["message"]


async def test_token_for_unknown_user_is_401(http, app, bearer):
    async with http(app) as c:
        r = await c.get("/whoami", headers=bearer(user_id="ghost"))
    assert r.status_code == 401


async def test_stale_role_in_token_is_401(http, app, bearer):
    async with http(app) as c:
        r = await c.get("/whoami", headers=bearer(role="principal"))  # DB: teacher
    assert r.status_code == 401


async def test_token_tenant_not_matching_user_is_403(http, app, bearer):
    async with http(app) as c:
        r = await c.get("/whoami", headers=bearer(user_id="u-teacher", tenant_id="t2"))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "forbidden"


async def test_wrong_role_is_403(http, app, bearer):
    async with http(app) as c:
        r = await c.get("/registrar-only", headers=bearer())  # teacher
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "forbidden"


async def test_allowed_role_passes(http, app, bearer):
    async with http(app) as c:
        r = await c.get("/registrar-only", headers=bearer(user_id="u-registrar", role="registrar"))
    assert r.status_code == 200


async def test_unauthenticated_beats_forbidden(http, app):
    async with http(app) as c:
        r = await c.get("/registrar-only")
    assert r.status_code == 401


async def test_tenant_select_only_returns_own_tenant(http, app, bearer):
    async with http(app) as c:
        t1 = await c.get("/users", headers=bearer())
        t2 = await c.get("/users", headers=bearer(user_id="u-other", tenant_id="t2"))
    assert t1.json() == ["u-admin", "u-registrar", "u-teacher"]
    assert t2.json() == ["u-other"]


def test_require_roles_needs_at_least_one_valid_name():
    with pytest.raises(ValueError):
        require_roles()
    with pytest.raises(ValueError):
        require_roles("")


async def test_require_roles_accepts_a_role_name_only_the_pack_knows(http, make_app, bearer, engine):
    def setup(app):
        @app.get("/new-role")
        def new_role(user: CurrentUser = Depends(require_roles("registrar", "vai_tro_moi"))):
            return {"role": user.role}

    with Session(engine) as s:
        s.get(User, "u-teacher").extra_roles = ["vai_tro_moi"]
        s.commit()
    async with http(make_app(setup)) as c:
        allowed = await c.get("/new-role", headers=bearer(role="vai_tro_moi"))
        other = await c.get("/new-role", headers=bearer())
    assert (allowed.status_code, other.status_code) == (200, 403)


async def test_require_roles_denied_gives_a_specific_reason_for_that_role(http, make_app, bearer):
    def setup(app):
        @app.get("/only-teachers")
        def only_teachers(
            user: CurrentUser = Depends(
                require_roles("teacher", denied={"registrar": "Giáo vụ xin nghỉ ngoài hệ thống"})
            ),
        ):
            return {"id": user.id}

    app = make_app(setup)
    async with http(app) as c:
        r = await c.get("/only-teachers", headers=bearer(user_id="u-registrar", role="registrar"))
    assert (r.status_code, r.json()["error"]["message"]) == (403, "Giáo vụ xin nghỉ ngoài hệ thống")
    async with http(app) as c:
        ok = await c.get("/only-teachers", headers=bearer())
    assert ok.status_code == 200
