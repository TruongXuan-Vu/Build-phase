"""Eval offline (T-013, T-027) chạy được trong CI và khóa kết quả theo nhóm, để thay đổi engine/agent hiện ra ở đây."""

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


async def test_school_assistant_suite_passes_offline(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    rows = await run_eval.run_school_assistant("packs/truong-thcs.yaml", online=False)
    assert 15 <= len(rows) <= 25
    failed = [(r.case_id, [k for k, v in r.checks.items() if not v]) for r in rows if not r.passed]
    assert failed == []
    cats = set(_by_cat(rows))
    assert {"draft", "my_periods", "suggest", "policy", "write_refusal", "injection", "scope", "rule_1811"} <= cats
    assert all(r.query and "response" in r.extra for r in rows)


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


async def test_llm_run_writes_a_separate_comparison_report(monkeypatch, tmp_path):
    """Không gọi LLM thật: giả lập có key, cho lượt 'LLM' dùng lại luật offline, kiểm báo cáo và judge_input."""
    import src.services.llm as llm

    sys.path.insert(0, str(ROOT / "eval"))
    monkeypatch.setattr(llm, "llm_enabled", lambda: True)
    real = run_eval.run_school_assistant

    async def fake(pack_path, *, online):
        return await real(pack_path, online=False)

    monkeypatch.setattr(run_eval, "run_school_assistant", fake)
    monkeypatch.setattr(run_eval, "REPORT_PATH", tmp_path / "report.md")
    monkeypatch.setattr(run_eval, "LLM_REPORT_PATH", tmp_path / "report_llm.md")
    monkeypatch.setattr(run_eval, "JUDGE_INPUT", tmp_path / "judge_input.jsonl")
    code = await run_eval.main("school_assistant", strict=True)
    assert code == 0
    assert "offline, tất định" in (tmp_path / "report.md").read_text(encoding="utf-8")
    text = (tmp_path / "report_llm.md").read_text(encoding="utf-8")
    assert "| Bộ | Offline | LLM |" in text and "Chi phí ước tính" in text and "Chưa chấm" in text
    lines = (tmp_path / "judge_input.jsonl").read_text(encoding="utf-8").splitlines()
    keys = {"id", "query", "response", "citations", "expected"}
    assert len(lines) >= 15 and all(keys <= set(json.loads(x)) for x in lines)


async def test_llm_flag_without_a_key_stops_before_running(monkeypatch, tmp_path):
    import src.services.llm as llm

    monkeypatch.setattr(llm, "llm_enabled", lambda: False)
    monkeypatch.setattr(run_eval, "REPORT_PATH", tmp_path / "report.md")
    assert await run_eval.main("rules", strict=True, force_llm=True) == 2
    assert not (tmp_path / "report.md").exists()


async def test_bo07_assistant_suite_passes_offline(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    rows = await run_eval.run_bo07("packs/bo07.yaml", online=False)
    assert len(rows) == 20
    failed = [(r.case_id, [k for k, v in r.checks.items() if not v]) for r in rows if not r.passed]
    assert failed == []


async def test_fairness_suite_passes_offline_and_locks_scope_and_reason_rules(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    rows = await run_eval.run_fairness_assistant("packs/truong-thcs.yaml", online=False)
    assert len(rows) == 13
    assert [(r.case_id, [k for k, v in r.checks.items() if not v]) for r in rows if not r.passed] == []
    assert _by_cat(rows) == {"summary": (3, 3), "summary_scope": (4, 4), "explain": (3, 3), "explain_scope": (2, 2),
                             "write_refusal": (1, 1)}  # fmt: skip
    # giáo viên hỏi số của đồng nghiệp thì bị từ chối: không có câu trả lời nào chứa trung vị của người khác
    refused = [r for r in rows if r.category == "summary_scope"]
    assert all("chỉ xem được số tiết dạy thay của chính mình" in r.extra["response"] for r in refused)


def test_fairness_assign_suite_requires_a_reason_only_when_off_the_top_suggestion():
    rows = run_eval.run_fairness_assign()
    assert len(rows) == 9
    assert [(r.case_id, [k for k, v in r.checks.items() if not v]) for r in rows if not r.passed] == []
    assert {r.case_id: r.output for r in rows} == {
        "fb-01": "ok", "fb-02": "reason_required", "fb-03": "reason_required", "fb-04": "ok", "fb-05": "ok",
        "fb-06": "ok", "fb-07": "reason_required", "fb-08": "ok", "fb-09": "forbidden",
    }  # fmt: skip


def test_handover_suite_splits_synthetic_lesson_plans_by_period():
    rows = run_eval.run_handover()
    failed = [(r.case_id, [k for k, v in r.checks.items() if not v]) for r in rows if not r.passed]
    assert failed == []
    assert len(rows) >= 12
    assert {"rule_split", "ambiguous", "unassigned", "injection", "llm_validation"} <= set(_by_cat(rows))


async def test_role_suite_answers_by_role_offline(monkeypatch):
    """Cùng câu hỏi, trả lời theo vai trò: tổ trưởng không duyệt nhưng thấy tiết cần bố trí; phó hiệu trưởng cùng quyền duyệt."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    rows = await run_eval.run_role_assistant("packs/truong-thcs.yaml", online=False)
    assert len(rows) == 30
    assert [(r.case_id, [k for k, v in r.checks.items() if not v]) for r in rows if not r.passed] == []
    assert _by_cat(rows) == {"today": (6, 6), "approve": (8, 8), "unassigned": (5, 5), "my_day": (4, 4), "greeting": (1, 1),
                             "process": (3, 3), "absences": (3, 3)}  # fmt: skip
