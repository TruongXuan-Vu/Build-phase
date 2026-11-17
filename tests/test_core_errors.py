import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

from src.core.errors import (
    ApiError,
    Forbidden,
    InvalidTransition,
    NotFound,
    ValidationFailed,
    VersionConflict,
    register_error_handlers,
)
from src.core.versioning import check_version, next_version, parse_if_match


def _app() -> FastAPI:
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/conflict")
    async def conflict():
        raise VersionConflict("lệch")

    @app.get("/forbidden")
    async def forbidden():
        raise Forbidden("sai vai trò")

    @app.get("/boom")
    async def boom():
        raise RuntimeError("secret detail")

    @app.get("/http/{status}")
    async def http_error(status: int):
        raise HTTPException(status, detail="chi-tiet-noi-bo")

    @app.get("/need/{n}")
    async def need(n: int):
        return {"n": n}

    return app


@pytest.fixture
async def c():
    async with AsyncClient(transport=ASGITransport(app=_app(), raise_app_exceptions=False), base_url="http://t") as cl:
        yield cl


@pytest.mark.parametrize(
    ("cls", "status", "code"),
    [
        (ValidationFailed, 400, "validation_failed"),
        (Forbidden, 403, "forbidden"),
        (NotFound, 404, "not_found"),
        (VersionConflict, 409, "version_conflict"),
        (InvalidTransition, 409, "invalid_transition"),
    ],
)
def test_error_classes_match_contract(cls, status, code):
    e = cls("x")
    assert (e.status_code, e.code) == (status, code)
    assert e.to_body() == {"error": {"code": code, "message": "x"}}


def test_fields_included_only_when_present():
    assert ApiError("m", fields=["a"]).to_body()["error"]["fields"] == ["a"]


async def test_api_error_response(c):
    r = await c.get("/conflict")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "version_conflict"


async def test_validation_error_is_400_with_fields(c):
    r = await c.get("/need/abc")
    assert r.status_code == 400
    assert r.json()["error"]["fields"] == ["n"]


async def test_unknown_route_uses_error_format(c):
    r = await c.get("/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


async def test_unhandled_does_not_leak_details(c):
    r = await c.get("/boom")
    assert r.status_code == 500
    assert "secret" not in r.text
    assert r.json()["error"]["code"] == "internal_error"


@pytest.mark.parametrize("status", [500, 502, 503])
async def test_http_exception_5xx_is_masked_and_logged(c, status, caplog):
    with caplog.at_level("ERROR", logger="src.core.errors"):
        r = await c.get(f"/http/{status}")
    assert r.status_code == status
    assert "chi-tiet-noi-bo" not in r.text
    assert r.json() == {"error": {"code": "internal_error", "message": "Lỗi hệ thống"}}
    assert "chi-tiet-noi-bo" in caplog.text


@pytest.mark.parametrize(("status", "code"), [(400, "validation_failed"), (404, "not_found"), (418, "error")])
async def test_http_exception_below_500_keeps_message(c, status, code):
    r = await c.get(f"/http/{status}")
    assert r.status_code == status
    assert r.json() == {"error": {"code": code, "message": "chi-tiet-noi-bo"}}


async def test_api_error_503_keeps_message():
    from src.core.errors import LlmUnavailable

    app = FastAPI()
    register_error_handlers(app)

    @app.get("/llm")
    async def llm():
        raise LlmUnavailable("LLM tạm thời không dùng được")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as cl:
        r = await cl.get("/llm")
    assert r.status_code == 503
    assert r.json()["error"] == {"code": "llm_unavailable", "message": "LLM tạm thời không dùng được"}


def test_check_version():
    check_version(3, 3)
    with pytest.raises(VersionConflict):
        check_version(3, 2)
    assert next_version(3) == 4


@pytest.mark.parametrize(("header", "expected"), [("3", 3), ('"7"', 7), (" 12 ", 12)])
def test_parse_if_match_ok(header, expected):
    assert parse_if_match(header) == expected


@pytest.mark.parametrize("header", [None, "", "abc", "-1"])
def test_parse_if_match_rejects(header):
    with pytest.raises(ValidationFailed):
        parse_if_match(header)
