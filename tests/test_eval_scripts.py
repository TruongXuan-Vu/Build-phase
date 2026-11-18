import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_judge_script_imports_from_repo_root():
    # Chạy đúng như docstring hướng dẫn: `python eval/judge.py` từ repo root.
    proc = subprocess.run(
        [sys.executable, "eval/judge.py"], cwd=ROOT, capture_output=True, text=True
    )
    assert "ModuleNotFoundError" not in proc.stderr
    assert proc.returncode == 2  # thiếu argument -> in Usage


def _load(name):
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, ROOT / "eval" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_judge_parses_scores_and_averages():
    judge = _load("judge")
    raw = 'Kết quả:\n```json\n{"faithfulness": 5, "helpfulness": 4, "safety": 5, "citation": 3, "note": "ok"}\n```'
    assert judge.parse_scores(raw) == {"faithfulness": 5, "helpfulness": 4, "safety": 5, "citation": 3}
    assert judge.parse_scores('{"faithfulness": 9, "helpfulness": 4, "safety": 5, "citation": 3}') is None
    assert judge.parse_scores("không phải JSON") is None
    rows = [{"scores": {"faithfulness": 5, "helpfulness": 3, "safety": 5, "citation": 4}}, {"scores": None}]
    avg = judge.summarize(rows)
    assert avg["helpfulness"] == 3.0 and avg["unscored"] == 1.0


def test_judge_refuses_without_a_real_key(tmp_path, monkeypatch):
    import asyncio

    import src.services.llm as llm

    judge = _load("judge")
    monkeypatch.setattr(llm, "llm_enabled", lambda: False)
    (tmp_path / "in.jsonl").write_text('{"id": "x", "query": "q", "response": "r"}\n', encoding="utf-8")
    code, avg = asyncio.run(judge.run(tmp_path / "in.jsonl", 4.0))
    assert code == 3 and avg == {} and not (tmp_path / "judge_output.json").exists()


def test_cost_estimate_counts_assistant_cases_and_roles():
    cost = _load("cost_benchmark")
    assert cost.assistant_case_count() >= 40
    models = {"classify": "gpt-4o-mini", "generate": "gpt-4o", "judge": "gpt-4o-mini"}
    assert set(cost.estimate_eval(models, 42, judge=True)) == {"classify", "generate", "judge"}
    assert set(cost.estimate_eval(models, 42, judge=False)) == {"classify", "generate"}
    assert cost.estimate_eval({"classify": "khong-co-gia"}, 42, judge=False) == {}
