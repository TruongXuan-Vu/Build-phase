from argon2 import PasswordHasher, extract_parameters

from src.core.security import decode_access_token
from tests.test_auth.conftest import PASSWORD


async def _login(c, email="gv@t1.vn", password=PASSWORD):
    return await c.post("/api/v1/auth/login", json={"email": email, "password": password})


async def test_login_returns_token_and_user(http, real_app):
    async with http(real_app) as c:
        r = await _login(c)
    assert r.status_code == 200
    body = r.json()
    claims = decode_access_token(body["access_token"])
    assert (claims.user_id, claims.tenant_id, claims.role) == ("u-teacher", "t1", "teacher")
    assert body["user"] == {
        "id": "u-teacher",
        "tenant_id": "t1",
        "email": "gv@t1.vn",
        "name": "GV",
        "role": "teacher",
        "roles": [{"role": "teacher", "label": "Giáo viên"}],
        "teacher_id": "tc1",
        "department": "Toán",
        "campus_id": None,
    }
    assert "password" not in r.text and "$argon2" not in r.text


async def test_login_email_is_case_insensitive(http, real_app):
    async with http(real_app) as c:
        r = await _login(c, email="  GV@T1.vn ")
    assert r.status_code == 200


async def test_login_wrong_password_is_401(http, real_app):
    async with http(real_app) as c:
        r = await _login(c, password="sai-mat-khau")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthenticated"
    assert "access_token" not in r.text


async def test_login_unknown_email_gives_same_error_as_wrong_password(http, real_app):
    async with http(real_app) as c:
        wrong_pw = await _login(c, password="sai")
        unknown = await _login(c, email="khong-co@t1.vn")
    assert unknown.status_code == 401
    assert unknown.json() == wrong_pw.json()


async def test_unknown_email_costs_the_same_password_check_as_a_wrong_password(http, real_app, monkeypatch):
    """Bỏ bước băm giả thì email không tồn tại trả lời nhanh hơn hẳn, đủ để dò ai có tài khoản."""
    real_verify = PasswordHasher.verify
    costs = []

    def counting_verify(self, hash, password):
        costs.append(extract_parameters(hash))
        return real_verify(self, hash, password)

    monkeypatch.setattr(PasswordHasher, "verify", counting_verify)
    async with http(real_app) as c:
        await _login(c, password="sai-mat-khau")
        wrong_password = list(costs)
        costs.clear()
        await _login(c, email="khong-co@t1.vn", password="sai-mat-khau")
    assert len(wrong_password) == 1 and costs == wrong_password


async def test_login_missing_fields_is_400_validation_failed(http, real_app):
    async with http(real_app) as c:
        r = await c.post("/api/v1/auth/login", json={"email": "gv@t1.vn"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "validation_failed"
    assert r.json()["error"]["fields"] == ["password"]


async def test_login_ignores_client_supplied_tenant_id(http, real_app):
    async with http(real_app) as c:
        r = await c.post(
            "/api/v1/auth/login", json={"email": "gv@t1.vn", "password": PASSWORD, "tenant_id": "t2"}
        )
        escalate = await c.post("/api/v1/auth/login", json={"email": "gv@t1.vn", "password": PASSWORD, "role": "admin"})
    assert r.json()["user"]["tenant_id"] == "t1"
    assert decode_access_token(r.json()["access_token"]).role == "teacher"
    # vai trò người này không có: 403, không bao giờ cấp token cho vai trò đó
    assert escalate.status_code == 403 and "access_token" not in escalate.text


async def test_me_with_login_token(http, real_app):
    async with http(real_app) as c:
        token = (await _login(c)).json()["access_token"]
        r = await c.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["id"] == "u-teacher"
    assert r.json()["role"] == "teacher"
    assert r.json()["department"] == "Toán"


async def test_me_without_token_is_401(http, real_app):
    async with http(real_app) as c:
        r = await c.get("/api/v1/me")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthenticated"


async def test_me_with_other_tenant_user_returns_that_users_tenant(http, real_app, bearer):
    async with http(real_app) as c:
        r = await c.get("/api/v1/me", headers=bearer(user_id="u-other", tenant_id="t2"))
    assert r.json()["tenant_id"] == "t2"
