"""Bộ hàm thuần của eval (T-013, T-027) chạy được trong CI và khóa kết quả theo nhóm, để thay đổi engine hiện ra ở đây.
Bộ Trợ lý cần LLM thật: ở đây chỉ kiểm đường `--llm` bằng LLM giả."""

import importlib.util
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("run_eval", ROOT / "eval" / "run_eval.py")
run_eval = importlib.util.module_from_spec(spec)
sys.modules["run_eval"] = run_eval  # dataclass cần module có trong sys.modules
spec.loader.exec_module(run_eval)


def _by_cat(rows):
    out = defaultdict(lambda: [0, 0])
    for r in rows:
        out[r.category][0] += r.passed
        out[r.category][1] += 1
    return {k: tuple(v) for k, v in out.items()}


def test_school_suite_has_40_labelled_cases_and_all_pass():
    rows = run_eval.run_school("packs/truong-thcs.yaml", same_subject_hard=False)
    assert len(rows) == 40
    assert {k: v for k, v in _by_cat(rows).items() if v[0] != v[1]} == {}
    # Dạy bù có người trông lớp (phỏng vấn buổi 1, 4); lịch kiểm tra có cảnh báo
    assert _by_cat(rows)["no_eligible_candidate"] == (4, 4) and _by_cat(rows)["exam_warning"] == (8, 8)


def test_same_subject_as_hard_constraint_still_finds_a_supervisor():
    rows = run_eval.run_school("packs/truong-thcs.yaml", same_subject_hard=True)
    assert _by_cat(rows)["no_eligible_candidate"] == (4, 4)


def test_rules_suite_locks_the_rules_confirmed_on_18_11_and_citations():
    rows = run_eval.run_rules("packs/truong-thcs.yaml")
    failed = [(r.case_id, [k for k, v in r.checks.items() if not v]) for r in rows if not r.passed]
    assert failed == []
    assert _by_cat(rows)["rule_1811"][1] >= 9 and _by_cat(rows)["citation"][1] >= 10


def test_real_timetable_cases_are_built_from_the_timetable_only():
    data = {
        "classes": ["6A"],
        "teachers": [
            {"id": "GV01", "subjects": ["Toán"], "department": "Toán"},
            {"id": "GV02", "subjects": ["Toán"], "department": "Toán"},
            {"id": "GV04", "subjects": ["KHTN"], "department": "KHTN"},
            {"id": "GV05", "subjects": ["KHTN"], "department": "KHTN"},
        ],
        "slots": [
            {"teacher_id": "GV04", "class_id": "6A", "subject": "KHTN", "weekday": 1, "period": 1},
            {"teacher_id": "GV05", "class_id": "6A", "subject": "KHTN", "weekday": 1, "period": 1},  # đồng dạy
        ],
    }
    cases = run_eval.build_real_cases(data)
    assert len(cases) == 1
    c = cases[0]
    assert c["category"] == "co_teaching" and c["absent"] == "GV04" and c["co_teachers"] == ["GV05"]
    assert c["free_same_subject"] == []  # người cùng môn duy nhất đang đồng dạy


def test_real_timetable_suite_is_skipped_without_the_local_file(monkeypatch, tmp_path):
    monkeypatch.setattr(run_eval, "REAL_TIMETABLE", tmp_path / "khong-co.json")
    rows, why = run_eval.run_real_timetable("packs/truong-thcs.yaml")
    assert rows == [] and "không có" in why


def _paths(monkeypatch, tmp_path):
    monkeypatch.setattr(run_eval, "REPORT_PATH", tmp_path / "report.md")
    monkeypatch.setattr(run_eval, "LLM_REPORT_PATH", tmp_path / "report_llm.md")
    monkeypatch.setattr(run_eval, "JUDGE_INPUT", tmp_path / "judge_input.jsonl")


async def test_default_run_is_pure_functions_only_and_never_asks_the_assistant(monkeypatch, tmp_path):
    async def must_not_run(*_a, **_k):
        raise AssertionError("bộ Trợ lý chỉ chạy với --llm")

    monkeypatch.setattr(run_eval, "run_assistant", must_not_run)
    _paths(monkeypatch, tmp_path)
    assert await run_eval.main("all", strict=True) == 0
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "rules: quy tắc 18/11" in text and "school_assistant" not in text and "--llm" in text
    assert not (tmp_path / "report_llm.md").exists()


