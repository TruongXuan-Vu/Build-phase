import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from src.config import Settings, get_settings
from src.db.base import get_engine


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgres://u:p@h:5432/db", "postgresql+psycopg://u:p@h:5432/db"),
        ("postgresql://u:p@h:5432/db?sslmode=require", "postgresql+psycopg://u:p@h:5432/db?sslmode=require"),
        ("postgresql+psycopg://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
        ("sqlite:///./x.db", "sqlite:///./x.db"),
    ],
)
def test_database_url_uses_psycopg3(given: str, expected: str) -> None:
    assert Settings(database_url=given, _env_file=None).database_url == expected


def test_a_failed_write_does_not_put_its_values_in_the_error_that_gets_logged(monkeypatch):
    monkeypatch.setattr(get_settings(), "database_url", "sqlite://")
    get_engine.cache_clear()
    try:
        with get_engine().connect() as conn, pytest.raises(OperationalError) as failed:
            conn.execute(text("UPDATE users SET password_hash = :h"), {"h": "$argon2-bi-mat"})
    finally:
        get_engine.cache_clear()
    assert "users" in str(failed.value) and "$argon2-bi-mat" not in str(failed.value)
