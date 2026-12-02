"""Tách giáo án (src/services/handover.py) ở tầng thuần: không DB, không LLM. Giáo án trong test là tổng hợp."""

from datetime import date

from src.db.models import Case, CasePeriod, LessonHandover
from src.services import handover as hv


def period(n, day, slot, cls, subject="Toán", status="open"):
    return CasePeriod(id=f"p{n}", tenant_id="t", case_id="c", date=day, class_id=cls, subject=subject, period=slot, status=status)


ROWS = [period(1, date(2026, 11, 23), 1, "6A"), period(2, date(2026, 11, 23), 3, "7A"), period(3, date(2026, 11, 25), 2, "6A")]
CATALOG = hv._catalog(ROWS)
CASE = Case(id="c", tenant_id="t")


def build(extraction, existing=None):
    return hv.build_draft(CASE, ROWS, extraction, existing or {}, source="llm")


def test_catalog_keys_are_positional_and_labels_come_from_the_db():
    assert list(CATALOG) == ["p1", "p2", "p3"]
    assert hv.period_label(ROWS[1]) == "Tiết 3 ngày 23/11/2026 lớp 7A môn Toán"


def test_unknown_keys_never_create_periods():
    d = build(hv.LLMHandover(notes=[hv.LLMNote(period_key="p7", lesson_title="Bài bịa", content="x")]))
    assert d.notes == [] and d.unassigned == ["Bài bịa", "x"]


def test_fields_are_trimmed_and_clipped_to_their_limits():
    long = "a" * 5000
    d = build(hv.LLMHandover(notes=[hv.LLMNote(period_key="p1", lesson_title="  Bài 1  ", content=long, remarks=long)]))
    [n] = d.notes
    assert n.lesson_title == "Bài 1"
    assert len(n.content) == hv.FIELD_LIMITS["content"] and len(n.remarks) == hv.FIELD_LIMITS["remarks"]


def test_existing_note_version_is_carried_into_the_draft():
    old = LessonHandover(id="h", case_period_id="p2", version=4)
    d = build(hv.LLMHandover(notes=[hv.LLMNote(period_key="p2", lesson_title="Mới")]), {"p2": old})
    assert [(n.period.id, n.version) for n in d.notes] == [("p2", 4)]


def test_unassigned_list_is_capped_and_blank_lines_dropped():
    d = build(hv.LLMHandover(unassigned=[" ", *[f"câu {i}" for i in range(50)]]))
    assert len(d.unassigned) == hv.MAX_UNASSIGNED and d.unassigned[0] == "câu 0"


