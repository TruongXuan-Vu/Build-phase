import pytest
from pydantic import ValidationError

from src.config import Settings


def test_agent_max_iterations_default_matches_env_example():
    assert Settings(_env_file=None).agent_max_iterations == 8


def test_env_example_value_is_accepted(monkeypatch):
    monkeypatch.setenv("AGENT_MAX_ITERATIONS", "8")
    assert Settings(_env_file=None).agent_max_iterations == 8


def test_database_and_redis_defaults_point_to_local_compose():
    s = Settings(_env_file=None)
    assert s.database_url.startswith("postgresql+psycopg://")
    assert s.redis_url.startswith("redis://")


def test_database_url_overridable_by_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@db:5432/x")
    assert Settings(_env_file=None).database_url.endswith("@db:5432/x")


def test_jwt_defaults_and_env_example_values(monkeypatch):
    s = Settings(_env_file=None)
    assert s.jwt_algorithm == "HS256"
    assert s.jwt_expire_minutes == 60
    # Giá trị trong .env.example (JWT_SECRET trống) phải được chấp nhận ở dev
    monkeypatch.setenv("JWT_SECRET", "")
    assert Settings(_env_file=None).app_env != "production"


def test_dev_without_secret_gets_random_secret_per_instance():
    a, b = Settings(_env_file=None), Settings(_env_file=None)
    assert len(a.jwt_secret) >= 32
    assert a.jwt_secret != b.jwt_secret


def test_production_without_secret_refuses_to_start():
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(_env_file=None, app_env="production")


def test_production_rejects_short_secret():
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(_env_file=None, app_env="production", jwt_secret="short")


def test_production_accepts_long_secret():
    s = Settings(_env_file=None, app_env="production", jwt_secret="x" * 32)
    assert s.jwt_secret == "x" * 32


def test_algorithm_none_is_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, jwt_algorithm="none")


def test_expire_minutes_must_be_positive():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, jwt_expire_minutes=0)


def test_blank_cookie_secure_means_auto_so_the_example_env_file_loads(monkeypatch):
    """`.env.example` để `AUTH_COOKIE_SECURE=` trống: chép nguyên sang `.env` thì app vẫn phải khởi động được."""
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "")
    assert Settings(_env_file=None).auth_cookie_secure is None
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "true")
    assert Settings(_env_file=None).auth_cookie_secure is True
    monkeypatch.delenv("AUTH_COOKIE_SECURE")  # biến môi trường thắng file: bỏ đi để đọc đúng giá trị trong file mẫu
    example = Settings(_env_file=".env.example")
    assert example.auth_cookie_secure is None and example.auth_cookie_samesite == "lax"
    assert (example.refresh_expire_hours, example.refresh_max_days, example.auth_cookie_persistent) == (12, 7, False)
