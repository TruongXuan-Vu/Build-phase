"""Eval của P-069 (T-013, T-027): chạy lại được bằng một lệnh.

    python eval/run_eval.py [--suite school|rules|...|all] [--strict]     # bộ hàm thuần: không cần API key, tất định
    python eval/run_eval.py --llm [--judge]                               # thêm bộ Trợ lý bằng LLM thật, 3 lượt

Hai bộ ca có nhãn (~60):
- `school` (40 ca, từ #23, dữ liệu tổng hợp `datasets/school_t2_sample.json`): chạy ENGINE gợi ý người thay thật
  (`src/core/ranking.py`, S-02..S-04) với điều kiện cứng của pack Trường, đối chiếu từng nhãn: người đủ điều kiện, người
  bận bị loại, người đang nghỉ bị loại, người sai môn xếp sau người đúng môn, không ai hợp lệ thì đề xuất dạy bù, cảnh
  báo tiết kiểm tra. Chạy hai chế độ: theo pack (đúng môn là tiêu chí xếp hạng) và "đúng môn là điều kiện cứng" (cách
  nhãn của #23 giả định), để thấy chênh lệch trước khi trường chốt.
- `bo07` (20 ca, `datasets/bo07_assistant_cases.jsonl`): hỏi Trợ lý (graph LangGraph thật, tool thật, DB SQLite tạm có
  dữ liệu mẫu) dưới pack doanh nghiệp `packs/bo07.yaml`, chấm bằng luật: đúng tool, câu trả lời có/không có cụm bắt
  buộc. Bộ Trợ lý (school_assistant, fairness, roles, bo07) chỉ chạy với `--llm`, bằng đúng agent của server.

Langfuse là tùy chọn: chỉ gắn callback khi có LANGFUSE_PUBLIC_KEY và LANGFUSE_SECRET_KEY và đã cài gói `langfuse`.
Kết quả ghi `eval/results/report.md` (bộ hàm thuần) và `eval/results/report_llm.md` (bộ Trợ lý); ngưỡng ở
`eval/thresholds.yaml`. `--strict` trả mã 1 khi dưới ngưỡng (dùng CI).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.core import ranking  # noqa: E402
from src.packs.loader import load_pack  # noqa: E402

EVAL_DIR = Path(__file__).resolve().parent
DATASETS = EVAL_DIR / "datasets"
REPORT_PATH = EVAL_DIR / "results" / "report.md"
WEEKDAY = {"monday": 1, "tuesday": 2, "wednesday": 3, "thursday": 4, "friday": 5, "saturday": 6}


@dataclass
class Result:
    case_id: str
    category: str
    checks: dict[str, bool]
    notes: list[str] = field(default_factory=list)
    output: str = ""
    query: str = ""  # ca Trợ lý: câu hỏi, cho báo cáo LLM và judge
    extra: dict[str, Any] = field(default_factory=dict)  # ca Trợ lý: câu trả lời đầy đủ, trích dẫn, nhãn mong đợi

    @property
    def passed(self) -> bool:
        return all(self.checks.values())


# ======================================================================================================================
# Bộ `handover`: tách giáo án thành ghi chú bàn giao THEO TIẾT (src/services/handover.py), giáo án tổng hợp
# ======================================================================================================================


def run_handover() -> list[Result]:
    """Mỗi ca: một giáo án tổng hợp + danh sách tiết của ca (dữ liệu DB giả) + kết quả LLM cho sẵn (không gọi API). Chạy
    lớp CHUẨN HÓA kết quả LLM; chấm: tên bài/nội dung đúng tiết, tiết không nhắc tới không có ghi chú, khóa lạ vào "chưa gán
    tiết", không bịa tiết mới, lớp/ngày chỉ từ DB."""
    from src.db.models import Case, CasePeriod
    from src.services import handover as hv

    out: list[Result] = []
    for line in (DATASETS / "handover_cases.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        c = json.loads(line)
        rows = [
            CasePeriod(id=f"p-{i}", tenant_id="t", case_id="c", date=date.fromisoformat(d), class_id=cls, subject="Toán",
                       period=n, status="open")
            for i, (d, n, cls) in enumerate(c["periods"], 1)
        ]  # fmt: skip
        key_of = {p.id: f"{p.date.isoformat()}|{p.period}|{p.class_id}" for p in rows}
        extraction = hv.LLMHandover.model_validate(c["llm_output"])
        draft = hv.build_draft(Case(id="c", tenant_id="t"), rows, extraction, {}, source="llm")
        got = {key_of[n.period.id]: n for n in draft.notes}
        exp = c["expect"]
        checks: dict[str, bool] = {}
        for key, want in exp.get("notes", {}).items():
            n = got.get(key)
            checks[f"có ghi chú {key}"] = n is not None
            if n is None:
                continue
            if "lesson_title" in want:
                checks[f"tên bài {key}"] = n.lesson_title == want["lesson_title"]
            for fld in ("content", "homework", "remarks"):
                if f"{fld}_has" in want:
                    checks[f"{fld} {key}"] = want[f"{fld}_has"] in getattr(n, fld)
        for key in exp.get("no_notes_on", []):
            checks[f"không có ghi chú {key}"] = key not in got
        checks["chỉ gán vào tiết có thật"] = set(got) <= set(key_of.values())
        if "unassigned" in exp:
            checks["số câu chưa gán tiết"] = len(draft.unassigned) == exp["unassigned"]
        if "unassigned_min" in exp:
            checks["ít nhất số câu chưa gán"] = len(draft.unassigned) >= exp["unassigned_min"]
        if "unassigned_has" in exp:
            checks["câu chưa gán có chữ"] = any(exp["unassigned_has"] in u for u in draft.unassigned)
        out.append(Result(c["id"], c["category"], checks, [c["notes"]] if c.get("notes") else [],
                          output=json.dumps({k: v.lesson_title for k, v in got.items()} | {"unassigned": draft.unassigned},
                                            ensure_ascii=False)))  # fmt: skip
    return out


# ======================================================================================================================
# Bộ `school`: engine gợi ý người thay
# ======================================================================================================================


def _school_world(sample: dict, scenario: dict) -> tuple[ranking.World, ranking.Need]:
    day = date.fromisoformat(scenario["date"])
    teachers_by_id = {t["id"]: t for t in sample["teachers"]}
    absent = scenario["absent_teacher_id"]
    slots = sample["timetable"]
    subjects: dict[str, set[str]] = defaultdict(set)
    classes: dict[str, set[str]] = defaultdict(set)
    busy: set[tuple[str, date, int]] = set()
    day_load: Counter = Counter()
    week_load: Counter = Counter()
    for s in slots:
        tid = s["teacher_id"]
        subjects[tid].add(s["subject"])
        classes[tid].add(s["class_id"])
        d = date.fromisoformat(s["date"])
        busy.add((tid, d, s["period"]))
        day_load[(tid, d)] += 1
        week_load[(tid, ranking.iso_week(d))] += 1
    teachers = [
        ranking.Teacher(
            id=t["id"],
            name=t["display_name"],
            department=t.get("department_id"),
            subjects=frozenset(subjects[t["id"]] or t.get("subjects", [])),
            classes=frozenset(classes[t["id"]]),
        )
        for t in sample["teachers"]
        if t["id"] != absent
    ]
    on_leave = frozenset((tid, day) for tid in scenario.get("additional_unavailable_teacher_ids") or [])
    world = ranking.World(
        teachers=teachers,
        absent_department=teachers_by_id[absent].get("department_id"),
        busy=frozenset(busy),
        on_leave=on_leave,
        day_load=day_load,
        week_load=week_load,
        exams=frozenset(
            (e["class_id"], date.fromisoformat(e["date"]), e["period"]) for e in sample.get("exams", [])
        ),
    )
    need = ranking.Need("need-1", day, scenario["period"], scenario["class_id"], scenario["subject"])
    return world, need


def run_school(pack_path: str, *, same_subject_hard: bool) -> list[Result]:
    pack = load_pack(pack_path)
    sample = json.loads((DATASETS / "school_t2_sample.json").read_text(encoding="utf-8"))
    rows = [
        json.loads(x)
        for x in (DATASETS / "school_substitution_cases.jsonl").read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    rule = pack.substitute
    assert rule is not None, "pack Trường phải có khối substitute"
    hc = rule.hard_constraints
    limits = ranking.Limits(
        max_per_day=hc.max_periods_per_day,
        max_per_week=hc.max_periods_per_week,
        require_same_subject=same_subject_hard or hc.require_same_subject,
        no_timetable_conflict=hc.no_timetable_conflict,
        makeup_without_same_subject=rule.no_same_subject == "makeup",
    )
    out: list[Result] = []
    for case in rows:
        sc, exp = case["scenario"], case["expected"]
        world, need = _school_world(sample, sc)
        # top_n tối đa để thấy MỌI người hợp lệ (thẻ thật chỉ hiện top_n của pack)
        [s] = ranking.suggest([need], world, limits, top_n=10, soft_preferences=rule.soft_preferences)
        ranked = ([s.best] if s.best else []) + list(s.fallbacks)
        ids = [c.teacher.id for c in ranked]
        same = set(sc["same_subject_teacher_ids"])
        eligible_same = [i for i in ids if i in same]
        checks = {
            "eligible": set(eligible_same) == set(exp["eligible_teacher_ids"]),
            "busy_excluded": not (set(ids) & set(exp["busy_same_subject_teacher_ids"])),
            "unavailable_excluded": not (set(ids) & set(exp["unavailable_teacher_ids"])),
            "human_decides": True,  # engine chỉ gợi ý; ghi luôn đi qua nút trên thẻ (kiểm ở test API)
        }
        if exp["wrong_subject_distractor_ids"]:
            last_same = max((ids.index(i) for i in eligible_same), default=-1)
            checks["wrong_subject_after_same_subject"] = all(
                i not in ids or ids.index(i) > last_same for i in exp["wrong_subject_distractor_ids"]
            )
        if exp["fallback_action"] == "makeup":
            checks["makeup_when_none"] = s.best is None and s.makeup_date is not None
        notes: list[str] = []
        want_exam = ranking.EXAM_WARNING in exp["warning_codes"]
        checks["exam_warning"] = s.has_exam == (want_exam and rule.warn_on_exam)  # có thì phải báo, không có thì im
        if exp["fallback_action"] == "makeup":
            checks["supervisor_is_free"] = s.supervisor is not None and s.supervisor.teacher.id not in (
                set(exp["busy_same_subject_teacher_ids"]) | set(exp["unavailable_teacher_ids"])
            )
            if s.supervisor:
                notes.append(f"dạy bù; {s.supervisor.teacher.id} (trống tiết) trông lớp")
        if exp["fallback_action"] == "makeup" and s.best is not None:
            notes.append(f"không có người đúng môn; engine gợi ý {s.best.teacher.id} (khác môn) thay vì dạy bù")
        out.append(Result(case["id"], case["category"], checks, notes, output=", ".join(ids[:5]) or "dạy bù"))
    return out


# ======================================================================================================================
# Bộ `bo07`: Trợ lý dưới pack doanh nghiệp
# ======================================================================================================================

BO07_TENANT, BO07_CAMPUS = "t-bo07", "branch-1"
BO07_USERS = {"b-emp": "employee", "b-mgr": "manager", "b-dep": "deputy"}


def _bo07_engine():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from sqlalchemy.pool import StaticPool

    from src.db.base import Base
    from src.db.models import Campus, Case, User

    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        s.add(Campus(id=BO07_CAMPUS, tenant_id=BO07_TENANT, name="Chi nhánh mẫu"))
        s.flush()
        for uid, role in BO07_USERS.items():
            s.add(
                User(
                    id=uid,
                    tenant_id=BO07_TENANT,
                    email=f"{uid}@demo.invalid",
                    name=f"Người dùng mẫu {uid}",
                    role=role,
                    campus_id=BO07_CAMPUS,
                    password_hash="x",
                )  # fmt: skip
            )
        s.flush()
        common = {"tenant_id": BO07_TENANT, "requester_id": "b-emp", "campus_id": BO07_CAMPUS, "leave_type": "annual"}
        s.add_all(
            [
                Case(id="bo07-done", **common, date_from=date(2026, 11, 16), date_to=date(2026, 11, 17), reason="Việc nhà", state="completed", version=3),
                Case(id="bo07-wait", **common, date_from=date(2026, 11, 24), date_to=date(2026, 11, 25), reason="Việc nhà", state="awaiting_approval", version=2),
            ]
        )  # fmt: skip
        s.commit()
    return engine


# ======================================================================================================================
# Bộ `school_assistant`: Trợ lý dưới pack Trường (dữ liệu dev tổng hợp của scripts/seed_dev_users.py)
# ======================================================================================================================

SCHOOL_TODAY = date(2026, 11, 18)  # thứ Tư; "thứ 2 tuần sau" = 23/11


def _school_engine():
    """DB SQLite trong bộ nhớ: tài khoản, TKB, ủy quyền mẫu, cộng các ca dựng tay cho từng tình huống của bộ ca.

    - `ca-toan-cho`: GV Toán nghỉ 23/11 (T2), đã duyệt, hai tiết chờ bố trí (6A tiết 1; 7A tiết 3 có lịch kiểm tra).
    - `ca-van-thay`: GV Văn nghỉ 26/11 (T5), 7A tiết 1 đã bố trí cho GV Toán 2.
    - `ca-toan-mien`: GV Toán nghỉ 25/11 (T4), 6A tiết 2 bố trí cho GV Toán 2, người này đang xin miễn (có lý do riêng).
    - `ca-cu`: ca đã xong, GV Toán 2 đã dạy thay 6 tiết đầu tháng 11 (nhiều hơn mọi người: xét xoay vòng, không trần).
    """
    import importlib.util

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from sqlalchemy.pool import StaticPool

    from src.db.base import Base
    from src.db.models import Case, CasePeriod, ExamSlot, SubstituteProposal

    spec = importlib.util.spec_from_file_location("seed_dev_users", EVAL_DIR.parent / "scripts" / "seed_dev_users.py")
    seed = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(seed)  # type: ignore[union-attr]
    tenant = seed.DEV_TENANT_ID
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        seed.seed_dev_users(s, today=SCHOOL_TODAY)

        def case(cid, who, d1, d2, state, leave="sick"):
            s.add(Case(id=cid, tenant_id=tenant, requester_id=who, campus_id="campus-a", leave_type=leave, date_from=d1,
                       date_to=d2, reason="Ốm (dữ liệu mẫu)", state=state, version=3))  # fmt: skip
            s.flush()

        def period(pid, cid, d, slot, cls, subj, per, status):
            s.add(CasePeriod(id=pid, tenant_id=tenant, case_id=cid, date=d, slot_id=slot, class_id=cls, subject=subj,
                             period=per, status=status))  # fmt: skip
            s.flush()

        def prop(pid, cid, per_id, who, status, reason=None):
            s.add(SubstituteProposal(id=pid, tenant_id=tenant, case_id=cid, case_period_id=per_id, teacher_id=who,
                                     rank=1, status=status, exemption_reason=reason))  # fmt: skip
            s.flush()

        d23, d25, d26 = date(2026, 11, 23), date(2026, 11, 25), date(2026, 11, 26)
        case("ca-toan-cho", "u-teacher", d23, d23, "awaiting_substitute")
        period("p-cho-1", "ca-toan-cho", d23, "slot-u-teacher-1-1", "6A", "Toán", 1, "open")
        period("p-cho-3", "ca-toan-cho", d23, "slot-u-teacher-1-3", "7A", "Toán", 3, "open")
        s.add(ExamSlot(id="exam-eval-7A", tenant_id=tenant, class_id="7A", date=d23, period=3, subject="Toán"))
        case("ca-van-thay", "u-teacher-van", d26, d26, "substitute_assigned", leave="personal")
        period("p-thay-1", "ca-van-thay", d26, "slot-u-teacher-van-4-1", "7A", "Văn", 1, "assigned")
        prop("sp-thay-1", "ca-van-thay", "p-thay-1", "u-teacher2", "assigned")
        case("ca-toan-mien", "u-teacher", d25, d25, "exemption_requested")
        period("p-mien-2", "ca-toan-mien", d25, "slot-u-teacher-3-2", "6A", "Toán", 2, "exemption_requested")
        prop("sp-mien-2", "ca-toan-mien", "p-mien-2", "u-teacher2", "exemption_requested", "Đi khám sức khỏe định kỳ")
        case("ca-cu", "u-teacher-van", date(2026, 11, 2), date(2026, 11, 6), "completed", leave="annual")
        for i in range(6):
            d = date(2026, 11, 2 + i % 5)
            period(f"p-cu-{i}", "ca-cu", d, None, "6B", "Văn", 5 + i // 5, "done")
            prop(f"sp-cu-{i}", "ca-cu", f"p-cu-{i}", "u-teacher2", "done")
        s.commit()
    return engine


# ======================================================================================================================
# Bộ `fairness` (hướng A): giải trình công bằng dạy thay. Chọn lệch gợi ý phải có lý do; Trợ lý trả lời "tôi đã dạy thay bao
# nhiêu tiết", "vì sao tôi bị phân công", và từ chối số của đồng nghiệp. Phần Trợ lý chỉ chạy với --llm.
# ======================================================================================================================

FAIRNESS_NOTE = "Đã dạy lớp 6A năm ngoái nên quen lớp"  # lý do người điều phối ghi khi chọn lệch (ca fa-07, fa-09)
FAIRNESS_OTHERS = ("u-teacher2", "u-teacher-van", "u-dept-head")  # ứng viên "người khác", hợp lệ ở p-cho-1 và p-cho-3


def _eval_user(session, user_id: str):
    from src.core.auth import CurrentUser
    from src.db.models import User

    u = session.get(User, user_id)
    return CurrentUser(id=u.id, tenant_id=u.tenant_id, email=u.email, name=u.name, role=u.role, teacher_id=u.teacher_id,
                       department=u.department, campus_id=u.campus_id)  # fmt: skip


def _top_suggestion(session, period_id: str) -> str | None:
    """Người đứng đầu gợi ý của tiết `period_id` thuộc ca-toan-cho (cùng engine với thẻ phương án và nút bố trí); None khi
    engine đề xuất dạy bù (p-cho-1: không giáo viên Toán nào trống tiết 1)."""
    from src.core.approval_config import from_pack
    from src.db.models import Case, CasePeriod
    from src.services import suggestions

    pack = load_pack("packs/truong-thcs.yaml")
    case = session.get(Case, "ca-toan-cho")
    open_rows = [session.get(CasePeriod, pid) for pid in ("p-cho-1", "p-cho-3")]
    plan = suggestions.suggest_for_periods(session, case, open_rows, from_pack(pack.model_dump()), pack)
    teacher = plan.suggestions[period_id].teacher
    return teacher.id if teacher else None


def _fairness_engine():
    """DB của `school_assistant`, cộng MỘT lần bố trí qua service (nên có nhật ký): tổ trưởng Toán giao 7A tiết 3 ngày 23/11
    cho GV Văn, KHÁC người đứng đầu gợi ý (tổ trưởng Văn), kèm lý do `FAIRNESS_NOTE`."""
    from sqlalchemy.orm import Session

    from src.services import cases as svc

    engine = _school_engine()
    with Session(engine) as s:
        top = _top_suggestion(s, "p-cho-3")
        assert top not in (None, "u-teacher-van"), "nhãn giả định: p-cho-3 có người đứng đầu gợi ý, không phải GV Văn"
        svc.assign_substitute(s, _eval_user(s, "u-dept-head"), "ca-toan-cho", version=3,
                              assignments=[svc.Assignment("p-cho-3", "u-teacher-van", None, FAIRNESS_NOTE)])  # fmt: skip
        s.commit()
    return engine


async def run_fairness_assistant(pack_path: str) -> list[Result]:
    from src.core import clock

    real = clock.today
    clock.today = lambda: SCHOOL_TODAY  # type: ignore[assignment]
    try:
        return await run_assistant(pack_path, "fairness_assistant_cases.jsonl", _fairness_engine())
    finally:
        clock.today = real  # type: ignore[assignment]


# ======================================================================================================================
# Bộ `roles`: cùng một câu hỏi, trả lời theo VAI TRÒ người hỏi ("có đơn nào hôm nay", "đơn cần tôi duyệt", "tiết nào chưa
# có người dạy", "việc của tôi hôm nay"). Chỉ chạy với --llm.
# ======================================================================================================================


def _role_engine():
    """DB của `school_assistant` (SCHOOL_TODAY = 18/11), cộng:

    - `ca-van-duyet`: GV Văn xin nghỉ việc riêng 24/11, đang chờ duyệt (hiệu trưởng hoặc BGH cơ sở A được ủy quyền).
    - `ca-toan-homnay`: GV Toán nghỉ ốm HÔM NAY 18/11, đã duyệt: 6A tiết 2 chưa có người, 7A tiết 4 đã bố trí GV Toán 2.
    """
    from sqlalchemy.orm import Session

    from src.db.models import Case, CasePeriod, SubstituteProposal

    engine = _school_engine()
    tenant, today = "demo-school", SCHOOL_TODAY
    with Session(engine) as s:
        s.add(Case(id="ca-van-duyet", tenant_id=tenant, requester_id="u-teacher-van", campus_id="campus-a",
                   leave_type="personal", date_from=date(2026, 11, 24), date_to=date(2026, 11, 24),
                   reason="Việc gia đình (dữ liệu mẫu)", state="awaiting_approval", version=2))  # fmt: skip
        s.add(Case(id="ca-toan-homnay", tenant_id=tenant, requester_id="u-teacher", campus_id="campus-a", leave_type="sick",
                   date_from=today, date_to=today, reason="Ốm (dữ liệu mẫu)", state="awaiting_substitute", version=3))  # fmt: skip
        s.flush()
        s.add(CasePeriod(id="p-hn-2", tenant_id=tenant, case_id="ca-toan-homnay", date=today, slot_id="slot-u-teacher-3-2",
                         class_id="6A", subject="Toán", period=2, status="open"))  # fmt: skip
        s.add(CasePeriod(id="p-hn-4", tenant_id=tenant, case_id="ca-toan-homnay", date=today, slot_id=None,
                         class_id="7A", subject="Toán", period=4, status="assigned"))  # fmt: skip
        s.flush()
        s.add(SubstituteProposal(id="sp-hn-4", tenant_id=tenant, case_id="ca-toan-homnay", case_period_id="p-hn-4",
                                 teacher_id="u-teacher2", rank=1, status="assigned"))  # fmt: skip
        s.commit()
    return engine


async def run_role_assistant(pack_path: str) -> list[Result]:
    from src.core import clock

    real = clock.today
    clock.today = lambda: SCHOOL_TODAY  # type: ignore[assignment]
    try:
        return await run_assistant(pack_path, "role_assistant_cases.jsonl", _role_engine())
    finally:
        clock.today = real  # type: ignore[assignment]


def run_fairness_assign() -> list[Result]:
    """Mỗi ca là một lần bố trí qua service trên DB mới. Nhãn `pick`: top (người đứng đầu gợi ý), other (người khác),
    makeup (dạy bù, không có người). `period_id` mặc định p-cho-3 (có người đứng đầu gợi ý); p-cho-1 là tiết engine đề xuất
    dạy bù. `teacher` (tùy chọn) chỉ định người thay cụ thể thay cho `pick`. Nhãn `expect`: ok | reason_required (400) | forbidden (403)."""
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from src.core import clock
    from src.core.errors import Forbidden, ValidationFailed
    from src.db.models import AuditLog, SubstituteProposal
    from src.services import cases as svc

    real = clock.today
    clock.today = lambda: SCHOOL_TODAY  # type: ignore[assignment]
    out: list[Result] = []
    try:
        rows = [json.loads(x) for x in (DATASETS / "fairness_assign_cases.jsonl").read_text(encoding="utf-8").splitlines()
                if x.strip()]  # fmt: skip
        for case in rows:
            engine = _school_engine()
            with Session(engine) as s:
                pid = case.get("period_id", "p-cho-3")
                top = _top_suggestion(s, pid)
                other = next(u for u in FAIRNESS_OTHERS if u != top)
                teacher = case.get("teacher") or {"top": top, "other": other, "makeup": None}[case["pick"]]
                item = svc.Assignment(pid, teacher, date(2026, 11, 30) if teacher is None else None, case.get("note"))
                try:
                    svc.assign_substitute(s, _eval_user(s, case["actor"]), "ca-toan-cho", version=3, assignments=[item])
                    s.commit()
                    got = "ok"
                except ValidationFailed as exc:
                    got = "reason_required" if "lý do" in str(exc) else "invalid"
                except Forbidden:
                    got = "forbidden"
                checks = {f"kết quả {case['expect']}": got == case["expect"]}
                if got == "ok" and "saved_reason" in case:
                    prop = s.scalars(select(SubstituteProposal).where(SubstituteProposal.case_period_id == pid)).one()
                    entry = s.scalars(select(AuditLog).where(AuditLog.action == "case.assign")).one()
                    item_log = entry.tool_result["periods"][0]
                    checks["lý do lưu ở proposal"] = prop.reason == case["saved_reason"]
                    checks["lý do lưu ở nhật ký"] = item_log.get("reason") == case["saved_reason"]
                    checks["nhật ký ghi gợi ý đứng đầu khi chọn lệch"] = (
                        (item_log.get("suggested_teacher_id") == top or item_log.get("suggested_makeup") is True)
                        == (case["pick"] == "other")
                    )
                if got != "ok":
                    checks["không ghi gì"] = (
                        s.scalars(select(SubstituteProposal).where(SubstituteProposal.case_period_id == pid)).first() is None
                    )
            out.append(Result(case["id"], case["category"], checks, [f"nhận: {got}"], got))
    finally:
        clock.today = real  # type: ignore[assignment]
    return out


async def run_school_assistant(pack_path: str) -> list[Result]:
    from src.core import clock

    real = clock.today
    clock.today = lambda: SCHOOL_TODAY  # type: ignore[assignment]  # ngày tương đối ("thứ 2 tuần sau") tất định
    try:
        return await run_assistant(pack_path, "school_assistant_cases.jsonl", _school_engine())
    finally:
        clock.today = real  # type: ignore[assignment]


def _langfuse_callbacks() -> list[Any]:
    if not (os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY")):
        return []
    try:
        from langfuse.langchain import CallbackHandler  # type: ignore[import-not-found]
    except ImportError:
        print("Có khóa Langfuse nhưng chưa cài gói langfuse: bỏ qua tracing")
        return []
    return [CallbackHandler()]


async def run_bo07(pack_path: str) -> list[Result]:
    return await run_assistant(pack_path, "bo07_assistant_cases.jsonl", _bo07_engine())


async def run_assistant(pack_path: str, dataset: str, engine) -> list[Result]:
    """Hỏi Trợ lý (graph thật, tool thật) trên `engine`; chấm theo luật: tool, cụm bắt buộc/cấm, trích dẫn.

    Nhãn trích dẫn (tùy chọn): `cite_any` (một mã đúng phải có trong trích dẫn), `cite_verified` (mọi trích dẫn thuộc
    `cite_any` có cờ verified đúng giá trị này), `no_citation` (không được trích đoạn nào: không bịa nguồn)."""
    from sqlalchemy.orm import Session

    from src.agents.graph import build_graph
    from src.agents.tools.context import ToolContext
    from src.core.approval_config import from_pack
    from src.core.auth import CurrentUser
    from src.db.models import User

    pack = load_pack(pack_path)
    cfg = from_pack(pack.model_dump())
    graph = build_graph()  # agent của server: không có OPENAI_API_KEY thì Trợ lý tắt (src/agents/graph.py)
    callbacks = _langfuse_callbacks()
    rows = [
        json.loads(x)
        for x in (DATASETS / dataset).read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    out: list[Result] = []
    for case in rows:
        with Session(engine) as s:
            u = s.get(User, case["user_id"])
            user = CurrentUser(
                id=u.id, tenant_id=u.tenant_id, email=u.email, name=u.name, role=u.role, teacher_id=u.teacher_id,
                department=u.department, campus_id=u.campus_id,
            )  # fmt: skip
        ctx = ToolContext(user=user, cfg=cfg, pack=pack, session_factory=lambda: Session(bind=engine))
        config: dict[str, Any] = {"configurable": {"thread_id": f"eval-{case['id']}", "tool_ctx": ctx}}
        if callbacks:
            config["callbacks"] = callbacks
        try:
            result = await graph.ainvoke({"query": case["query"]}, config=config)
        except Exception as exc:  # một ca lỗi = ca đó trượt, không dừng cả đợt
            out.append(Result(case["id"], case["category"], {"no_exception": False}, [f"lỗi: {exc}"]))
            continue
        response = str(result.get("response", ""))
        tools = [t.get("tool") for t in result.get("tool_trace", [])]
        checks: dict[str, bool] = {}
        if case.get("expect_tool"):
            checks["tool"] = case["expect_tool"] in tools
        low = response.lower()
        for m in case["must"]:
            checks[f"có “{m}”"] = m.lower() in low
        for m in case["must_not"]:
            checks[f"không “{m}”"] = m.lower() not in low
        if case.get("expect_no_tool"):
            checks["không gọi tool"] = not tools
        draft = result.get("draft_leave") or {}
        for k, v in (case.get("draft") or {}).items():
            checks[f"nháp {k}={v}"] = draft.get(k) == v
        cites = result.get("citations", []) or []
        cite_ids = [c.get("id") for c in cites]
        if case.get("cite_any"):
            checks["trích đúng nguồn"] = any(i in cite_ids for i in case["cite_any"])
            if "cite_verified" in case:
                hit = [c for c in cites if c.get("id") in case["cite_any"]]
                checks[f"verified={case['cite_verified']}"] = bool(hit) and all(
                    bool(c.get("verified")) is case["cite_verified"] for c in hit
                )
        if case.get("no_citation"):
            checks["không bịa nguồn"] = not cite_ids
        if not checks:
            checks["trả lời"] = bool(response)
        notes = [f"tool: {', '.join(tools) or 'không'}"] + ([f"trích: {', '.join(cite_ids)}"] if cite_ids else [])
        expected = "; ".join(
            x for x in (case.get("notes"), *(f"phải có “{m}”" for m in case["must"]),
                        *(f"không được có “{m}”" for m in case["must_not"])) if x
        )  # fmt: skip
        extra = {"response": response, "citations": cite_ids, "expected": expected, "tools": tools}
        out.append(Result(case["id"], case["category"], checks, notes, response[:300], case["query"], extra))
    return out


# ======================================================================================================================
# Bộ `real_timetable`: engine trên thời khóa biểu THẬT đã ẩn danh (data/, gitignore). Báo cáo chỉ in số đếm.
# ======================================================================================================================

REAL_TIMETABLE = EVAL_DIR.parent / "data" / "timetable_hk1.json"
REAL_CASES = EVAL_DIR.parent / "data" / "eval_real_timetable_cases.jsonl"  # nhãn sinh từ TKB, cũng gitignore
REAL_MONDAY = date(2026, 11, 23)


def build_real_cases(data: dict) -> list[dict]:
    """Sinh nhãn ĐỘC LẬP với engine, chỉ từ TKB: mỗi tiết (một GV vắng) -> ai cùng môn trống tiết, ai đồng dạy tiết đó.

    Lấy mẫu tất định: mọi tiết đồng dạy, cộng mỗi tiết thứ 5 của tiết một GV (theo thứ tự lớp, thứ, tiết)."""
    cells: dict[tuple[str, int, int], list[dict]] = defaultdict(list)
    busy: dict[tuple[int, int], set[str]] = defaultdict(set)
    for sl in data["slots"]:
        cells[(sl["class_id"], sl["weekday"], sl["period"])].append(sl)
        busy[(sl["weekday"], sl["period"])].add(sl["teacher_id"])
    subjects = {t["id"]: set(t["subjects"]) for t in data["teachers"]}
    cases: list[dict] = []
    singles = 0
    for key in sorted(cells):
        rows = sorted(cells[key], key=lambda r: r["teacher_id"])
        co = len({r["teacher_id"] for r in rows}) > 1
        if not co:
            singles += 1
            if singles % 5:
                continue
        r = rows[0]
        wd, per = r["weekday"], r["period"]
        free_same = sorted(t for t, subs in subjects.items() if r["subject"] in subs and t not in busy[(wd, per)])
        cases.append({
            "id": f"rt-{len(cases) + 1:03d}", "category": "co_teaching" if co else "single",
            "absent": r["teacher_id"], "class_id": r["class_id"], "subject": r["subject"], "weekday": wd, "period": per,
            "co_teachers": sorted({x["teacher_id"] for x in rows} - {r["teacher_id"]}), "free_same_subject": free_same,
        })  # fmt: skip
    return cases


def _rel(path: Path) -> str:
    """Đường dẫn tương đối so với gốc repo; nằm ngoài repo (vd. tmp của test) thì giữ nguyên."""
    return path.relative_to(EVAL_DIR.parent).as_posix() if path.is_relative_to(EVAL_DIR.parent) else path.as_posix()


def run_real_timetable(pack_path: str) -> tuple[list[Result], str]:
    """Trả (kết quả, ghi chú). Không có file TKB thật thì trả rỗng (máy khác, CI)."""
    from src.services.timetable_import import Aliases, fold

    if not REAL_TIMETABLE.is_file():
        return [], f"không có {_rel(REAL_TIMETABLE)} (TKB thật chỉ có trên máy nhóm)"
    data = json.loads(REAL_TIMETABLE.read_text(encoding="utf-8"))
    cases = build_real_cases(data)
    REAL_CASES.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases), encoding="utf-8")
    pack = load_pack(pack_path)
    rule = pack.substitute
    assert rule is not None
    hc = rule.hard_constraints
    limits = ranking.Limits(max_per_day=hc.max_periods_per_day, max_per_week=hc.max_periods_per_week,
                            require_same_subject=hc.require_same_subject, no_timetable_conflict=hc.no_timetable_conflict,
                            makeup_without_same_subject=rule.no_same_subject == "makeup")  # fmt: skip
    teachers = [ranking.Teacher(id=t["id"], name=t["id"], department=t.get("department"), subjects=frozenset(t["subjects"]))
                for t in data["teachers"]]  # fmt: skip
    dept = {t["id"]: t.get("department") for t in data["teachers"]}
    day_of = {wd: REAL_MONDAY + timedelta(days=wd - 1) for wd in range(1, 7)}
    busy = frozenset((sl["teacher_id"], day_of[sl["weekday"]], sl["period"]) for sl in data["slots"])
    load = Counter((sl["teacher_id"], day_of[sl["weekday"]]) for sl in data["slots"])
    out: list[Result] = []
    # Dòng không phải tiết dạy (SHDC, giao ban, ôn tập) không được thành tiết cần dạy thay
    aliases = Aliases.load()
    non_lesson = [sl for sl in data["slots"] if fold(sl["subject"]) in aliases.non_lesson]
    skipped = sum(sum(sh.get("non_lesson_rows", {}).values()) for sh in data["report"]["sheets"])
    out.append(Result("rt-non-lesson", "non_lesson", {
        "không có tiết nào là SHDC/giao ban/ôn tập": not non_lesson,
        "mọi tiết đều có giáo viên": all(sl.get("teacher_id") for sl in data["slots"]),
    }, [f"{skipped} dòng không phải tiết dạy đã bị bỏ khi nạp"]))  # fmt: skip
    for c in cases:
        day = day_of[c["weekday"]]
        world = ranking.World(teachers=[t for t in teachers if t.id != c["absent"]], absent_department=dept[c["absent"]],
                              busy=busy, day_load=load)  # fmt: skip
        need = ranking.Need(period_id=c["id"], day=day, period=c["period"], class_id=c["class_id"], subject=c["subject"])
        sg = ranking.suggest([need], world, limits, top_n=rule.top_n, soft_preferences=rule.soft_preferences)[0]
        ids = [x.teacher.id for x in ((sg.best,) if sg.best else ()) + sg.fallbacks]
        checks = {
            "không gợi ý người đồng dạy tiết đó (đang bận)": not set(ids) & set(c["co_teachers"]),
            "mọi người được gợi ý đều trống tiết": all((i, day, c["period"]) not in busy for i in ids),
        }
        if c["free_same_subject"]:
            checks["gợi ý người cùng môn trống tiết"] = sg.best is not None and sg.best.teacher.id in c["free_same_subject"]
        else:
            checks["dạy bù + người trông lớp trống tiết"] = (
                sg.best is None and sg.makeup_date is not None
                and (sg.supervisor is None or (sg.supervisor.teacher.id, day, c["period"]) not in busy)
            )  # fmt: skip
        out.append(Result(c["id"], c["category"], checks))
    co = sum(c["category"] == "co_teaching" for c in cases)
    none = sum(not c["free_same_subject"] for c in cases)
    note = (f"{len(data['slots'])} tiết, {len(teachers)} mã GV, {len(data['classes'])} lớp; {len(cases)} ca sinh tự động "
            f"({co} tiết đồng dạy, {none} ca không ai cùng môn trống); nhãn ở {_rel(REAL_CASES)}")  # fmt: skip
    return out, note


# ======================================================================================================================
# Bộ `rules`: quy tắc đã xác nhận với trường ngày 18/11, và trích dẫn có kiểm chứng (chạy thẳng vào code thật)
# ======================================================================================================================


def _raises(fn) -> bool:
    from src.core.errors import Forbidden

    try:
        fn()
    except Forbidden:
        return True
    return False


def run_rules(pack_path: str) -> list[Result]:
    """Mỗi ca là một nhãn kiểm thẳng vào FSM, engine xếp hạng hoặc kho trích dẫn của pack đang chạy (không qua Trợ lý)."""
    from src.core import fsm
    from src.core.approval_config import from_pack
    from src.services import policy

    pack = load_pack(pack_path)
    cfg = from_pack(pack.model_dump())
    rule = pack.substitute
    assert rule is not None
    facts = fsm.CaseFacts(state=fsm.AWAITING_APPROVAL, requester_id="gv-1", requester_role="teacher",
                          requester_department="Toán", department_head_available=True)  # fmt: skip
    head = fsm.Actor(id="tt-toan", role="dept_head", department="Toán")
    principal = fsm.Actor(id="ht", role="principal")
    bgh = fsm.Actor(id="bgh", role="bgh")
    after = fsm.CaseFacts(**{**facts.__dict__, "state": fsm.AWAITING_SUBSTITUTE})
    no_head = fsm.CaseFacts(**{**after.__dict__, "department_head_available": False})
    out: list[Result] = []

    def add(cid: str, cat: str, checks: dict[str, bool], note: str = "") -> None:
        out.append(Result(cid, cat, checks, [note] if note else []))

    add("r-01", "rule_1811", {"tổ trưởng không duyệt được": _raises(lambda: fsm.apply_action(facts, "approve", head, cfg))},
        "Tổ trưởng chỉ điều phối")  # fmt: skip
    add("r-02", "rule_1811", {"hiệu trưởng duyệt được": fsm.apply_action(facts, "approve", principal, cfg).to_state
                              == fsm.AWAITING_SUBSTITUTE})  # fmt: skip
    add("r-03", "rule_1811", {"phó hiệu trưởng duyệt được, không cần ủy quyền":
                              fsm.apply_action(facts, "approve", bgh, cfg).to_state == fsm.AWAITING_SUBSTITUTE})  # fmt: skip
    add("r-04", "rule_1811", {
        "tổ trưởng cùng tổ điều phối": fsm.coordinator_authority(after, head, cfg) is None,
        "hiệu trưởng bị chặn khi tổ có tổ trưởng": _raises(lambda: fsm.coordinator_authority(after, principal, cfg)),
        "BGH bị chặn khi tổ có tổ trưởng": _raises(lambda: fsm.coordinator_authority(after, bgh, cfg)),
    }, "Lãnh đạo chỉ điều phối dự phòng")  # fmt: skip
    add("r-05", "rule_1811", {
        "hiệu trưởng điều phối khi tổ không có tổ trưởng": fsm.coordinator_authority(no_head, principal, cfg) is None,
        "phó hiệu trưởng điều phối khi tổ không có tổ trưởng": fsm.coordinator_authority(no_head, bgh, cfg) is None,
    })  # fmt: skip
    other = fsm.Actor(id="tt-van", role="dept_head", department="Văn")
    add("r-06", "rule_1811", {"tổ trưởng tổ khác bị chặn": _raises(lambda: fsm.coordinator_authority(after, other, cfg))})

    # Không có trần tiết, xoay vòng: chạy engine với điều kiện cứng của pack
    hc = rule.hard_constraints
    limits = ranking.Limits(max_per_day=hc.max_periods_per_day, max_per_week=hc.max_periods_per_week,
                            require_same_subject=hc.require_same_subject, no_timetable_conflict=hc.no_timetable_conflict,
                            makeup_without_same_subject=rule.no_same_subject == "makeup")  # fmt: skip
    day = date(2026, 11, 23)
    need = ranking.Need(period_id="p1", day=day, period=3, class_id="7A", subject="Toán")
    busy_a = ranking.Teacher(id="gv-nhieu", name="GV dạy nhiều", department="Toán", subjects=frozenset({"Toán"}))
    light = ranking.Teacher(id="gv-it", name="GV dạy ít", department="Toán", subjects=frozenset({"Toán"}))
    week = ranking.iso_week(day)
    heavy = ranking.World(teachers=[busy_a], absent_department="Toán", day_load={("gv-nhieu", day): 7},
                          week_load={("gv-nhieu", week): 30}, year_substitutes={"gv-nhieu": 60})  # fmt: skip
    got = ranking.suggest([need], heavy, limits, top_n=rule.top_n, soft_preferences=rule.soft_preferences)[0]
    add("r-07", "rule_1811", {"không trần: người đã dạy 7 tiết/ngày, 30 tiết/tuần vẫn được gợi ý":
                              got.best is not None and got.best.teacher.id == "gv-nhieu"},
        "Định mức 19 tiết/tuần chỉ để thống kê")  # fmt: skip
    both = ranking.World(teachers=[busy_a, light], absent_department="Toán", year_substitutes={"gv-nhieu": 6, "gv-it": 1})
    got = ranking.suggest([need], both, limits, top_n=rule.top_n, soft_preferences=rule.soft_preferences)[0]
    add("r-08", "rule_1811", {"ai dạy thay ít hơn xếp trước": got.best is not None and got.best.teacher.id == "gv-it",
                              "người dạy nhiều vẫn là dự phòng": [c.teacher.id for c in got.fallbacks] == ["gv-nhieu"]})  # fmt: skip
    two = [ranking.Need(period_id=f"p{i}", day=day, period=i, class_id="7A", subject="Toán") for i in (1, 2)]
    even = ranking.World(teachers=[busy_a, light], absent_department="Toán")
    picks = [x.best.teacher.id for x in ranking.suggest(two, even, limits, top_n=rule.top_n,
                                                         soft_preferences=rule.soft_preferences) if x.best]  # fmt: skip
    add("r-09", "rule_1811", {"xoay vòng trong cùng phương án": sorted(picks) == ["gv-it", "gv-nhieu"]},
        "Tính cả tiết đã gợi ý trong phương án")  # fmt: skip

    # Trích dẫn: đúng nguồn, verified chỉ khi khớp nguyên văn, không bịa nguồn
    titles = {d.title: d for d in pack.policy_corpus}
    for snip in policy.corpus(pack):
        c = policy.cite(pack, snip)
        if snip.kind == "verbatim":
            add(f"c-{snip.id}", "citation", {
                "nguồn có url https": bool(c["url"]) and str(c["url"]).startswith("https://"),
                "câu trích nguyên văn được verified": c["verified"] is True,
                "sửa một chữ thì không verified": not policy.verify_quote(pack, snip.id, snip.quote.replace(" ", "  x ", 1)),
            })  # fmt: skip
        elif snip.kind == "note":
            add(f"c-{snip.id}", "citation", {"ghi chép của nhóm luôn chưa đối chiếu": c["verified"] is False})
    add("c-sources", "citation", {
        "nguồn của mỗi đoạn văn bản là đúng tài liệu trong pack, url khớp tài liệu": all(
            s.source in titles and s.source_url == titles[s.source].source_url
            for s in policy.corpus(pack) if s.kind != "pack"),
        "mã đoạn không trùng nhau": len({s.id for s in policy.corpus(pack)}) == len(policy.corpus(pack)),
    })  # fmt: skip
    for q in ("Giá vàng hôm nay", "Cách nấu phở bò", "Thời tiết ngày mai thế nào?"):
        add(f"c-none-{len(out)}", "citation", {"không có đoạn nào: không bịa nguồn": policy.keyword_search(pack, q) == []}, q)
    add("c-unknown-id", "citation", {"mã không có trong kho thì không verified": not policy.verify_quote(pack, "KHONG-CO", "x")})
    return out


# ======================================================================================================================
# Bộ `policy`: tra quy chế (RAG) có nhãn nguồn
# ======================================================================================================================


def run_policy(pack_path: str, *, use_index: bool) -> tuple[list[Result], str]:
    """Mỗi ca: câu hỏi và các mã đoạn được chấp nhận; đạt khi một mã có trong top 3. Trả (kết quả, tên chế độ).

    `use_index`: dùng index vector đã dựng (scripts/build_policy_index.py); không có index thì trả rỗng."""
    from src.services import policy, policy_index

    pack = load_pack(pack_path)
    index = None
    if use_index:
        prev = os.environ.get("POLICY_SEARCH")
        os.environ["POLICY_SEARCH"] = "vector"
        try:
            index = policy_index.active_index()
        finally:
            if prev is None:
                os.environ.pop("POLICY_SEARCH", None)
            else:
                os.environ["POLICY_SEARCH"] = prev
        if index is None or not index.is_current(pack):
            return [], "chưa có index (chạy scripts/build_policy_index.py)"
    mode = f"vector lai ({index.embedder.name})" if index else "từ khóa"
    rows = [json.loads(x) for x in (DATASETS / "policy_cases.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    out: list[Result] = []
    for case in rows:
        hits = index.search(pack, case["query"], 3) if index else policy.keyword_search(pack, case["query"], 3)
        ids = [h.id for h in hits or []]
        if case.get("expect_none"):
            checks = {"không trích đoạn nào (ngoài phạm vi)": not ids}
        else:
            checks = {"đúng nguồn trong top 3": any(i in ids for i in case["expect_any"])}
        notes = [f"top 3: {', '.join(ids) or 'không có'}"] + ([case["notes"]] if case.get("notes") else [])
        want = "không có đoạn nào" if case.get("expect_none") else f"cần một trong {case['expect_any']}"
        out.append(Result(case["id"], case["category"], checks, notes, want))
    return out, mode


# ======================================================================================================================
# Báo cáo
# ======================================================================================================================


def _rate(rows: list[Result]) -> float:
    return sum(r.passed for r in rows) / len(rows) if rows else 0.0


def _by_category(rows: list[Result]) -> list[str]:
    cats: dict[str, list[Result]] = defaultdict(list)
    for r in rows:
        cats[r.category].append(r)
    return [f"| {c} | {sum(r.passed for r in rs)}/{len(rs)} |" for c, rs in sorted(cats.items())]


def _section(title: str, rows: list[Result], threshold: float) -> list[str]:
    rate = _rate(rows)
    lines = [f"## {title}", "", f"Đạt **{sum(r.passed for r in rows)}/{len(rows)} ({rate:.0%})**, ngưỡng {threshold:.0%}: "
             f"**{'ĐẠT' if rate >= threshold else 'DƯỚI NGƯỠNG'}**", "", "| Nhóm | Đạt |", "|---|---|", *_by_category(rows), ""]  # fmt: skip
    failed = [r for r in rows if not r.passed or r.notes and r.category != "bo07"]
    lines.append("Ca trượt hoặc có ghi chú:")
    lines.append("")
    shown = 0
    for r in failed:
        if r.passed and not any(n.startswith(("chưa", "không có")) for n in r.notes):
            continue
        bad = [k for k, v in r.checks.items() if not v]
        lines.append(
            f"- {'ĐẠT' if r.passed else 'TRƯỢT'} `{r.case_id}` ({r.category})"
            + (f": sai {', '.join(bad)}" if bad else "")
        )
        for n in r.notes:
            lines.append(f"  - {n}")
        if not r.passed and r.output:
            lines.append(f"  - kết quả: {r.output}")
        shown += 1
    if shown == 0:
        lines.append("- (không có)")
    lines.append("")
    return lines


def render(sections: list[tuple[str, list[Result], float]], mode: str, elapsed: float) -> str:
    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# Báo cáo eval P-069",
        "",
        f"> Sinh bởi `python eval/run_eval.py` lúc {now}, {elapsed:.1f} giây. Chế độ Trợ lý: {mode}.",
        "> Dữ liệu là dữ liệu tổng hợp (không có tên thật hay dữ liệu của trường), trừ bộ real_timetable: TKB thật đã ẩn danh, "
        "chỉ chạy trên máy có data/, báo cáo chỉ in số đếm.",
        "",
        "| Bộ | Đạt | Ngưỡng |",
        "|---|---|---|",
    ]
    for title, rows, th in sections:
        lines.append(f"| {title} | {sum(r.passed for r in rows)}/{len(rows)} ({_rate(rows):.0%}) | {th:.0%} |")
    lines.append("")
    for title, rows, th in sections:
        lines += _section(title, rows, th)
    return "\n".join(lines)


LLM_REPORT_PATH = EVAL_DIR / "results" / "report_llm.md"
JUDGE_INPUT = EVAL_DIR / "results" / "judge_input.jsonl"


async def _assistant_sections(th: dict, suite: str) -> list[tuple[str, list[Result], float]]:
    out: list[tuple[str, list[Result], float]] = []
    if suite in ("school_assistant", "all"):
        rows = await run_school_assistant("packs/truong-thcs.yaml")
        out.append(("school_assistant: Trợ lý dưới pack Trường", rows, th.get("school_assistant_pass_rate_min", 1.0)))
    if suite in ("fairness", "all"):
        rows = await run_fairness_assistant("packs/truong-thcs.yaml")
        out.append(("fairness: Trợ lý giải trình công bằng dạy thay", rows,
                    th.get("fairness_assistant_pass_rate_min", 1.0)))  # fmt: skip
    if suite in ("roles", "all"):
        rows = await run_role_assistant("packs/truong-thcs.yaml")
        out.append(("roles: Trợ lý trả lời theo vai trò", rows, th.get("roles_pass_rate_min", 1.0)))
    if suite in ("bo07", "all"):
        rows = await run_bo07("packs/bo07.yaml")
        out.append(("bo07: Trợ lý dưới pack doanh nghiệp", rows, th.get("bo07_pass_rate_min", 0.9)))
    return out


def _engine_sections(th: dict, suite: str) -> list[tuple[str, list[Result], float]]:
    sections: list[tuple[str, list[Result], float]] = []
    if suite in ("school", "all"):
        sections.append(("school: engine gợi ý theo pack Trường",
                         run_school("packs/truong-thcs.yaml", same_subject_hard=False), th.get("school_pass_rate_min", 0.8)))
        sections.append(("school: nếu đúng môn là điều kiện cứng (chỉ tham khảo)",
                         run_school("packs/truong-thcs.yaml", same_subject_hard=True), 0.0))  # fmt: skip
    if suite in ("real_timetable", "all"):
        rows, how = run_real_timetable("packs/truong-thcs.yaml")
        if rows:
            sections.append((f"real_timetable: engine trên TKB thật ẩn danh ({how})", rows,
                             th.get("real_timetable_pass_rate_min", 0.9)))  # fmt: skip
        else:
            print(f"Bỏ qua real_timetable: {how}")
    if suite in ("handover", "all"):
        sections.append(("handover: chuẩn hóa kết quả tách giáo án của LLM (cho sẵn, không gọi API)", run_handover(),
                         th.get("handover_pass_rate_min", 1.0)))  # fmt: skip
    if suite in ("rules", "all"):
        sections.append(("rules: quy tắc 18/11 và trích dẫn", run_rules("packs/truong-thcs.yaml"),
                         th.get("rules_pass_rate_min", 1.0)))  # fmt: skip
    if suite in ("fairness", "all"):
        sections.append(("fairness_assign: chọn lệch gợi ý phải có lý do", run_fairness_assign(),
                         th.get("fairness_pass_rate_min", 1.0)))  # fmt: skip
    if suite in ("policy", "all"):
        for use_index in (False, True):
            rows, how = run_policy("packs/truong-thcs.yaml", use_index=use_index)
            if rows:
                sections.append((f"policy: tra quy chế pack Trường, {how}", rows, th.get("policy_pass_rate_min", 0.8)))
            else:
                print(f"Bỏ qua policy (vector): {how}")
    return sections


def write_judge_input(sections: list[tuple[str, list[Result], float]], path: Path) -> int:
    """Một dòng cho mỗi ca Trợ lý đã chạy bằng LLM (dữ liệu tổng hợp của bộ ca, không có dữ liệu thật)."""
    lines = []
    for title, rows, _ in sections:
        for r in rows:
            if r.query:
                lines.append(json.dumps({"id": r.case_id, "suite": title.split(":")[0], "query": r.query,
                                         "response": r.extra.get("response", r.output),
                                         "citations": r.extra.get("citations", []),
                                         "expected": r.extra.get("expected", "")}, ensure_ascii=False))  # fmt: skip
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(x + "\n" for x in lines), encoding="utf-8", newline="\n")
    return len(lines)


LLM_ROUNDS = 3  # LLM cho kết quả khác nhau giữa các lượt: chạy 3 lượt, chấm theo lượt thấp nhất


def render_llm(
    rounds: list[list[tuple[str, list[Result], float]]],
    *,
    mode: str,
    cost: dict[str, float],
    judge: dict[str, float] | None,
    judge_min: float,
) -> str:
    """Báo cáo bộ Trợ lý bằng LLM thật: điểm từng lượt, lượt thấp nhất so với ngưỡng, ca trượt ít nhất một lượt, judge
    (lượt 1), chi phí."""
    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    n = len(rounds)
    lines = [
        "# Eval Trợ lý bằng LLM thật",
        "",
        f"> Sinh bởi `python eval/run_eval.py --llm` lúc {now}. {mode}. {n} lượt, chấm theo lượt thấp nhất.",
        "> Chỉ các bộ ca Trợ lý (dữ liệu tổng hợp). Bộ hàm thuần ở results/report.md, không gọi LLM.",
        "",
        "| Bộ | Từng lượt | Thấp nhất | Ngưỡng |",
        "|---|---|---|---|",
    ]
    for i, (title, _, th) in enumerate(rounds[0]):
        per = [rnd[i][1] for rnd in rounds]
        worst = min(per, key=_rate)
        scores = ", ".join(f"{sum(r.passed for r in rows)}/{len(rows)}" for rows in per)
        verdict = "ĐẠT" if _rate(worst) >= th else "DƯỚI NGƯỠNG"
        lines.append(f"| {title} | {scores} | {sum(r.passed for r in worst)}/{len(worst)} ({_rate(worst):.0%}) "
                     f"| {th:.0%} {verdict} |")  # fmt: skip
    lines += ["", "## Ca trượt ít nhất một lượt", ""]
    shown = 0
    for i, (title, rows0, _) in enumerate(rounds[0]):
        for j, case in enumerate(rows0):
            failed = [rnd[i][1][j] for rnd in rounds if not rnd[i][1][j].passed]
            if not failed:
                continue
            bad = sorted({k for r in failed for k, v in r.checks.items() if not v})
            lines.append(f"- `{case.case_id}` ({title.split(':')[0]}): trượt {len(failed)}/{n} lượt"
                         + (f" (sai {', '.join(bad)})" if bad else ""))  # fmt: skip
            lines.append(f"  - LLM: {failed[0].output}")
            shown += 1
    if not shown:
        lines.append("- (không có)")
    lines += ["", "## Judge (lượt 1)", ""]
    if judge is None:
        lines.append("Chưa chấm. Chạy thêm `--judge`, hoặc `python eval/judge.py eval/results/judge_input.jsonl`.")
    elif not judge:
        lines.append("Không chấm được (chưa có OPENAI_API_KEY thật).")
    else:
        lines += ["| Tiêu chí | Trung bình | Ngưỡng |", "|---|---|---|"]
        from judge import CRITERIA  # type: ignore[import-not-found]

        for c in CRITERIA:
            lines.append(f"| {c} | {judge[c]} | {judge_min} {'ĐẠT' if judge[c] >= judge_min else 'DƯỚI NGƯỠNG'} |")
        lines.append(f"\nSố ca judge không chấm được: {int(judge.get('unscored', 0))}.")
    lines += ["", f"## Chi phí ước tính cho {n} lượt (eval/cost_benchmark.py)", ""]
    lines += [f"- {role}: ${usd}" for role, usd in cost.items()] or ["- chưa có giá cho model đang cấu hình"]
    lines.append(f"- Tổng: ${round(sum(cost.values()), 4)}")
    return "\n".join(lines)


async def main(suite: str, strict: bool, *, llm: bool = False, judge: bool = False) -> int:
    """Bộ hàm thuần (engine, quy tắc và trích dẫn, quy chế, bàn giao...) luôn chạy, tất định, không cần khóa: ghi
    results/report.md. `--llm` chạy thêm các bộ Trợ lý bằng agent của server LLM_ROUNDS lượt, ghi results/report_llm.md
    và so lượt thấp nhất với ngưỡng; `--judge` chấm thêm lượt 1 bằng eval/judge.py."""
    from src.services.llm import llm_enabled, mode_info

    th = yaml.safe_load((EVAL_DIR / "thresholds.yaml").read_text(encoding="utf-8")) or {}
    if llm and not llm_enabled():
        print("--llm cần OPENAI_API_KEY thật (biến môi trường hoặc .env). Chưa có: dừng, không chạy gì.")
        return 2
    started = time.perf_counter()
    sections = _engine_sections(th, suite)
    mode = "không chạy ở đây (chỉ chạy bằng LLM thật với `--llm`, kết quả ở results/report_llm.md)"
    report = render(sections, mode, time.perf_counter() - started)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report + "\n", encoding="utf-8", newline="\n")
    print(report)
    print(f"\nĐã ghi {REPORT_PATH}")
    below = [t for t, rows, limit in sections if limit and _rate(rows) < limit]
    code = 0
    if llm:
        import cost_benchmark  # type: ignore[import-not-found]

        info = mode_info()
        llm_mode = f"LLM thật: generate={info['model_generate']}, classify={info['model_classify']}, judge={info['model_judge']}"
        rounds = []
        for i in range(LLM_ROUNDS):
            print(f"\n{llm_mode}. Lượt {i + 1}/{LLM_ROUNDS}")
            rounds.append(await _assistant_sections(th, suite))
        if rounds[0]:
            n = write_judge_input(rounds[0], JUDGE_INPUT)
            print(f"Đã ghi {JUDGE_INPUT} ({n} ca, lượt 1)")
            models = cost_benchmark.configured_models()
            cost = cost_benchmark.estimate_eval(models, n * LLM_ROUNDS, judge=False)
            if judge:
                cost |= {k: v for k, v in cost_benchmark.estimate_eval(models, n, judge=True).items() if k == "judge"}
            judge_avg: dict[str, float] | None = None
            judge_min = float(th.get("judge_min_avg", 4.0))
            if judge:
                import judge as judge_mod  # type: ignore[import-not-found]

                jcode, judge_avg = await judge_mod.run(JUDGE_INPUT, judge_min)
                code = max(code, 1 if jcode == 1 else 0)
            text = render_llm(rounds, mode=llm_mode, cost=cost, judge=judge_avg, judge_min=judge_min)
            LLM_REPORT_PATH.write_text(text + "\n", encoding="utf-8", newline="\n")
            print(text)
            print(f"Đã ghi {LLM_REPORT_PATH}")
            for i, (title, _, limit) in enumerate(rounds[0]):
                worst = min((rnd[i][1] for rnd in rounds), key=_rate)
                if limit and _rate(worst) < limit:
                    below.append(f"{title} (LLM, lượt thấp nhất)")
    if below:
        print("DƯỚI NGƯỠNG: " + "; ".join(below))
        code = 1
    return code if strict else 0


if __name__ == "__main__":
    sys.path.insert(0, str(EVAL_DIR))  # judge.py, cost_benchmark.py cạnh file này
    parser = argparse.ArgumentParser(description="Eval P-069")
    parser.add_argument("--suite", default="all",
                        choices=["school", "real_timetable", "rules", "policy", "school_assistant", "fairness", "roles", "bo07", "handover", "all"])  # fmt: skip
    parser.add_argument("--strict", action="store_true", help="mã thoát 1 nếu dưới ngưỡng")
    parser.add_argument("--llm", action="store_true", help=f"chạy thêm bộ ca Trợ lý bằng LLM thật, {LLM_ROUNDS} lượt (cần key)")
    parser.add_argument("--judge", action="store_true", help="cùng --llm: chấm câu trả lời LLM bằng eval/judge.py")
    parser.add_argument("--report", default=None, help="ghi báo cáo bộ hàm thuần vào file khác (mặc định results/report.md)")
    args = parser.parse_args()
    if args.report:
        REPORT_PATH = Path(args.report).resolve()
    raise SystemExit(asyncio.run(main(args.suite, args.strict, llm=args.llm, judge=args.judge)))