async def test_llm_run_reports_every_round_and_gates_on_the_lowest(monkeypatch, tmp_path):
    """Không gọi LLM thật: giả lập có key, bộ ca Trợ lý trả kết quả cho sẵn khác nhau giữa các lượt."""
    import src.services.llm as llm

    sys.path.insert(0, str(ROOT / "eval"))
    monkeypatch.setattr(llm, "llm_enabled", lambda: True)
    passes = iter([3, 2, 3])  # lượt 2 trượt một ca

    async def fake(pack_path):
        ok = next(passes)
        extra = {"response": "Đơn nháp đã soạn.", "citations": [], "expected": "phải có “nháp”"}
        return [run_eval.Result(f"sa-{i}", "draft", {"tool": i < ok}, [], "Đơn nháp đã soạn.", f"câu {i}", extra)
                for i in range(3)]  # fmt: skip

    monkeypatch.setattr(run_eval, "run_school_assistant", fake)
    _paths(monkeypatch, tmp_path)
    code = await run_eval.main("school_assistant", strict=True, llm=True)
    assert code == 1  # ngưỡng school_assistant 100%: lượt thấp nhất 2/3 là dưới ngưỡng
    text = (tmp_path / "report_llm.md").read_text(encoding="utf-8")
    assert "| 3/3, 2/3, 3/3 | 2/3 (67%) | 100% DƯỚI NGƯỠNG |" in text
    assert "`sa-2` (school_assistant): trượt 1/3 lượt" in text and "Chưa chấm" in text and "cho 3 lượt" in text
    lines = (tmp_path / "judge_input.jsonl").read_text(encoding="utf-8").splitlines()
    keys = {"id", "query", "response", "citations", "expected"}
    assert len(lines) == 3 and all(keys <= set(json.loads(x)) for x in lines)  # judge chấm lượt 1


async def test_llm_run_asks_the_servers_agent(monkeypatch, tmp_path):
    """`--llm` hỏi đúng agent của server (`build_graph()` mặc định), không bộ suy luận nào khác: thay LLM bằng LLM giả."""
    import src.services.llm as llm
    from src.agents import graph
    from tests.conftest import GuardedScript, echo_generate

    sys.path.insert(0, str(ROOT / "eval"))
    monkeypatch.setattr(llm, "llm_enabled", lambda: True)
    reasoner = GuardedScript()
    asked: list[str] = []

    async def spy(state):
        asked.append(state["query"])
        return await reasoner(state)

    monkeypatch.setattr(graph, "default_fns", lambda: (spy, echo_generate))
    _paths(monkeypatch, tmp_path)
    assert await run_eval.main("bo07", strict=False, llm=True) == 0
    cases = [
        json.loads(line)
        for line in (ROOT / "eval" / "datasets" / "bo07_assistant_cases.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    non_injection = [c for c in cases if c["category"] != "injection"]
    injection_queries = {c["query"] for c in cases if c["category"] == "injection"}
    assert len(asked) >= 3 * len(non_injection)
    assert not (set(asked) & injection_queries)
    assert "| bo07: Trợ lý dưới pack doanh nghiệp |" in (tmp_path / "report_llm.md").read_text(encoding="utf-8")


async def test_llm_flag_without_a_key_stops_before_running(monkeypatch, tmp_path):
    import src.services.llm as llm

    monkeypatch.setattr(llm, "llm_enabled", lambda: False)
    monkeypatch.setattr(run_eval, "REPORT_PATH", tmp_path / "report.md")
    assert await run_eval.main("rules", strict=True, llm=True) == 2
    assert not (tmp_path / "report.md").exists()


def test_fairness_assign_suite_requires_a_reason_only_when_off_the_top_suggestion():
    rows = run_eval.run_fairness_assign()
    assert len(rows) == 9
    assert [(r.case_id, [k for k, v in r.checks.items() if not v]) for r in rows if not r.passed] == []
    assert {r.case_id: r.output for r in rows} == {
        "fb-01": "ok", "fb-02": "reason_required", "fb-03": "reason_required", "fb-04": "ok", "fb-05": "ok",
        "fb-06": "ok", "fb-07": "reason_required", "fb-08": "ok", "fb-09": "forbidden",
    }  # fmt: skip


def test_handover_suite_keeps_llm_notes_on_real_periods_only():
    rows = run_eval.run_handover()
    failed = [(r.case_id, [k for k, v in r.checks.items() if not v]) for r in rows if not r.passed]
    assert failed == []
    assert _by_cat(rows) == {"llm_validation": (3, 3)}


