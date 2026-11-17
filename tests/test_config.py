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
