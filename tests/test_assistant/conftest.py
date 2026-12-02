"""Fixture cho test Trợ lý (giao diện v2): app thật + SQLite trong bộ nhớ, dùng lại người dùng bịa của tests/test_cases."""

import pytest

from src.services.chat_threads import chat_threads
from tests.test_cases.conftest import (  # noqa: F401  (fixture dùng lại)
    app,
    auth,
    client,
    engine,
    flow,
    new_case,
    set_today,
    timetable,
)


@pytest.fixture(autouse=True)
def _empty_chat_threads():
    chat_threads.clear()
    yield
    chat_threads.clear()
