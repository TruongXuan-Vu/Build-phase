"""Fixture cho test /chat: app thật + SQLite trong bộ nhớ + người dùng hai tenant (dùng lại của tests/test_cases)."""

import pytest

from src.services.chat_threads import chat_threads
from tests.test_cases.conftest import app, auth, client, engine, set_today  # noqa: F401  (fixture dùng lại)


@pytest.fixture(autouse=True)
def _empty_chat_threads():
    chat_threads.clear()
    yield
    chat_threads.clear()
