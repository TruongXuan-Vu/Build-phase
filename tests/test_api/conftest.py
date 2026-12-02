"""Fixture cho test /chat: app thật + SQLite trong bộ nhớ + người dùng hai tenant (dùng lại của tests/test_cases)."""


from tests.test_cases.conftest import app, auth, client, engine, set_today  # noqa: F401  (fixture dùng lại)
