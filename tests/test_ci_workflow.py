"""Kiểm tra .github/workflows/ci.yml (Actions đang không chạy được, nên khẳng định cấu hình bằng test)."""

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


def test_frontend_job_installs_lints_tests_and_builds(ci):
    job = ci["jobs"]["frontend"]
    assert job["defaults"]["run"]["working-directory"] == "frontend"
    runs = run_steps(job)
    for cmd in ("npm ci", "npm run lint", "npm test", "npm run build"):
        assert cmd in runs
    assert runs.index("npm ci") < runs.index("npm run lint") < runs.index("npm test") < runs.index("npm run build")


def test_frontend_job_caches_npm_by_the_lockfile(ci):
    node = next(s for s in ci["jobs"]["frontend"]["steps"] if str(s.get("uses", "")).startswith("actions/setup-node"))
    assert node["with"]["cache"] == "npm"
    assert node["with"]["cache-dependency-path"] == "frontend/package-lock.json"
    assert int(node["with"]["node-version"]) >= 20
    assert (CI.parents[2] / "frontend" / "package-lock.json").exists()
