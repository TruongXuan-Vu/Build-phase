"""Kiểm tra .github/workflows/ci.yml."""

from pathlib import Path

import pytest
import yaml

CI = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"


@pytest.fixture(scope="module")
def ci() -> dict:
    return yaml.safe_load(CI.read_text(encoding="utf-8"))


def triggers(ci: dict) -> dict:
    # YAML 1.1 đọc khóa `on` thành True (boolean)
    return ci["on"] if "on" in ci else ci[True]


def run_steps(job: dict) -> list[str]:
    return [s["run"] for s in job["steps"] if "run" in s]


def test_pull_requests_to_develop_and_main_are_checked(ci):
    assert set(triggers(ci)["pull_request"]["branches"]) == {"main", "develop"}
    assert {"main", "develop"} <= set(triggers(ci)["push"]["branches"])


def test_backend_job_uses_python_312_and_lints_migrations(ci):
    steps = ci["jobs"]["lint-and-test"]["steps"]
    python = next(s for s in steps if str(s.get("uses", "")).startswith("actions/setup-python"))
    assert str(python["with"]["python-version"]) == "3.12"
    assert any(
        r.startswith("ruff check") and "migrations/" in r and "src/" in r
        for r in run_steps(ci["jobs"]["lint-and-test"])
    )
    assert any(r.startswith("pytest") for r in run_steps(ci["jobs"]["lint-and-test"]))


def test_backend_job_gives_the_postgres_tests_a_database(ci):
    """Thiếu P069_TEST_PG_URL thì test khóa, test hai tiến trình và test chỉ đọc bị bỏ qua mà CI vẫn xanh."""
    job = ci["jobs"]["lint-and-test"]
    url = next(s for s in job["steps"] if str(s.get("run", "")).startswith("pytest"))["env"]["P069_TEST_PG_URL"]
    pg = job["services"]["postgres"]["env"]
    assert url == f"postgresql+psycopg://{pg['POSTGRES_USER']}:{pg['POSTGRES_PASSWORD']}@127.0.0.1:5432/{pg['POSTGRES_DB']}"


def test_ui_job_installs_tests_and_builds_from_the_lockfile(ci):
    job = ci["jobs"]["ui-v2"]
    folder = job["defaults"]["run"]["working-directory"]
    assert folder == "prototype/ui-v2"
    assert run_steps(job) == ["npm ci", "npm test", "npm run build"]
    node = next(s for s in job["steps"] if str(s.get("uses", "")).startswith("actions/setup-node"))
    assert node["with"]["cache-dependency-path"] == f"{folder}/package-lock.json"
    assert (CI.parents[2] / folder / "package-lock.json").exists()
